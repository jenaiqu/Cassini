import pytest

from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import ModelResponse, Usage
from cassini.runtime import Quasar
from cassini.runtime_contracts import Interaction, RuntimeError

MARKER = "opaque-test-marker-014"


class Stub:
    name = "stub"

    def __init__(self):
        self.requests = []

    def complete(self, model, request):
        self.requests.append(request)
        return ModelResponse("Ordinary reply", Usage(1, 1), self.name, model)


def config(*, marker=None):
    providers = {"stub": ProviderConfig("stub", "http://127.0.0.1", None)}
    if marker:
        providers["other"] = ProviderConfig("other", "https://other.invalid", "TEST_MARKER")
    return Config(providers, {"chat": (RoleTarget("stub", "m"),)}, _env={"TEST_MARKER": marker})


def test_known_credential_does_not_leave_memory(tmp_path):
    with Quasar(tmp_path) as runtime:
        note = runtime.memory.remember(f"Rotation inventory entry {MARKER}.", project="atlas")
    stub = Stub()
    with Quasar(tmp_path, config(marker=MARKER), provider_factory=lambda *_: stub) as runtime:
        outcome = runtime.submit(Interaction("Retrieve the rotation inventory", "chat", project="atlas"))
        assert outcome.response.text == "Ordinary reply"
        assert outcome.context.memory_chars == 0
        assert runtime.memory.get(note.id) == note
        assert all(MARKER not in m.content for m in stub.requests[0].messages)
        runtime.memory.forget(note.id)
        runtime.memory.remember("Rotation inventory is kept in the east room.", project="atlas")
        assert runtime.submit(Interaction("Retrieve the rotation inventory", "chat", project="atlas")).response
        assert any("east room" in m.content for m in stub.requests[1].messages)


def test_known_credential_does_not_leave_resumed_history(tmp_path):
    stub = Stub()
    with Quasar(tmp_path, config(), provider_factory=lambda *_: stub) as runtime:
        first = runtime.submit(Interaction("Earlier clean request", "chat"))
        runtime.submit(Interaction(f"Rotation inventory {MARKER}", "chat", first.conversation_id))
    stub = Stub()
    with Quasar(tmp_path, config(marker=MARKER), provider_factory=lambda *_: stub) as runtime:
        result = runtime.submit(Interaction("Continue the discussion", "chat", first.conversation_id))
        assert result.response and result.context.history_turns == 1
        messages = stub.requests[0].messages
        assert [m.role for m in messages] == ["system", "user", "assistant", "user"]
        assert messages[1].content == "Earlier clean request"
        assert all(MARKER not in m.content for m in messages)
        assert MARKER in runtime.history(first.conversation_id)[1].request
        with pytest.raises(RuntimeError, match="configured credential") as caught:
            runtime.submit(Interaction(MARKER, "chat"))
        assert MARKER not in str(caught.value)
        assert len(stub.requests) == 1


def test_mandatory_system_message_is_checked_before_dispatch(tmp_path, monkeypatch):
    stub = Stub()
    monkeypatch.setattr("cassini.runtime_context.SYSTEM", f"Synthetic system message {MARKER}")
    with Quasar(tmp_path, config(marker=MARKER), provider_factory=lambda *_: stub) as runtime:
        result = runtime.submit(Interaction("Ordinary request", "chat"))
        assert result.error == "credential_context"
        assert MARKER not in repr(result)
        assert stub.requests == []
        assert runtime.history(result.conversation_id)[0].status == "failed"


def test_provider_factory_receives_its_own_authentication_value(tmp_path):
    built = {}
    stub = Stub()

    def factory(settings, key):
        built[settings.name] = key
        return stub

    with Quasar(tmp_path, config(marker=MARKER), provider_factory=factory) as runtime:
        runtime.submit(Interaction("Ordinary request", "chat"))
    assert built == {"stub": None, "other": MARKER}
