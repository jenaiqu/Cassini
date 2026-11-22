import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cassini.contracts import (
    ChatMessage,
    ModelRequest,
    Provider,
    ProviderError,
    RateLimitError,
    Usage,
)
from cassini.openai_provider import OpenAICompatProvider

KEY = "secret-key-123"
REQUEST = ModelRequest("fast", (ChatMessage("system", "be brief"), ChatMessage("user", "hi")))


def ok_body(text="hello", prompt=11, completion=7):
    return json.dumps(
        {
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion},
        }
    ).encode()


class Fake:
    def __init__(self, status=200, body=None, error=None):
        self.status = status
        self.body = ok_body() if body is None else body
        self.error = error
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, dict(headers), json.loads(body), timeout))
        if self.error:
            raise self.error
        return self.status, self.body


def make(fake, base_url="https://api.example.com/v1/", **kwargs):
    return OpenAICompatProvider("ex", base_url, KEY, transport=fake, **kwargs)


def test_request_is_formatted_for_the_chat_completions_endpoint():
    fake = Fake()
    make(fake).complete("model-x", REQUEST)
    url, headers, body, timeout = fake.calls[0]
    assert url == "https://api.example.com/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert headers["Content-Type"] == "application/json"
    assert body == {
        "model": "model-x",
        "messages": [
            {"role": "system", "content": "be brief"},
            {"role": "user", "content": "hi"},
        ],
    }
    assert timeout == 60


def test_optional_parameters_are_sent_only_when_set():
    fake = Fake()
    request = ModelRequest("fast", REQUEST.messages, max_tokens=50, temperature=0.2)
    make(fake, timeout=5).complete("m", request)
    _, _, body, timeout = fake.calls[0]
    assert (body["max_tokens"], body["temperature"], timeout) == (50, 0.2, 5)


def test_response_is_parsed():
    response = make(Fake(body=ok_body("hi there", 12, 3))).complete("m", REQUEST)
    assert (response.text, response.provider, response.model) == ("hi there", "ex", "m")
    assert response.usage == Usage(12, 3)


def test_missing_usage_means_zero_tokens():
    body = json.dumps({"choices": [{"message": {"content": "x"}}]}).encode()
    assert make(Fake(body=body)).complete("m", REQUEST).usage == Usage(0, 0)


def test_provider_satisfies_the_contract():
    provider = make(Fake())
    assert isinstance(provider, Provider)
    assert provider.name == "ex"


def test_empty_key_is_rejected():
    with pytest.raises(ValueError):
        OpenAICompatProvider("ex", "https://api.example.com/v1", "", transport=Fake())


def test_429_is_a_rate_limit_error():
    with pytest.raises(RateLimitError) as info:
        make(Fake(status=429)).complete("m", REQUEST)
    assert info.value.retryable is True
    assert info.value.status == 429


@pytest.mark.parametrize("status", [408, 500, 502, 503, 504])
def test_transient_statuses_are_retryable(status):
    with pytest.raises(ProviderError) as info:
        make(Fake(status=status, body=b"oops")).complete("m", REQUEST)
    assert info.value.retryable is True
    assert info.value.status == status
    assert str(status) in str(info.value)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_client_errors_are_not_retryable(status):
    with pytest.raises(ProviderError) as info:
        make(Fake(status=status, body=b"nope")).complete("m", REQUEST)
    assert info.value.retryable is False
    assert info.value.status == status


@pytest.mark.parametrize("error", [ConnectionError("down"), TimeoutError("slow"), OSError("io")])
def test_network_failures_are_retryable(error):
    with pytest.raises(ProviderError) as info:
        make(Fake(error=error)).complete("m", REQUEST)
    assert info.value.retryable is True
    assert info.value.status is None


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"{}",
        b'{"choices": []}',
        b'{"choices": "x"}',
        b'{"choices": [{"message": {}}]}',
        b'{"choices": [{"message": {"content": null}}]}',
    ],
)
def test_malformed_success_bodies_are_retryable_errors(body):
    with pytest.raises(ProviderError) as info:
        make(Fake(body=body)).complete("m", REQUEST)
    assert info.value.retryable is True


@pytest.mark.parametrize("status", [200, 401, 500])
def test_the_key_never_leaks_even_if_the_server_echoes_it(status):
    echo = json.dumps({"error": f"bad key {KEY}"}).encode()
    provider = make(Fake(status=status, body=echo))
    with pytest.raises(ProviderError) as info:
        provider.complete("m", REQUEST)
    assert KEY not in str(info.value)
    assert KEY not in repr(provider)


@pytest.fixture
def server():
    state = {"status": 200, "body": ok_body("from server"), "seen": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            state["seen"].append((self.path, dict(self.headers), json.loads(self.rfile.read(length))))
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(state["body"])))
            self.end_headers()
            self.wfile.write(state["body"])

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/v1", state
    httpd.shutdown()
    httpd.server_close()


def test_default_transport_talks_real_http(server):
    base_url, state = server
    response = OpenAICompatProvider("local", base_url, KEY).complete("m", REQUEST)
    assert response.text == "from server"
    path, headers, body = state["seen"][0]
    assert path == "/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert body["model"] == "m"


def test_default_transport_maps_http_errors(server):
    base_url, state = server
    provider = OpenAICompatProvider("local", base_url, KEY)
    for status, error, retryable in [(429, RateLimitError, True), (500, ProviderError, True), (401, ProviderError, False)]:
        state["status"], state["body"] = status, b'{"error": "x"}'
        with pytest.raises(error) as info:
            provider.complete("m", REQUEST)
        assert (info.value.status, info.value.retryable) == (status, retryable)


def test_default_transport_reports_a_refused_connection():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    provider = OpenAICompatProvider("local", f"http://127.0.0.1:{port}/v1", KEY, timeout=2)
    with pytest.raises(ProviderError) as info:
        provider.complete("m", REQUEST)
    assert info.value.retryable is True
    assert info.value.status is None
