"""Regression cases for the owner-approved updater and scoped desktop improvements."""
import hashlib
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cassini.config import ProviderConfig
from cassini.contracts import ChatMessage, ModelRequest, ProviderError
from cassini.knowledge_types import KnowledgeError
from cassini.runtime import Quasar
from skevro import updates
from skevro.core import DesktopCore
from skevro.jobs import job_detail
from skevro.stream import Stream


def release(body=b"MZ-test"):
    return dict(draft=False, prerelease=False, tag_name="skevro-v0.7.0", body="Release notes", assets=[
        dict(name="SKEVRO-0.7.0-Setup.exe", state="uploaded", size=len(body),
             digest="sha256:" + hashlib.sha256(body).hexdigest(),
             browser_download_url="https://irrelevant.invalid/unsafe.exe")])


def test_updates_only_use_official_stable_releases():
    item = updates.release_info(release())
    assert item.url == updates.RELEASES + "/download/skevro-v0.7.0/SKEVRO-0.7.0-Setup.exe"
    assert not updates.release_info(dict(release(), tag_name="skevro-v0.0.1"))
    with pytest.raises(updates.UpdateError, match="stable"):
        updates.release_info(dict(release(), prerelease=True))
    with pytest.raises(updates.UpdateError, match="verified"):
        updates.release_info(dict(release(), assets=[dict(release()["assets"][0], digest=None)]))


def test_setup_requires_integrity_and_signature_before_execution(monkeypatch, tmp_path):
    item = updates.release_info(release())
    monkeypatch.setattr(updates, "_open", lambda _: io.BytesIO(b"MZ-bad!"))
    signatures = []
    monkeypatch.setattr(updates, "_signature", lambda *args: signatures.append(args))
    with pytest.raises(updates.UpdateError, match="checksum"):
        updates.stage(item, tmp_path / "invalid.exe")
    assert not signatures
    monkeypatch.setattr(updates, "_open", lambda _: io.BytesIO(b"MZ-test"))
    monkeypatch.setattr(updates, "_signature", lambda *_: None)
    prepared = updates.PreparedUpdate(item)
    prepared.path.write_bytes(b"MZ-bad!")
    with pytest.raises(updates.UpdateError, match="checksum"):
        prepared.install()
    assert not prepared.path.exists()


def test_signature_rejection_never_creates_prepared_update(monkeypatch):
    item = updates.release_info(release())
    monkeypatch.setattr(updates, "_open", lambda _: io.BytesIO(b"MZ-test"))
    observed = []

    def invalid(path, _item):
        observed.append(path)
        raise updates.UpdateError("signature invalid")

    monkeypatch.setattr(updates, "_signature", invalid)
    with pytest.raises(updates.UpdateError, match="signature"):
        updates.PreparedUpdate(item)
    assert len(observed) == 1 and not observed[0].exists()


def test_update_redirect_rejects_off_channel_host():
    from urllib.request import Request

    with pytest.raises(updates.UpdateError, match="redirect"):
        updates._ReleaseRedirect().redirect_request(Request(updates.release_info(release()).url), None,
                                                     302, None, {}, "https://unofficial.invalid/setup.exe")


def test_stream_final_answer_and_usage_are_rendered_separately():
    def event(content, finish=None, reasoning=None):
        return b"data: " + json.dumps(dict(choices=[dict(
            delta=dict(content=content, reasoning_content=reasoning), finish_reason=finish)],
            usage=dict(prompt_tokens=4, completion_tokens=5))).encode() + b"\n\n"

    stream = Stream()
    result = stream.read_events(io.BytesIO(event(None, reasoning="private") + event("Test") +
                                           event(" reply", "stop") + b"data: [DONE]\n\n"))
    payload = json.loads(result)
    assert payload["choices"][0]["message"]["content"] == stream.take() == "Test reply"
    assert payload["usage"]["completion_tokens"] == 5
    with pytest.raises(ProviderError, match="terminal"):
        stream.read_events(io.BytesIO(event("unfinished")))
    with pytest.raises(ProviderError, match="invalid streaming data"):
        stream.read_events(io.BytesIO(b"data: {missing braces\n"))


def test_loopback_stream_cancellation_interrupts_a_blocked_read():
    signal, done = threading.Event(), threading.Event()
    results = []

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            assert body["stream"] is True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
            self.wfile.flush()
            signal.set()
            done.wait(5)

    with ThreadingHTTPServer(("127.0.0.1", 0), Server) as endpoint:
        server = threading.Thread(target=endpoint.serve_forever, daemon=True)
        server.start()
        stream = Stream()
        provider = stream.provider(ProviderConfig("managed-local", f"http://127.0.0.1:{endpoint.server_port}", None), None)
        request = ModelRequest("chat", (ChatMessage("user", "hello"),), 5)

        def infer():
            try:
                results.append(provider.complete("stub", request))
            except ProviderError as exc:
                results.append(exc)

        worker = threading.Thread(target=infer, daemon=True)
        worker.start()
        try:
            assert signal.wait(3)
            stream.stop()
            worker.join(2)
            assert len(results) == 1 and "cancelled" in str(results[0])
        finally:
            done.set()
            endpoint.shutdown()
            worker.join(5)


def test_desktop_jobs_remain_scoped_and_audited(tmp_path):
    core = DesktopCore(tmp_path / "data", tmp_path / "missing.toml")
    with Quasar(core.data) as runtime:
        job = runtime.operations.propose("a"*32, "math.multiply", {"a": 2, "b": 4}, project="alpha")["id"]
    with pytest.raises(KnowledgeError):
        core.job_control("other", job, "queue")
    with pytest.raises(ValueError, match="Unsupported"):
        core.job_control("alpha", job, "approve")
    assert core.job_control("alpha", job, "queue")["state"] == "queued"
    assert core.job_control("alpha", job, "cancel")["state"] == "cancelled"
    detail = job_detail(core.inspect_job("alpha", job))
    assert detail["Timeline"]["progress"] == "cancelled"
    assert detail["Timeline"]["latest_attempt_or_job_finished_utc"] != "—"


def test_opt_in_draft_round_trip_and_protection(tmp_path):
    import os
    from skevro import drafts

    directory = tmp_path / "data"
    directory.mkdir(mode=0o700)
    path = directory / "draft.dat"
    sentence = "Unsent fixture question"
    drafts.save(path, "a"*32, sentence)
    assert drafts.restore(path) == ("a"*32, sentence)
    if os.name == "nt":
        assert sentence.encode() not in path.read_bytes()
    else:
        assert path.stat().st_mode & 0o077 == 0
        path.chmod(0o644)
        assert drafts.restore(path) is None
    drafts.save(path, None, "")
    assert not path.exists()
