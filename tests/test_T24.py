from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import ModelResponse, Usage
from cassini.runtime import Quasar
from cassini.runtime_contracts import Interaction


def test_paid_provider_is_never_built_and_storage_failure_keeps_reply(tmp_path, monkeypatch):
    class Fake:
        name = "free"
        calls = 0

        def complete(self, model, request):
            self.calls += 1
            return ModelResponse("answer", Usage(1, 1), self.name, model)

    fake = Fake()

    def factory(settings, key):
        assert not settings.paid
        return fake

    config = Config({
        "paid": ProviderConfig("paid", "https://example.test", None, paid=True),
        "free": ProviderConfig("free", "http://127.0.0.1", None),
    }, {"chat": (RoleTarget("paid", "m"), RoleTarget("free", "m"))})

    def fail(*args, **kwargs):
        raise OSError("private storage error")

    with Quasar(tmp_path, config, provider_factory=factory) as runtime:
        monkeypatch.setattr(runtime._store, "finish", fail)
        outcome = runtime.submit(Interaction("hello", "chat"))
        assert outcome.response.text == "answer"
        assert outcome.persistence_error
        assert fake.calls == 1
        assert runtime.history(outcome.conversation_id)[0].status == "incomplete"
