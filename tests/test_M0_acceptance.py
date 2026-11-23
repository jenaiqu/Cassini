"""M0 acceptance: config file, providers, gateway, ledger, and limits working together over real HTTP."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cassini.config import MissingKeyError, load_config
from cassini.contracts import ChatMessage, ModelRequest
from cassini.gateway import AllTargetsFailed, Gateway
from cassini.ledger import UsageLedger
from cassini.openai_provider import OpenAICompatProvider
from cassini.ratelimit import RateLimiter
from cassini.spend import SpendGuard

REQUEST = ModelRequest("fast", (ChatMessage("user", "hello"),))
ENV = {"KEY_A": "key-a", "KEY_B": "key-b", "KEY_P": "key-p"}


class Server:
    """A tiny local chat-completions server. Statuses are served in order, the last one repeats."""

    def __init__(self, *statuses):
        self.statuses = list(statuses) or [200]
        self.seen = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                owner.seen.append((dict(self.headers), json.loads(self.rfile.read(length))))
                status = owner.statuses.pop(0) if len(owner.statuses) > 1 else owner.statuses[0]
                if status == 200:
                    reply = {
                        "choices": [{"message": {"content": f"answer from {owner.port}"}}],
                        "usage": {"prompt_tokens": 11, "completion_tokens": 7},
                    }
                else:
                    reply = {"error": "nope"}
                body = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/v1"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def make_server():
    made = []

    def make(*statuses):
        made.append(Server(*statuses))
        return made[-1]

    yield make
    for server in made:
        server.stop()


def toml(providers, roles):
    text = ""
    for name, url, key_env, extra in providers:
        text += f'[providers.{name}]\nbase_url = "{url}"\napi_key_env = "{key_env}"\n{extra}\n'
    items = ", ".join(f'"{t}"' for t in roles)
    return text + f"[roles]\nfast = [{items}]\n"


def stack(tmp_path, text, env=None):
    path = tmp_path / "cassini.toml"
    path.write_text(text, encoding="utf-8")
    config = load_config(path, env=ENV if env is None else env)
    providers = {
        name: OpenAICompatProvider(name, p.base_url, config.api_key(name))
        for name, p in config.providers.items()
    }
    ledger = UsageLedger(tmp_path / "usage.db")
    spend = SpendGuard({name: p.paid for name, p in config.providers.items()})
    gateway = Gateway(config, providers, RateLimiter.from_config(config), ledger, spend)
    return gateway, ledger


def by_provider(ledger):
    return {t.provider: t for t in ledger.totals()}


def test_happy_path_over_real_http(tmp_path, make_server):
    a = make_server()
    gateway, ledger = stack(tmp_path, toml([("a", a.url, "KEY_A", "")], ["a:model-a"]))
    response = gateway.complete(REQUEST, task_id="t1")
    assert response.text == f"answer from {a.port}"
    headers, body = a.seen[0]
    assert headers["Authorization"] == "Bearer key-a"
    assert body["model"] == "model-a"
    total = by_provider(ledger)["a"]
    assert (total.calls, total.failed_calls, total.prompt_tokens, total.completion_tokens) == (1, 0, 11, 7)


def test_failover_between_two_real_servers(tmp_path, make_server):
    a, b = make_server(503), make_server()
    text = toml([("a", a.url, "KEY_A", ""), ("b", b.url, "KEY_B", "")], ["a:model-a", "b:model-b"])
    gateway, ledger = stack(tmp_path, text)
    response = gateway.complete(REQUEST)
    assert (response.provider, response.model) == ("b", "model-b")
    totals = by_provider(ledger)
    assert (totals["a"].failed_calls, totals["b"].failed_calls) == (1, 0)
    assert len(a.seen) == 1 and len(b.seen) == 1


def test_unauthorized_paid_provider_is_never_contacted(tmp_path, make_server):
    paid, free = make_server(), make_server()
    text = toml([("p", paid.url, "KEY_P", "paid = true"), ("b", free.url, "KEY_B", "")], ["p:m", "b:m"])
    gateway, _ = stack(tmp_path, text)
    assert gateway.complete(REQUEST).provider == "b"
    assert paid.seen == []


def test_rate_limits_come_from_the_config_file(tmp_path, make_server):
    a, b = make_server(), make_server()
    text = toml([("a", a.url, "KEY_A", "rpm = 1"), ("b", b.url, "KEY_B", "")], ["a:m", "b:m"])
    gateway, _ = stack(tmp_path, text)
    assert gateway.complete(REQUEST).provider == "a"
    assert gateway.complete(REQUEST).provider == "b"
    assert len(a.seen) == 1


def test_all_providers_down_reports_every_attempt(tmp_path, make_server):
    a, b = make_server(500), make_server(429)
    text = toml([("a", a.url, "KEY_A", ""), ("b", b.url, "KEY_B", "")], ["a:m", "b:m"])
    gateway, ledger = stack(tmp_path, text)
    with pytest.raises(AllTargetsFailed) as info:
        gateway.complete(REQUEST)
    assert [x.reason for x in info.value.attempts] == ["provider_error", "provider_error"]
    assert all(t.failed_calls == 1 for t in ledger.totals())


def test_a_missing_key_stops_everything_before_any_request(tmp_path, make_server):
    a = make_server()
    with pytest.raises(MissingKeyError):
        stack(tmp_path, toml([("a", a.url, "KEY_A", "")], ["a:m"]), env={})
    assert a.seen == []
