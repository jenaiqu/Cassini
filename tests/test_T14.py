import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cassini.config import ConfigError, MissingKeyError, load_config
from cassini.contracts import ChatMessage, ModelRequest
from cassini.gateway import Gateway
from cassini.ledger import UsageLedger
from cassini.openai_provider import OpenAICompatProvider
from cassini.ratelimit import RateLimiter
from cassini.spend import SpendGuard
from tools import smoke


def config_file(tmp_path, text):
    path = tmp_path / "cassini.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_keyless_is_explicit_and_missing_cloud_keys_still_raise(tmp_path):
    cfg = load_config(config_file(tmp_path, """
[providers.local]
base_url = "http://localhost:11434/v1"
keyless = true
[providers.cloud]
base_url = "https://example.test/v1"
api_key_env = "CLOUD_KEY"
"""), env={})
    assert cfg.api_key("local") is None
    assert cfg.providers["local"].timeout == 60
    with pytest.raises(MissingKeyError):
        cfg.api_key("cloud")


@pytest.mark.parametrize("url, extra", [
    ("https://example.test/v1", "keyless = true"),
    ("http://localhost.example.test/v1", "keyless = true"),
    ("http://user:secret@localhost/v1", "keyless = true"),
    ("https://localhost/v1", 'keyless = true\napi_key_env = "KEY"'),
    ("https://example.test/v1", "keyless = false"),
    ("https://localhost/v1", 'keyless = "true"'),
])
def test_invalid_credential_configuration(tmp_path, url, extra):
    with pytest.raises(ConfigError) as caught:
        load_config(config_file(tmp_path, f'[providers.p]\nbase_url = "{url}"\n{extra}'))
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize("timeout", ["0", "-1", "inf", "nan", "true", '"1"', "601"])
def test_invalid_timeouts(tmp_path, timeout):
    text = f'[providers.p]\nbase_url = "https://example.test"\napi_key_env = "K"\nrequest_timeout = {timeout}'
    with pytest.raises(ConfigError, match="timeout"):
        load_config(config_file(tmp_path, text))


@pytest.mark.parametrize("limit", ["0", "-1", "true", "1.5", '"100"'])
def test_invalid_context_limits(tmp_path, limit):
    text = f"""
[providers.p]
base_url = "https://example.test"
api_key_env = "K"
[roles]
fast = [{{provider = "p", model = "m", context_limit = {limit}}}]
"""
    with pytest.raises(ConfigError, match="context_limit"):
        load_config(config_file(tmp_path, text))


@pytest.fixture
def server():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((body, self.headers.get("Authorization")))
            busy = body["model"] == "busy"
            payload = b'{}' if busy else b'{"choices":[{"message":{"content":"pong"}}]}'
            self.send_response(429 if busy else 200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", seen
        finally:
            server.shutdown()
            worker.join()


def test_context_fallback_and_cooldown_over_http(tmp_path, server):
    url, seen = server
    cfg = load_config(config_file(tmp_path, f"""
[providers.local]
base_url = "{url}"
keyless = true
[providers.cloud]
base_url = "{url}"
api_key_env = "KEY"
[roles]
fast = [{{provider = "local", model = "small", context_limit = 4}}, "cloud:busy",
        {{provider = "local", model = "big", context_limit = 5}}]
"""), env={"KEY": "test-key"})
    adapters = {n: OpenAICompatProvider(n, p.base_url, cfg.api_key(n), timeout=p.timeout)
                for n, p in cfg.providers.items()}
    request = ModelRequest("fast", (ChatMessage("user", "abcd"),), max_tokens=4)
    attempts = []
    with UsageLedger(tmp_path / "usage.db") as ledger:
        gateway = Gateway(cfg, adapters, RateLimiter.from_config(cfg), ledger,
                          SpendGuard({"local": False, "cloud": False}),
                          on_attempt=lambda _, item: attempts.append(item.reason))
        assert gateway.complete(request).model == "big"
        assert gateway.complete(request).model == "big"
        assert attempts == ["request_too_large", "provider_error",
                            "request_too_large", "rate_limited"]
    assert [(body["model"], auth) for body, auth in seen] == [
        ("busy", "Bearer test-key"), ("big", None), ("big", None),
    ]
    assert seen[-1][0]["messages"] == [{"role": "user", "content": "abcd"}]
    with UsageLedger(tmp_path / "usage.db") as ledger:
        assert [(item.provider, item.calls, item.failed_calls) for item in ledger.totals()] == [
            ("cloud", 1, 1), ("local", 2, 0),
        ]


def test_smoke_propagates_timeout_and_keyless_credentials(tmp_path, monkeypatch):
    config_file(tmp_path, """
[providers.local]
base_url = "http://127.0.0.1/v1"
keyless = true
request_timeout = 2.5
[roles]
fast = ["local:m"]
""")
    seen = []

    def build(name, url, key, *, timeout):
        seen.append((name, url, key, timeout))
        return object()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["smoke.py"])
    monkeypatch.setattr(smoke, "OpenAICompatProvider", build)
    monkeypatch.setattr(smoke, "smoke_target", lambda *_: smoke.SmokeResult(
        "local", "m", True, 1, None, False, None
    ))
    assert smoke.main() == 0
    assert seen == [("local", "http://127.0.0.1/v1", None, 2.5)]
