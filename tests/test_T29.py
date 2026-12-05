from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import ProxyHandler

import pytest

from cassini import openai_provider

TRANSPORTS = (
    openai_provider.urllib_transport,
    openai_provider.urllib_transport_with_headers,
)


@contextmanager
def server(response):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen.append((self.path, self.headers.get("Authorization"), body))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        thread = Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield httpd.server_port, seen
        finally:
            httpd.shutdown()
            thread.join()


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_requests_bypass_ambient_proxy(monkeypatch, transport, host):
    with server(b"direct") as (port, direct), server(b"proxy") as (proxy_port, proxy):
        monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{proxy_port}")
        monkeypatch.setenv("no_proxy", "")
        response = transport(f"http://{host}:{port}/probe", {"Authorization": "Bearer fake"}, b"{}", 2)
        assert response[:2] == (200, b"direct")
        assert direct == [("/probe", "Bearer fake", b"{}")]
        assert proxy == []


@pytest.mark.parametrize("target, has_proxy", [
    ("https://remote.invalid/v1", True),
    ("https://[::1]/v1", False),
])
@pytest.mark.parametrize("transport", TRANSPORTS)
def test_opener_proxy_policy_without_network(monkeypatch, transport, target, has_proxy):
    original = openai_provider.build_opener

    def inspect(*handlers):
        opener = original(*handlers)
        proxies = [handler.proxies for handler in opener.handlers if isinstance(handler, ProxyHandler)]
        assert any("https" in item for item in proxies) is has_proxy
        raise StopIteration

    monkeypatch.setenv("https_proxy", "http://127.0.0.1:1")
    monkeypatch.setattr(openai_provider, "build_opener", inspect)
    with pytest.raises(StopIteration):
        transport(target, {}, b"{}", 1)
