import json
from collections.abc import Callable, Mapping
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cassini.contracts import ModelRequest, ModelResponse, ProviderError, RateLimitError, Usage


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def urllib_transport(
    url: str, headers: Mapping[str, str], body: bytes, timeout: float
) -> tuple[int, bytes]:
    request = Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            return response.status, response.read()
    except HTTPError as error:
        with error:
            return error.code, error.read()


def _token_count(value: object) -> int:
    return value if type(value) is int and value >= 0 else 0


class OpenAICompatProvider:
    def __init__(
        self, name: str, base_url: str, api_key: str,
        transport: Callable[[str, Mapping[str, str], bytes, float], tuple[int, bytes]] = (
            urllib_transport
        ),
        timeout: float = 60,
    ) -> None:
        if not api_key:
            raise ValueError("API key is required")
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._transport = transport
        self._timeout = timeout

    def _error_message(self, status: int, body: bytes) -> str:
        excerpt = body.decode("utf-8", errors="replace")
        for key in (self._api_key, json.dumps(self._api_key)[1:-1]):
            excerpt = excerpt.replace(key, "[redacted]")
        message = f"HTTP {status}"
        if excerpt:
            message += f": {excerpt[:160]}"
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
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            status, body = self._transport(
                self._url, headers, json.dumps(payload).encode("utf-8"), self._timeout
            )
        except OSError as exc:
            message = f"provider transport failed: {type(exc).__name__}"
            message = message.replace(self._api_key, "[redacted]")
            raise ProviderError(message, retryable=True) from None
        if status == 429:
            raise RateLimitError(self._error_message(status, body))
        if status != 200:
            raise ProviderError(
                self._error_message(status, body), retryable=status == 408 or status >= 500,
                status=status,
            )
        return self._parse_response(model, body)

    def _parse_response(self, model: str, body: bytes) -> ModelResponse:
        try:
            document = json.loads(body)
            text = document["choices"][0]["message"]["content"]
            if not isinstance(text, str):
                raise ValueError("content must be a string")
        except (IndexError, KeyError, TypeError, ValueError):
            raise ProviderError(self._error_message(200, body), retryable=True, status=200) from None
        counts = document.get("usage")
        if not isinstance(counts, dict):
            counts = {}
        usage = Usage(
            _token_count(counts.get("prompt_tokens")),
            _token_count(counts.get("completion_tokens")),
        )
        return ModelResponse(text, usage, self.name, model)
