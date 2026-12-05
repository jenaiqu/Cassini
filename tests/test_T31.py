from io import BytesIO
from urllib.error import HTTPError

import pytest

from cassini import openai_provider
from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import ChatMessage, ModelRequest, ModelResponse, ProviderError, Usage
from cassini.runtime import Quasar
from cassini.runtime_contracts import Interaction

REQUEST = ModelRequest("chat", (ChatMessage("user", "Synthetic query."),), max_tokens=32)
REPLY = b'{"choices":[{"message":{"content":"ok"}}]}'


class Body(BytesIO):
    status = 200
    headers = {"Retry-After": "2"}

    def __init__(self, body):
        super().__init__(body)
        self.reads = []

    def read(self, size=-1):
        self.reads.append(size)
        return super().read(size)


class Opener:
    def __init__(self, body, status):
        self.body = body
        self.status = status

    def open(self, request, timeout):
        if self.status != 200:
            raise HTTPError(request.full_url, self.status, "error", self.body.headers, self.body)
        return self.body


@pytest.mark.parametrize("transport", [
    openai_provider.urllib_transport,
    openai_provider.urllib_transport_with_headers,
])
@pytest.mark.parametrize("status", [200, 429, 503])
def test_bounded_reads_close_and_sanitize_large_success_and_error(monkeypatch, transport, status):
    limit = 128
    body = Body(b"synthetic-private-marker" * 100)
    monkeypatch.setattr(openai_provider, "MAX_RESPONSE_BYTES", limit, raising=False)
    monkeypatch.setattr(openai_provider, "_opener", lambda _: Opener(body, status))
    with pytest.raises(ProviderError, match="size limit") as caught:
        transport("http://127.0.0.1", {}, b"", 1)
    assert body.reads == [limit + 1]
    assert body.closed
    assert caught.value.retryable is False
    assert "synthetic-private-marker" not in str(caught.value)


def test_response_at_size_limit_parses(monkeypatch):
    body = Body(REPLY)
    monkeypatch.setattr(openai_provider, "MAX_RESPONSE_BYTES", len(REPLY), raising=False)
    monkeypatch.setattr(openai_provider, "_opener", lambda _: Opener(body, 200))
    provider = openai_provider.OpenAICompatProvider("local", "http://127.0.0.1", None)
    assert provider.complete("m", REQUEST).text == "ok"
    assert body.reads == [len(REPLY) + 1] and body.closed


def test_oversize_injected_response_does_not_call_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(openai_provider, "MAX_RESPONSE_BYTES", len(REPLY), raising=False)
    primary = openai_provider.OpenAICompatProvider(
        "primary", "http://127.0.0.1", None, lambda *_: (200, REPLY + b" "),
    )
    calls = []

    class Fallback:
        name = "fallback"

        def complete(self, *_):
            calls.append("fallback")
            return ModelResponse("unexpected fallback", Usage(1, 1), self.name, "m")

    config = Config(
        {name: ProviderConfig(name, "http://127.0.0.1", None) for name in ("primary", "fallback")},
        {"chat": (RoleTarget("primary", "m"), RoleTarget("fallback", "m"))},
    )
    with Quasar(tmp_path, config, provider_factory=lambda p, _: {
        "primary": primary, "fallback": Fallback(),
    }[p.name]) as runtime:
        result = runtime.submit(Interaction("Ordinary query", "chat"))
        assert result.error == "provider_failed"
        assert runtime.history(result.conversation_id)[0].status == "failed"
        assert [(row.provider, row.calls, row.failed_calls) for row in runtime._ledger.totals()] == [
            ("primary", 1, 1),
        ]
    assert calls == []
