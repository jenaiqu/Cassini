import json
import math
from collections.abc import Callable, Mapping
from http.client import HTTPException, IncompleteRead
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from cassini.config import is_loopback_host
from cassini.contracts import ModelRequest, ModelResponse, ProviderError, RateLimitError, Usage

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
        timeout: float = 60,
    ) -> None:
        if api_key == "":
            raise ValueError("API key is required")
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._transport = transport
        self._timeout = timeout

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
        headers = {"Content-Type": "application/json"}
        if self._api_key is not None:
            headers["Authorization"] = f"Bearer {self._api_key}"
        try:
            status, body, *response_headers = self._transport(
                self._url, headers, json.dumps(payload).encode("utf-8"), self._timeout
            )
        except (OSError, HTTPException) as exc:
            message = f"provider transport failed: {type(exc).__name__}"
            raise ProviderError(self._redact(message), retryable=True) from None
        _check_response_size(body)
        retry_after = _retry_after(response_headers[0]) if status != 200 and response_headers else None
        if status == 429:
            raise RateLimitError(self._error_message(status, body), retry_after=retry_after)
        if status != 200:
            raise ProviderError(
                self._error_message(status, body), retryable=status == 408 or status >= 500,
                status=status, retry_after=retry_after,
            )
        return self._parse_response(model, body)

    def _parse_response(self, model: str, body: bytes) -> ModelResponse:
        try:
            document = json.loads(body)
            choice = document["choices"][0]
            text = choice["message"]["content"]
            if not isinstance(text, str):
                raise ValueError("content must be a string")
        except (IndexError, KeyError, RecursionError, TypeError, ValueError):
            raise ProviderError(self._error_message(200, body), retryable=True, status=200) from None
        counts = document.get("usage")
        if not isinstance(counts, dict):
            counts = {}
        usage = Usage(
            _token_count(counts.get("prompt_tokens")),
            _token_count(counts.get("completion_tokens")),
        )
        reason = choice.get("finish_reason")
        return ModelResponse(text, usage, self.name, model, reason if isinstance(reason, str) else None)
