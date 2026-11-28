"""T12: the provider adapter reports finish_reason and Retry-After, works with
keyless local servers, and tools/smoke.py can probe one provider target."""
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from cassini.contracts import (
    ChatMessage, ModelRequest, ModelResponse, ProviderError, RateLimitError, Usage,
)
from cassini.openai_provider import OpenAICompatProvider, urllib_transport_with_headers

URL = "http://localhost:11434/v1"
REQUEST = ModelRequest("worker", (ChatMessage("user", "hi"),))


def body(text="ok", **choice_extra):
    choice = {"message": {"content": text}, **choice_extra}
    usage = {"prompt_tokens": 3, "completion_tokens": 1}
    return json.dumps({"choices": [choice], "usage": usage}).encode()


class Transport:
    """A fake transport. Pass (status, body) or (status, body, headers)."""

    def __init__(self, *result):
        self.result = result
        self.calls = []

    def __call__(self, url, headers, payload, timeout):
        self.calls.append((url, dict(headers), payload, timeout))
        return self.result


def make(transport, key="sk-test"):
    return OpenAICompatProvider("p", URL, key, transport=transport)


# --- contract v2 -------------------------------------------------------------

def test_finish_reason_is_not_part_of_equality():
    with_reason = ModelResponse("t", Usage(1, 2), "p", "m", "stop")
    without = ModelResponse("t", Usage(1, 2), "p", "m")
    assert with_reason == without
    assert without.finish_reason is None


def test_errors_carry_an_optional_retry_after():
    assert ProviderError("x", retryable=True).retry_after is None
    assert ProviderError("x", retryable=False, status=401, retry_after=2).retry_after == 2
    error = RateLimitError("x", retry_after=7.5)
    assert (error.retry_after, error.status, error.retryable) == (7.5, 429, True)
    assert RateLimitError("x").retry_after is None


# --- finish_reason -----------------------------------------------------------

def test_finish_reason_is_carried_through():
    response = make(Transport(200, body(finish_reason="length"))).complete("m", REQUEST)
    assert response.finish_reason == "length"
    assert response.text == "ok"


@pytest.mark.parametrize("extra", [{}, {"finish_reason": None}, {"finish_reason": 5}])
def test_missing_or_odd_finish_reason_becomes_none(extra):
    response = make(Transport(200, body(**extra))).complete("m", REQUEST)
    assert response.finish_reason is None


# --- Retry-After -------------------------------------------------------------

@pytest.mark.parametrize("key", ["Retry-After", "retry-after", "RETRY-AFTER"])
def test_429_reads_retry_after_in_any_case(key):
    with pytest.raises(RateLimitError) as caught:
        make(Transport(429, b"slow down", {key: "7"})).complete("m", REQUEST)
    assert caught.value.retry_after == 7.0


def test_429_from_a_two_tuple_transport_has_no_retry_after():
    with pytest.raises(RateLimitError) as caught:
        make(Transport(429, b"slow down")).complete("m", REQUEST)
    assert caught.value.retry_after is None


@pytest.mark.parametrize("value, expected", [
    ("1.5", 1.5), ("0", 0.0), (" 3 ", 3.0),
    ("Wed, 21 Oct 2026 07:28:00 GMT", None), ("-4", None),
    ("nan", None), ("inf", None), ("", None),
])
def test_retry_after_parsing(value, expected):
    with pytest.raises(RateLimitError) as caught:
        make(Transport(429, b"x", {"retry-after": value})).complete("m", REQUEST)
    assert caught.value.retry_after == expected


def test_503_also_carries_retry_after():
    with pytest.raises(ProviderError) as caught:
        make(Transport(503, b"down", {"retry-after": "3"})).complete("m", REQUEST)
    error = caught.value
    assert not isinstance(error, RateLimitError)
    assert (error.retryable, error.status, error.retry_after) == (True, 503, 3.0)


# --- keyless (local) providers -----------------------------------------------

def test_keyless_provider_sends_no_authorization_header():
    transport = Transport(200, body())
    make(transport, key=None).complete("llama3", REQUEST)
    url, headers, _, _ = transport.calls[0]
    assert url == "http://localhost:11434/v1/chat/completions"
    assert "Authorization" not in headers
    assert headers["Content-Type"] == "application/json"


def test_keyed_provider_still_sends_a_bearer_token():
    transport = Transport(200, body())
    make(transport).complete("m", REQUEST)
    assert transport.calls[0][1]["Authorization"] == "Bearer sk-test"


def test_an_empty_key_is_still_an_error():
    with pytest.raises(ValueError):
        OpenAICompatProvider("p", URL, "")


def test_keyed_errors_still_redact_the_key():
    with pytest.raises(ProviderError) as caught:
        make(Transport(401, b"bad key sk-test")).complete("m", REQUEST)
    assert str(caught.value) == "HTTP 401: bad key [redacted]"


def test_keyless_errors_are_plain():
    with pytest.raises(ProviderError) as caught:
        make(Transport(500, b"model crashed"), key=None).complete("m", REQUEST)
    assert str(caught.value) == "HTTP 500: model crashed"

    def refused(*args):
        raise ConnectionRefusedError("nope")

    with pytest.raises(ProviderError) as caught:
        make(refused, key=None).complete("m", REQUEST)
    assert caught.value.retryable is True
    assert str(caught.value) == "provider transport failed: ConnectionRefusedError"


# --- the real transport, against a throwaway local server -----------------------

class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/ok":
            self._reply(200, b'{"hello": 1}', {"X-Thing": "Yes"})
        elif self.path == "/limited":
            self._reply(429, b"slow", {"Retry-After": "9"})
        else:
            self._reply(302, b"", {"Location": "/ok"})

    def _reply(self, status, payload, headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def call(server, path):
    return urllib_transport_with_headers(
        server + path, {"Content-Type": "application/json"}, b"{}", 5
    )


def test_real_transport_returns_status_body_and_lowercase_headers(server):
    status, payload, headers = call(server, "/ok")
    assert (status, payload) == (200, b'{"hello": 1}')
    assert headers["x-thing"] == "Yes"


def test_real_transport_returns_error_statuses_with_headers(server):
    status, payload, headers = call(server, "/limited")
    assert (status, payload) == (429, b"slow")
    assert headers["retry-after"] == "9"


def test_real_transport_does_not_follow_redirects(server):
    status, _, headers = call(server, "/moved")
    assert status == 302
    assert headers["location"] == "/ok"


# --- tools/smoke.py ------------------------------------------------------------

def load_smoke():
    path = Path(__file__).resolve().parent.parent / "tools" / "smoke.py"
    spec = importlib.util.spec_from_file_location("quasar_smoke", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeProvider:
    name = "fake"

    def __init__(self, result):
        self.result = result
        self.seen = []

    def complete(self, model, request):
        self.seen.append((model, request))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def probe(result):
    smoke = load_smoke()
    ticks = iter([10.0, 10.25])
    provider = FakeProvider(result)
    outcome = smoke.smoke_target(provider, "m1", clock=lambda: next(ticks))
    return smoke, provider, outcome


def reply(text="pong", usage=Usage(3, 1), finish="stop"):
    return ModelResponse(text, usage, "fake", "m1", finish)


def test_smoke_success():
    _, provider, outcome = probe(reply())
    assert (outcome.provider, outcome.model, outcome.ok) == ("fake", "m1", True)
    assert outcome.latency_ms == 250
    assert outcome.finish_reason == "stop"
    assert outcome.usage_reported is True
    assert outcome.error is None
    model, request = provider.seen[0]
    assert model == "m1"
    assert request.role_name == "smoke"
    assert request.max_tokens == 64
    assert len(request.messages) == 1
    assert request.messages[0].role == "user"
    assert "pong" in request.messages[0].content


def test_smoke_notices_when_usage_is_not_reported():
    _, _, outcome = probe(reply(usage=Usage(0, 0)))
    assert outcome.ok is True
    assert outcome.usage_reported is False


def test_smoke_fails_on_an_empty_reply():
    _, _, outcome = probe(reply(text="  \n"))
    assert outcome.ok is False
    assert outcome.error == "empty response"


def test_smoke_reports_provider_errors():
    error = ProviderError("HTTP 503: down", retryable=True, status=503)
    _, _, outcome = probe(error)
    assert outcome.ok is False
    assert outcome.error == "ProviderError: HTTP 503: down"
    assert outcome.latency_ms == 250
    assert outcome.finish_reason is None
    assert outcome.usage_reported is False


def test_smoke_catches_any_exception():
    _, _, outcome = probe(RuntimeError("bug"))
    assert outcome.ok is False
    assert outcome.error == "RuntimeError: bug"


def test_smoke_one_line_summaries():
    smoke, _, good = probe(reply())
    line = smoke.format_line(good)
    assert line.startswith("OK")
    for part in ("fake", "m1", "250ms", "finish=stop", "usage=yes"):
        assert part in line
    _, _, silent = probe(reply(usage=Usage(0, 0)))
    assert "usage=no" in smoke.format_line(silent)
    _, _, bad = probe(RuntimeError("bug"))
    line = smoke.format_line(bad)
    assert line.startswith("FAIL")
    assert "fake" in line and "m1" in line and "RuntimeError: bug" in line
