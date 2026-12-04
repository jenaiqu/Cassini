"""T18: a dropped connection fails over instead of crashing, a 413 fails over, and a 403
never freezes a provider (it can mean one flagged prompt, not a bad key)."""
import http.client
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from cassini.contracts import (
    ChatMessage, Decision, ModelRequest, ModelResponse, ProviderError, Usage,
)
from cassini.gateway import AllTargetsFailed, Attempt, Gateway
from cassini.openai_provider import OpenAICompatProvider
from cassini.ratelimit import Limits, RateLimiter

REQUEST = ModelRequest("worker", (ChatMessage("user", "hi"),))
OK = "ok"


# --- the adapter ----------------------------------------------------------------------

def make(transport):
    return OpenAICompatProvider("p", "http://localhost:11434/v1", None, transport=transport)


@pytest.mark.parametrize("error", [
    http.client.IncompleteRead(b"par"),
    http.client.BadStatusLine("x"),
    http.client.LineTooLong("status line"),
    http.client.RemoteDisconnected("gone"),
])
def test_http_level_transport_failures_are_retryable_provider_errors(error):
    def broken(*args):
        raise error

    with pytest.raises(ProviderError) as caught:
        make(broken).complete("m", REQUEST)
    assert caught.value.retryable is True
    assert str(caught.value) == f"provider transport failed: {type(error).__name__}"


class _CutOff(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.send_header("Content-Length", "500")
        self.end_headers()
        self.wfile.write(b"short")
        self.wfile.flush()
        self.close_connection = True

    def log_message(self, *args):
        pass


def test_a_server_that_cuts_off_mid_reply_fails_over_cleanly(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    httpd = HTTPServer(("127.0.0.1", 0), _CutOff)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        provider = OpenAICompatProvider("p", f"http://127.0.0.1:{httpd.server_port}/v1", None)
        with pytest.raises(ProviderError) as caught:
            provider.complete("m", REQUEST)
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert caught.value.retryable is True
    assert "transport failed" in str(caught.value)


# --- the gateway ------------------------------------------------------------------------

class Clock:
    now = 100.0

    def __call__(self):
        return self.now


class FakeProvider:
    def __init__(self, name, script):
        self.name, self.script, self.calls = name, list(script) or [OK], 0

    def complete(self, model, request):
        self.calls += 1
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        return ModelResponse("ok", Usage(1, 1), self.name, model, "stop")


class Quiet:
    def record(self, **kwargs):
        pass

    def check(self, provider, cost):
        return Decision.ALLOW


def build(names, script):
    providers = {name: FakeProvider(name, script.get(name, [])) for name in names}
    config = SimpleNamespace(
        roles={"worker": [SimpleNamespace(provider=n, model=f"m-{n}") for n in names]},
        providers={n: SimpleNamespace(paid=False) for n in names},
    )
    events = []
    gateway = Gateway(
        config, providers, RateLimiter({n: Limits() for n in names}, Clock()), Quiet(), Quiet(),
        on_attempt=lambda task_id, attempt: events.append((task_id, attempt)),
    )
    return SimpleNamespace(gateway=gateway, providers=providers, events=events)


def test_a_413_fails_over_and_does_not_cool_the_provider_down():
    error = ProviderError("too big", retryable=False, status=413)
    env = build(["a", "b"], {"a": [error, OK]})
    assert env.gateway.complete(REQUEST, task_id="t").provider == "b"
    assert env.events == [("t", Attempt("a", "m-a", "request_too_large"))]
    assert env.gateway.complete(REQUEST).provider == "a"


def test_if_every_target_says_413_the_caller_hears_about_each():
    error = ProviderError("too big", retryable=False, status=413)
    env = build(["a", "b"], {"a": [error], "b": [error]})
    with pytest.raises(AllTargetsFailed) as caught:
        env.gateway.complete(REQUEST)
    assert [a.reason for a in caught.value.attempts] == ["request_too_large"] * 2


def test_a_403_fails_over_but_never_cools_the_provider_down():
    error = ProviderError("input flagged", retryable=False, status=403)
    env = build(["a", "b"], {"a": [error, OK]})
    assert env.gateway.complete(REQUEST).provider == "b"
    assert env.events == [(None, Attempt("a", "m-a", "auth_failed"))]
    assert env.gateway.complete(REQUEST).provider == "a"
    assert env.providers["a"].calls == 2
