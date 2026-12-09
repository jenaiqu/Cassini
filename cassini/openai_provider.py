import json
import socket
import math
from collections.abc import Callable, Mapping
from http.client import HTTPException, IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from cassini.config import ProviderConfig, is_loopback_host
from cassini.contracts import ModelRequest, ModelResponse, ProviderError, RateLimitError, Usage

from cassini.inference_diagnostics import record

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _opener(url: str) -> OpenerDirector:
    if is_loopback_host(urlsplit(url).hostname or ""):
        return build_opener(ProxyHandler({}), _NoRedirect())
    return build_opener(_NoRedirect())


def urllib_transport(
    url: str, headers: Mapping[str, str], body: bytes, timeout: float
) -> tuple[int, bytes]:
    status, data, _ = urllib_transport_with_headers(url, headers, body, timeout)
    return status, data


def _check_response_size(body: bytes) -> None:
    if len(body) > MAX_RESPONSE_BYTES:
        raise ProviderError("Provider response exceeded the size limit.", retryable=False)


def urllib_transport_with_headers(
    url: str, headers: Mapping[str, str], body: bytes | None, timeout: float, *,
    method: str = "POST",
) -> tuple[int, bytes, dict[str, str]]:
    request = Request(url, data=body, headers=dict(headers), method=method)
    try:
        response = _opener(url).open(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        data = response.read(MAX_RESPONSE_BYTES + 1)
        _check_response_size(data)
        if remaining := getattr(response, "length", None):
            raise IncompleteRead(data, remaining)
        return response.status, data, {name.lower(): value for name, value in response.headers.items()}


def _retry_after(headers: Mapping[str, str]) -> float | None:
    for name, value in headers.items():
        if name.lower() == "retry-after":
            try:
                seconds = float(value)
            except (ValueError, TypeError, OverflowError):
                return None
            return seconds if math.isfinite(seconds) and seconds >= 0 else None
    return None


def _token_count(value: object) -> int:
    return value if type(value) is int and value >= 0 else 0


TransportResult = tuple[int, bytes] | tuple[int, bytes, Mapping[str, str]]


class OpenAICompatProvider:
    def __init__(
        self, name: str, base_url: str, api_key: str | None,
        transport: Callable[[str, Mapping[str, str], bytes, float], TransportResult] = (
            urllib_transport_with_headers
        ),
        timeout: float = 60, *, ollama_direct_answer: bool = False,
    ) -> None:
        if api_key == "":
            raise ValueError("API key is required")
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._transport = transport
        self._timeout = timeout
        if ollama_direct_answer and (
            api_key is not None or not is_loopback_host(urlsplit(base_url).hostname or "")
        ):
            raise ValueError("Ollama direct-answer mode requires a keyless loopback endpoint.")
        self._ollama_direct_answer = ollama_direct_answer

    def _error_message(self, status: int, body: bytes) -> str:
        excerpt = body.decode("utf-8", errors="replace")
        if self._api_key is not None:
            for key in (self._api_key, json.dumps(self._api_key)[1:-1]):
                excerpt = excerpt.replace(key, "[redacted]")
        message = f"HTTP {status}"
        if excerpt:
            message += f": {excerpt[:160]}"
        return self._redact(message)

    def _redact(self, message: str) -> str:
        if self._api_key is None:
            return message
        return message.replace(self._api_key, "[redacted]")

    def complete(self, model: str, request: ModelRequest) -> ModelResponse:
        payload = {
            "model": model,
            "messages": [
                {"role": message.role, "content": message.content} for message in request.messages
            ],
        }
        for option in ("max_tokens", "temperature"):
            value = getattr(request, option)
            if value is not None:
                payload[option] = value
        if self._ollama_direct_answer:
            payload.update(stream=False, reasoning_effort="none")
        headers = {"Content-Type": "application/json"}
        if self._api_key is not None:
            headers["Authorization"] = f"Bearer {self._api_key}"
        status, body, response_headers = self._exchange(headers, payload)
        retry_after = _retry_after(response_headers) if status != 200 else None
        if status == 429:
            raise RateLimitError(self._error_message(status, body), retry_after=retry_after)
        if status != 200:
            raise ProviderError(
                self._error_message(status, body), retryable=status == 408 or status >= 500,
                status=status, retry_after=retry_after,
            )
        content_type = next((value for key, value in response_headers.items()
                             if key.lower() == "content-type"), "")
        return self._parse_response(model, body, request.max_tokens, content_type)

    def _exchange(self, headers, payload):
        try:
            status, body, *response_headers = self._transport(
                self._url, headers, json.dumps(payload).encode("utf-8"), self._timeout
            )
            _check_response_size(body)
        except (OSError, HTTPException) as exc:
            cause = exc.reason if isinstance(exc, URLError) else exc
            if isinstance(cause, (TimeoutError, socket.timeout)):
                code = "timeout"
            elif isinstance(cause, (IncompleteRead, ConnectionResetError)):
                code = "interrupted_response"
            else:
                code = "connection_error"
            record("transport", code, timeout_seconds=self._timeout)
            raise ProviderError(f"provider transport failed: {type(exc).__name__}", retryable=True) from None
        except ProviderError:
            record("transport", "response_limit")
            raise
        if status != 200:
            record("http", "http_error", http_status=status)
        return status, body, response_headers[0] if response_headers else {}

    def _parse_response(self, model: str, body: bytes, limit: int | None, content_type: str) -> ModelResponse:
        try:
            document = json.loads(body)
            choice = document["choices"][0]
            message = choice["message"]
            text = message["content"]
            if not isinstance(text, str):
                raise ValueError("content must be a string")
        except (IndexError, KeyError, RecursionError, TypeError, ValueError):
            code = ("unexpected_stream" if content_type.lower().startswith("text/event-stream")
                    or body.lstrip().startswith(b"data:") else "malformed_response")
            record("response_parse", code, http_status=200)
            raise ProviderError("Invalid non-streaming chat response.", retryable=True, status=200) from None
        counts = document.get("usage")
        if not isinstance(counts, dict):
            counts = {}
        usage = Usage(
            _token_count(counts.get("prompt_tokens")),
            _token_count(counts.get("completion_tokens")),
        )
        reason = choice.get("finish_reason")
        known_finish = reason if reason in ("stop", "length", "tool_calls", "content_filter") else None
        has_reasoning = any(isinstance(message.get(key), str) and bool(message[key].strip())
                            for key in ("reasoning_content", "reasoning", "thinking"))
        if text.strip():
            code = "final_content"
        elif has_reasoning:
            code = "reasoning_limit" if known_finish == "length" else "reasoning_only"
        else:
            code = "empty_at_limit" if known_finish == "length" else "empty_content"
        record("response_validation", code, http_status=200, finish_reason=known_finish,
               max_tokens=limit, completion_tokens=usage.completion_tokens,
               direct_answer_requested=self._ollama_direct_answer)
        return ModelResponse(text, usage, self.name, model, reason if isinstance(reason, str) else None)



def configured_provider(settings: ProviderConfig, key: str | None) -> OpenAICompatProvider:
    return OpenAICompatProvider(settings.name, settings.base_url, key, timeout=settings.timeout,
                                ollama_direct_answer=settings.ollama_direct_answer)
