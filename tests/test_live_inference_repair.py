"""Reproduce empty final replies through the installed desktop's call path."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from cassini.config import ProviderConfig
from cassini.model_cli import command
from cassini.model_settings import state
from cassini.openai_provider import configured_provider
from skevro.core import DesktopCore

PROMPT = "What is 6 times 7? PRIVATE_FIXTURE_PROMPT"
REASONING = "PRIVATE_FIXTURE_REASONING"
ERROR = b"PRIVATE_FIXTURE_ERROR"


def response(content, stop="stop", reasoning=""):
    return json.dumps({
        "choices": [{"message": {"content": content, "reasoning_content": reasoning},
                     "finish_reason": stop}],
        "usage": {"completion_tokens": 256 if stop == "length" else 2},
    }).encode()


@pytest.fixture
def loopback(tmp_path):
    server = SimpleNamespace(scenario="conditional", seen=[])

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.seen.append((self.path, self.headers.get("Authorization"), payload))
            status, body, media = 200, response("42"), "application/json"
            if server.scenario == "conditional" and payload.get("reasoning_effort") != "none":
                body = response("", "length", REASONING)
            elif server.scenario == "reasoning_only":
                body = response(" ", "stop", REASONING)
            elif server.scenario == "reasoning_with_answer":
                body = response("42", "stop", REASONING)
            elif server.scenario == "empty":
                body = response(" ")
            elif server.scenario == "malformed":
                body = ERROR
            elif server.scenario == "stream":
                body, media = b'data: {"choices": []}\n\n', "text/event-stream"
            elif server.scenario == "http":
                status, body = 503, ERROR
            self.send_response(status)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(body) + (100 if server.scenario == "interrupted" else 0)))
            self.end_headers()
            self.wfile.write(body)

    data = tmp_path / "data"
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        endpoint = f"http://127.0.0.1:{http.server_port}"
        server.set_model = lambda profile, runtime="ollama": state(data, lambda doc: doc.update(
            active=dict(profile=profile, model="qwen3:8b", endpoint=endpoint, runtime=runtime)))
        server.set_model("standard")
        try:
            yield DesktopCore(data, tmp_path / "absent.toml"), server
        finally:
            http.shutdown()
            thread.join(timeout=5)


def test_managed_ollama_chat_reproduces_and_prevents_reasoning_limit(loopback):
    desktop, server = loopback
    server.set_model("deep")
    failed = desktop.send(PROMPT, None)
    assert failed["error"] == "invalid_response"
    attempted, = failed["inference_diagnostics"]["attempts"]
    assert attempted["code"] == "reasoning_limit"
    assert desktop.turns(failed["conversation_id"])[0]["status"] == "failed"

    server.set_model("standard")
    success = desktop.send(PROMPT, failed["conversation_id"])
    assert success["response"]["text"] == "42"
    assert [turn["status"] for turn in desktop.turns(failed["conversation_id"])] == ["failed", "completed"]
    first, second = server.seen
    assert first[2]["max_tokens"] == 512
    assert second[:2] == ("/v1/chat/completions", None)
    assert second[2]["model"] == "qwen3:8b" and second[2]["max_tokens"] == 256
    assert second[2]["stream"] is False and second[2]["reasoning_effort"] == "none"
    assert REASONING not in json.dumps(failed["inference_diagnostics"])


@pytest.mark.parametrize(("scenario", "stage", "code", "outcome"), [
    ("reasoning_only", "response_validation", "reasoning_only", "invalid_response"),
    ("empty", "response_validation", "empty_content", "invalid_response"),
    ("malformed", "response_parse", "malformed_response", "targets_exhausted"),
    ("stream", "response_parse", "unexpected_stream", "targets_exhausted"),
    ("http", "http", "http_error", "targets_exhausted"),
    ("interrupted", "transport", "interrupted_response", "targets_exhausted"),
])
def test_no_repeat_or_private_data_in_failure_diagnostics(loopback, scenario, stage, code, outcome):
    desktop, server = loopback
    server.scenario = scenario
    result = desktop.send(PROMPT, None)
    assert result["error"] == outcome and result["response"] is None
    assert len(server.seen) == 1
    assert desktop.turns(result["conversation_id"])[0]["status"] == "failed"
    diagnostics = result["inference_diagnostics"]
    assert diagnostics["stage"] == stage
    assert diagnostics["attempts"][0]["code"] == code
    for private in (PROMPT, REASONING, ERROR.decode()):
        assert private not in json.dumps(diagnostics)
    from cassini.ledger import UsageLedger

    with UsageLedger(desktop.data / "usage.db") as ledger:
        assert ledger.totals()[0].failed_calls == 1


def test_model_test_uses_same_ollama_request_and_does_not_expose_reasoning(loopback):
    desktop, server = loopback
    server.scenario = "reasoning_with_answer"
    result = command(SimpleNamespace(action="test", prompt=PROMPT), desktop.data, None)
    assert result["state"] == "verified" and result["response"] == "42"
    assert server.seen[0][2]["reasoning_effort"] == "none"
    assert REASONING not in json.dumps(result)
    assert PROMPT not in json.dumps(state(desktop.data)["last_test"])


def test_llamacpp_does_not_receive_ollama_only_field(loopback):
    desktop, server = loopback
    server.set_model("standard", runtime="llama.cpp")
    server.scenario = "answer"
    assert desktop.send(PROMPT, None)["response"]["text"] == "42"
    assert "reasoning_effort" not in server.seen[0][2]


def test_direct_answer_cannot_send_ollama_options_to_a_remote_provider():
    with pytest.raises(ValueError, match="keyless loopback"):
        configured_provider(ProviderConfig("other", "https://example.test/v1", None,
                                           ollama_direct_answer=True), None)


def test_valid_reply_with_persistence_error_has_separate_diagnostics(loopback, monkeypatch):
    import sqlite3

    from cassini.conversations import ConversationStore

    desktop, server = loopback

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("synthetic fixture")

    monkeypatch.setattr(ConversationStore, "finish", fail)
    result = desktop.send(PROMPT, None)
    assert result["response"]["text"] == "42" and result["error"] is None
    assert result["inference_diagnostics"]["persistence_error"]
    assert result["inference_diagnostics"]["attempts"][0]["code"] == "final_content"
    assert desktop.turns(result["conversation_id"])[0]["status"] == "incomplete"
    assert len(server.seen) == 1


def test_timeout_has_a_distinct_transport_code(monkeypatch, loopback):
    from urllib.error import URLError

    from cassini.openai_provider import _opener

    class Deadline:
        def open(self, request, *, timeout):
            assert timeout == 60
            raise URLError(TimeoutError("synthetic deadline"))

    monkeypatch.setattr(type(_opener("http://127.0.0.1")), "open", Deadline.open)
    desktop, server = loopback
    result = desktop.send(PROMPT, None)
    assert not server.seen
    assert result["error"] == "targets_exhausted"
    assert result["inference_diagnostics"]["attempts"] == [
        dict(stage="transport", code="timeout", timeout_seconds=60)]
