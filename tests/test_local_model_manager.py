"""End-to-end CLI tests with a deterministic loopback model service."""
import hashlib
import json
import sqlite3
import struct
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from types import SimpleNamespace

import pytest

from cassini.cli import main
from cassini.model_settings import state


@pytest.fixture
def server():
    fixture = SimpleNamespace(available=["first", "second"], requests=[], loaded=set(),
                              tags_status=200, response_status=200, malformed=False,
                              entered=Event(), resume=Event(), hold=False)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def send_json(self, status, payload):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            if status == 302:
                self.send_header("Location", "http://192.0.2.1:12345/v1/models")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            fixture.requests.append((self.path, None, self.headers.get("Authorization")))
            if self.path == "/api/tags":
                result = {"models": [{"name": model} for model in fixture.available]}
                self.send_json(fixture.tags_status, {"models": False} if fixture.malformed else result)
            elif self.path == "/api/ps":
                self.send_json(200, {"models": [{"name": model} for model in fixture.loaded]})
            elif self.path == "/v1/models":
                self.send_json(200, {"data": [{"id": model} for model in fixture.available]})
            else:
                self.send_json(404, {})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fixture.requests.append((self.path, body, self.headers.get("Authorization")))
            model = body["model"]
            if self.path == "/api/generate":
                if body["keep_alive"] == "0m":
                    fixture.loaded.discard(model)
                else:
                    fixture.loaded.add(model)
                self.send_json(200, {"done": True})
            elif self.path == "/v1/chat/completions":
                if fixture.hold:
                    fixture.entered.set()
                    assert fixture.resume.wait(5)
                data = {"choices": [{"message": {"content": f"reply from {model}"}}]}
                self.send_json(fixture.response_status, data)
            else:
                self.send_json(404, {})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        fixture.url = f"http://127.0.0.1:{http.server_port}"
        worker = Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            yield fixture
        finally:
            fixture.resume.set()
            http.shutdown()
            worker.join(timeout=5)


@pytest.fixture
def cli(tmp_path, capsys):
    directory = tmp_path / "data"
    config = tmp_path / "config.toml"

    def call(*args, code=0):
        assert main(["--data-dir", str(directory), "--config", str(config), *args]) == code
        return capsys.readouterr()

    return SimpleNamespace(call=call, data=directory, config=config)


def connect(cli, server, model="first"):
    return json.loads(cli.call("models", "connect", "--url", server.url, "--model", model).out)


def test_ollama_configuration_profiles_and_lifecycle(cli, server):
    assert json.loads(cli.call("models", "status").out)["state"] == "disconnected"
    available = json.loads(cli.call("models", "discover", "--url", server.url).out)
    assert available["models"] == ["first", "second"]
    assert json.loads(cli.call("models", "connect", "--url", server.url).out)["state"] == "choose_model"
    assert connect(cli, server)["state"] == "selected"
    bad = cli.call("models", "select", "missing", code=1)
    assert "unavailable" in bad.err and state(cli.data)["active"]["model"] == "first"
    cli.call("models", "profile", "fast")
    test = json.loads(cli.call("models", "test", "Reply once").out)
    assert test["response"] == "reply from first" and test["latency_ms"] >= 0
    assert server.requests[-1][1]["max_tokens"] == 128
    status = json.loads(cli.call("models", "status").out)
    assert status["available"] and not status["loaded"]
    assert status["last_test"]["state"] == "verified" and "response" not in status["last_test"]
    cli.call("models", "loading", "7")
    assert json.loads(cli.call("models", "warm").out)["loaded"]
    assert server.requests[-2][1]["keep_alive"] == "7m"
    assert not json.loads(cli.call("models", "unload").out)["loaded"]
    cli.call("models", "select", "second")
    assert cli.call("ask", "Hello").out.strip() == "reply from second"
    assert server.requests[-1][1]["max_tokens"] == 128
    cli.call("models", "disconnect")
    assert "No free provider" in cli.call("ask", "Hello", code=1).err


def test_unavailable_malformed_redirect_and_failed_activation_preserve_primary(cli, server, monkeypatch):
    connect(cli, server)
    server.malformed = True
    assert "invalid model list" in cli.call("models", "discover", "--url", server.url, code=1).err
    server.malformed = False
    server.tags_status = 302
    assert "HTTP 302" in cli.call("models", "select", "second", code=1).err
    server.tags_status = 200
    from cassini import local_models

    with monkeypatch.context() as patch:
        def offline(*_args, **_kwargs):
            raise ConnectionRefusedError
        patch.setattr(local_models, "urllib_transport_with_headers", offline)
        assert "unavailable" in cli.call("models", "discover", "--url", server.url, code=1).err
        assert json.loads(cli.call("models", "status").out)["connection"] == "unavailable"
    server.response_status = 503
    assert json.loads(cli.call("models", "test", "Explicit smoke", code=1).out)["state"] == "failed"
    assert state(cli.data)["active"]["model"] == "first"


def test_failed_update_and_restricted_endpoints(cli, server):
    connect(cli, server)
    with closing(sqlite3.connect(cli.data / "usage.db")) as db, db:
        db.execute("""CREATE TRIGGER reject_change BEFORE UPDATE ON local_model_settings
                   BEGIN SELECT RAISE(ABORT,'fixture'); END""")
    cli.call("models", "select", "second", code=1)
    assert state(cli.data)["active"]["model"] == "first"
    before = len(server.requests)
    for url in ("http://192.0.2.1:12345", "http://example.com", "http://localhost@127.0.0.1",
                server.url + "/v1", server.url + "?secret=bad"):
        assert "loopback" in cli.call("models", "connect", "--url", url, code=1).err
    assert len(server.requests) == before
    assert "0 to 60" in cli.call("models", "loading", "61", code=1).err
    for bad_command in (("launch",), ("profile", "turbo")):
        with pytest.raises(SystemExit) as error:
            cli.call("models", *bad_command)
        assert error.value.code == 2


def test_switch_does_not_retarget_in_flight_inference(cli, server):
    connect(cli, server)
    server.hold = True
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(main, ["--data-dir", str(cli.data), "--config", str(cli.config), "ask", "Hello"])
        try:
            assert server.entered.wait(5)
            cli.call("models", "select", "second")
        finally:
            server.hold = False
            server.resume.set()
        assert request.result(timeout=5) == 0
    assert [body["model"] for path, body, _ in server.requests if path.endswith("/completions")] == ["first"]
    assert cli.call("ask", "Hello again").out.rstrip().endswith("reply from second")


def test_gguf_registration_and_external_runtime_association(cli, server, tmp_path):
    weights = tmp_path / "model.gguf"
    weights.write_bytes(struct.pack("<4sIQQ", b"GGUF", 3, 1, 0))
    assert "unsupported" in cli.call("models", "register", str(weights), code=1).err
    weights.write_bytes(weights.read_bytes() + bytes(48))
    entry = json.loads(cli.call("models", "register", str(weights), "--checksum").out)
    assert entry["sha256"] == hashlib.sha256(weights.read_bytes()).hexdigest()
    assert entry["path"] == str(weights.resolve())
    assert "already registered" in cli.call("models", "register", str(weights), code=1).err
    assert "only be associated" in cli.call("models", "connect", "--url", server.url, "--model",
                                          "first", "--gguf", entry["id"], code=1).err
    cli.call("models", "connect", "llama.cpp", "--url", server.url, "--model", "first", "--gguf", entry["id"])
    assert "only for Ollama" in cli.call("models", "unload", code=1).err
    assert "Disconnect" in cli.call("models", "remove", entry["id"], code=1).err
    renamed = weights.rename(tmp_path / "moved.gguf")
    status = json.loads(cli.call("models", "status").out)
    assert status["loaded"] is None and status["registrations"][0]["compatibility"] == "missing_or_invalid"
    cli.call("models", "disconnect")
    cli.call("models", "remove", entry["id"])
    assert renamed.is_file()


def test_legacy_paid_config_unchanged_and_never_used_by_managed_primary(cli, server, monkeypatch):
    monkeypatch.setenv("FIXTURE_MODEL_TOKEN", "synthetic-private-value")
    config = f"""[providers.paid]
base_url = "{server.url}/v1"
api_key_env = "FIXTURE_MODEL_TOKEN"
paid = true
[roles]
chat = ["paid:blocked"]
"""
    cli.config.write_text(config, encoding="utf-8")
    connect(cli, server)
    assert cli.call("ask", "Hello").out.strip() == "reply from first"
    assert cli.call("models", "test", "synthetic-private-value", code=1).out == ""
    assert all(auth is None for _, _, auth in server.requests)
    cli.call("models", "disconnect")
    assert "No free provider" in cli.call("ask", "Hello", code=1).err
    assert cli.config.read_text(encoding="utf-8") == config


def test_profile_overrides_match_routed_request_and_reject_invalid_values(cli, server):
    connect(cli, server)
    cli.call("models", "profile", "deep", "--context", "3072", "--max-tokens", "300", "--temperature", "0.4")
    cli.call("models", "profile", "deep", "--temperature", "nan", code=1)
    cli.call("models", "profile", "fast", "--context", "600", "--max-tokens", "590", code=1)
    cli.call("ask", "Sample")
    assert server.requests[-1][1]["max_tokens"] == 300
    assert server.requests[-1][1]["temperature"] == 0.4
    assert json.loads(cli.call("models", "status").out)["inference"]["context_limit"] == 3072


def test_timeout_is_explicit_and_keeps_selection(cli, server, monkeypatch):
    connect(cli, server)
    from cassini.openai_provider import _NoRedirect

    def fail(*_args, **_kwargs):
        raise TimeoutError("synthetic blocked socket")

    with monkeypatch.context() as patch:
        patch.setattr(_NoRedirect, "http_request", fail, raising=False)
        assert json.loads(cli.call("models", "test", "Check timeout", code=1).out)["state"] == "failed"
    assert state(cli.data)["active"]["model"] == "first"
    assert json.loads(cli.call("models", "test", "Check recovery").out)["state"] == "verified"


def test_unsafe_saved_endpoint_cannot_route_a_chat(cli, server):
    connect(cli, server)

    def tamper(document):
        document["active"]["endpoint"] = "http://192.0.2.1:12345"

    state(cli.data, tamper)
    seen = list(server.requests)
    assert json.loads(cli.call("models", "status", code=1).out)["state"] == "configuration_error"
    assert "saved primary" in cli.call("ask", "Must stay local", code=1).err
    assert server.requests == seen
    cli.call("models", "disconnect")


def test_managed_settings_refuse_public_database_before_routing(cli, server):
    import os

    if os.name != "posix":
        pytest.skip("Tests POSIX file permissions")
    connect(cli, server)
    (cli.data / "usage.db").chmod(0o644)
    before = len(server.requests)
    assert "owner-private" in cli.call("ask", "Must stay local", code=1).err
    assert len(server.requests) == before


def test_windows_gguf_validation_rejects_network_and_alternate_stream_paths():
    from pathlib import PureWindowsPath

    from cassini.gguf_registry import _windows_local_file
    from cassini.local_models import ModelError

    for path in (r"\\host\share\example.gguf", r"C:\models\file.gguf:stream"):
        with pytest.raises(ModelError, match="local Windows volume"):
            _windows_local_file(PureWindowsPath(path))
