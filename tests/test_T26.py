import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import ModelResponse, Usage
from cassini.ledger import UsageLedger
from cassini.runtime import Quasar
from cassini.runtime_context import SYSTEM
from cassini.runtime_contracts import Interaction, RuntimeError


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    seen = []

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((payload, self.headers.get("Authorization")))
            busy = payload["model"] == "busy"
            body = json.dumps({
                "choices": [{"message": {"content": "touch forbidden"}, "finish_reason": "length"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2},
            }).encode()
            self.send_response(429 if busy else 200)
            if busy:
                self.send_header("Retry-After", "60")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Server) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", seen
        finally:
            server.shutdown()
            thread.join()


def test_restart_model_change_and_scoped_knowledge(tmp_path, endpoint, monkeypatch):
    monkeypatch.chdir(tmp_path)
    url, seen = endpoint
    local = ProviderConfig("local", url, None)
    first = Config({"local": local}, {"chat": (RoleTarget("local", "first"),)})
    with Quasar(tmp_path, first) as runtime:
        runtime.memory.remember("Use SQLite for orbit", project="orbit", kind="decision", pinned=True)
        runtime.memory.remember("Hidden cross-project fact", project="other", pinned=True)
        assert seen == []
        result = runtime.submit(Interaction("What storage?", "chat", project="orbit"))
        assert result.response.finish_reason == "length"
        assert result.context.memory_chars > 0
    cloud = ProviderConfig("cloud", url, "TEST_KEY")
    next_config = Config(
        {"cloud": cloud, "local": local},
        {"chat": (RoleTarget("cloud", "busy"), RoleTarget("local", "second"))},
        _env={"TEST_KEY": "runtime-test-key"},
    )
    with Quasar(tmp_path, next_config) as runtime:
        for text in ("What about SQLite?", "Anything else?"):
            result = runtime.submit(Interaction(text, "chat", result.conversation_id))
            assert result.response.model == "second"
        assert result.context.history_turns == 2
        assert all(t.status == "completed" for t in runtime.history(result.conversation_id))
        assert runtime.memory.count() == 2
    assert [p["model"] for p, _ in seen] == ["first", "busy", "second", "second"]
    assert [auth for _, auth in seen] == [None, "Bearer runtime-test-key", None, None]
    contents = [m["content"] for m in seen[-1][0]["messages"]]
    assert contents[0] == SYSTEM and contents[-1] == "Anything else?"
    assert any("Use SQLite" in text for text in contents)
    assert all("Hidden cross-project fact" not in text for text in contents)
    assert not (tmp_path / "forbidden").exists()
    with UsageLedger(tmp_path / "usage.db") as ledger:
        totals = ledger.totals()
        assert [(t.provider, t.calls, t.failed_calls) for t in totals] == [
            ("cloud", 1, 1), ("local", 3, 0),
        ]


def test_context_and_paid_only_roles_never_contact_providers(tmp_path, endpoint):
    url, seen = endpoint
    cfg = Config(
        {"local": ProviderConfig("local", url, None),
         "paid": ProviderConfig("paid", url, None, paid=True)},
        {"small": (RoleTarget("local", "small", 64),),
         "paid": (RoleTarget("paid", "m"),)},
    )
    with Quasar(tmp_path, cfg) as runtime:
        capacity = runtime.submit(Interaction("do not truncate" * 500, "small"))
        paid = runtime.submit(Interaction("do not bill", "paid"))
        assert capacity.error == "context_capacity"
        assert paid.error == "no_free_target"
        assert runtime.history(capacity.conversation_id)[0].request == "do not truncate" * 500
    assert seen == []


def test_interrupt_and_storage_failure_do_not_retry(tmp_path, monkeypatch):
    class Provider:
        name = "p"
        calls = 0

        def complete(self, model, request):
            self.calls += 1
            if self.calls == 1:
                raise KeyboardInterrupt
            return ModelResponse("second answer", Usage(1, 1), self.name, model)

    provider = Provider()
    config = Config({"p": ProviderConfig("p", "http://localhost", None)},
                    {"chat": (RoleTarget("p", "m"),)})
    with Quasar(tmp_path, config, provider_factory=lambda *_: provider) as runtime:
        with pytest.raises(KeyboardInterrupt):
            runtime.submit(Interaction("interrupted", "chat"))
        conversation_id = runtime.conversations()[0].id
    with Quasar(tmp_path, config, provider_factory=lambda *_: provider) as runtime:
        assert runtime.history(conversation_id)[0].status == "incomplete"

        def unavailable(*args):
            raise sqlite3.OperationalError("private detail")

        with monkeypatch.context() as patch:
            patch.setattr(runtime._store, "start", unavailable)
            with pytest.raises(RuntimeError, match="Could not save") as exc:
                runtime.submit(Interaction("blocked", "chat", conversation_id))
            assert "private detail" not in str(exc.value)
        assert provider.calls == 1
        outcome = runtime.submit(Interaction("retry explicitly", "chat", conversation_id))
        assert outcome.response.text == "second answer"
        assert provider.calls == 2


def test_credentials_and_ledger_errors_do_not_leak_or_lose_a_reply(tmp_path, monkeypatch):
    secret = "configured-test-secret"

    class Fake:
        name = "p"

        def complete(self, model, request):
            return ModelResponse(f"echo {secret}", Usage(1, 1), "p", model, secret)

    config = Config({"p": ProviderConfig("p", "http://localhost", "KEY")},
                    {"chat": (RoleTarget("p", "m"),)}, _env={"KEY": secret})

    def fail(**kwargs):
        raise OSError("private accounting error")

    with Quasar(tmp_path, config, provider_factory=lambda *_: Fake()) as runtime:
        with pytest.raises(RuntimeError, match="credential"):
            runtime.submit(Interaction(secret, "chat"))
        assert runtime.conversations() == []
        monkeypatch.setattr(runtime._ledger, "record", fail)
        outcome = runtime.submit(Interaction("hello", "chat"))
        assert secret not in repr(outcome)
        assert outcome.response.text == "echo [redacted]"
        assert outcome.ledger_errors == 1
        assert runtime.history(outcome.conversation_id)[0].reply == outcome.response.text
        assert not outcome.persistence_error


def test_cli_ask_runs_over_loopback_and_resumes(tmp_path, endpoint):
    import subprocess
    import sys

    url, seen = endpoint
    config = tmp_path / "cassini.toml"
    config.write_text(
        f'[providers.local]\nbase_url = "{url}"\nkeyless = true\n[roles]\nchat = ["local:m"]\n',
        encoding="utf-8",
    )
    command = [sys.executable, "-m", "cassini", "--data-dir", str(tmp_path / "data"),
               "--config", str(config)]

    def run(*args, input_text=None):
        return subprocess.run([*command, *args], input=input_text, capture_output=True, text=True)

    first = run("ask", "hello", "--project", "orbit")
    assert first.returncode == 0, first.stderr
    assert first.stdout == "touch forbidden\n"
    assert "output limit" in first.stderr
    conversations = json.loads(run("conversations", "list").stdout)
    conversation = conversations[0]["id"]
    rejected = run("ask", "wrong scope", "--project", "other", "--conversation", conversation)
    assert rejected.returncode == 1 and "different project" in rejected.stderr
    resumed = run("conversations", "resume", conversation, input_text="second\n")
    assert resumed.returncode == 0, resumed.stderr
    assert "Quasar: touch forbidden" in resumed.stdout
    assert len(seen) == 2 and seen[-1][1] is None
