import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cassini.contracts import ChatMessage, ModelRequest, ProviderError, Usage
from cassini.ledger import LedgerError, UsageLedger
from cassini.openai_provider import OpenAICompatProvider

KEY = "secret-key-123"
REQUEST = ModelRequest("fast", (ChatMessage("user", "hi"),))


def body_with(usage):
    document = {"choices": [{"message": {"content": "hello"}}]}
    if usage is not ...:
        document["usage"] = usage
    return json.dumps(document).encode()


def provider_for(body, status=200):
    transport = lambda url, headers, payload, timeout: (status, body)  # noqa: E731
    return OpenAICompatProvider("p", "https://x.example/v1", KEY, transport=transport)


@pytest.mark.parametrize(
    "usage, expected",
    [
        (..., Usage(0, 0)),
        (None, Usage(0, 0)),
        ("lots", Usage(0, 0)),
        ([1, 2], Usage(0, 0)),
        ({}, Usage(0, 0)),
        ({"prompt_tokens": 11, "completion_tokens": 7}, Usage(11, 7)),
        ({"prompt_tokens": None, "completion_tokens": 5}, Usage(0, 5)),
        ({"prompt_tokens": "11", "completion_tokens": "7"}, Usage(0, 0)),
        ({"prompt_tokens": 11.0, "completion_tokens": 7.5}, Usage(0, 0)),
        ({"prompt_tokens": True, "completion_tokens": 3}, Usage(0, 3)),
        ({"prompt_tokens": -4, "completion_tokens": 3}, Usage(0, 3)),
    ],
)
def test_odd_usage_never_discards_a_good_reply(usage, expected):
    response = provider_for(body_with(usage)).complete("m", REQUEST)
    assert response.text == "hello"
    assert response.usage == expected


@pytest.mark.parametrize("error", [TimeoutError("slow"), ConnectionRefusedError("refused"), OSError("io")])
def test_transport_errors_name_the_exception_class(error):
    def transport(*args):
        raise error

    provider = OpenAICompatProvider("p", "https://x.example/v1", KEY, transport=transport)
    with pytest.raises(ProviderError) as info:
        provider.complete("m", REQUEST)
    assert str(info.value) == f"provider transport failed: {type(error).__name__}"
    assert info.value.retryable is True
    assert info.value.status is None


def test_transport_errors_never_leak_the_key():
    def transport(*args):
        raise OSError(f"connection to host with {KEY} failed")

    provider = OpenAICompatProvider("p", "https://x.example/v1", KEY, transport=transport)
    with pytest.raises(ProviderError) as info:
        provider.complete("m", REQUEST)
    assert KEY not in str(info.value)


def start(handler):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def test_redirects_are_never_followed():
    seen = []

    class Target(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(dict(self.headers))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    target = start(Target)

    class Redirector(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_address[1]}/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    redirector = start(Redirector)
    try:
        provider = OpenAICompatProvider("p", f"http://127.0.0.1:{redirector.server_address[1]}/v1", KEY)
        with pytest.raises(ProviderError) as info:
            provider.complete("m", REQUEST)
        assert (info.value.status, info.value.retryable) == (302, False)
        assert seen == []
    finally:
        for server in (redirector, target):
            server.shutdown()
            server.server_close()


def rec(ledger, usage=Usage(1, 1), cost_usd=0.0):
    ledger.record(provider="p", model="m", role="r", usage=usage, cost_usd=cost_usd)


@pytest.mark.parametrize(
    "usage",
    [Usage(None, 0), Usage(0, None), Usage("1", 0), Usage(1.5, 0), Usage(True, 0)],
)
def test_ledger_rejects_non_integer_tokens(usage):
    with UsageLedger(":memory:") as ledger:
        with pytest.raises(LedgerError):
            rec(ledger, usage=usage)
        assert ledger.totals() == []


@pytest.mark.parametrize("cost", [None, "1", True, float("nan"), float("inf"), float("-inf")])
def test_ledger_rejects_bad_costs(cost):
    with UsageLedger(":memory:") as ledger:
        with pytest.raises(LedgerError):
            rec(ledger, cost_usd=cost)
        assert ledger.totals() == []


def test_ledger_still_accepts_int_and_float_costs():
    with UsageLedger(":memory:") as ledger:
        rec(ledger, cost_usd=1)
        rec(ledger, cost_usd=0.5)
        assert ledger.spent("p") == 1.5
