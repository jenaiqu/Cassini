import pytest

from cassini.config import Config, ProviderConfig, RoleTarget
from tools import smoke


@pytest.mark.parametrize("mixed", [False, True])
def test_smoke_skips_paid_before_key_lookup_or_dispatch(monkeypatch, capsys, mixed):
    paid = RoleTarget("paid", "paid-model")
    local = RoleTarget("local", "free-model")
    providers = {
        "paid": ProviderConfig("paid", "https://paid.invalid/v1", "MOCK_KEY", paid=True),
        "local": ProviderConfig("local", "http://127.0.0.1/v1", None),
    }
    config = Config(providers, {"chat": (paid, local, local) if mixed else (paid,)})
    calls = []

    def key(_, provider):
        calls.append(("key", provider))
        return None

    def build(name, *_args, **_options):
        calls.append(("adapter", name))
        return name

    def probe(name, model):
        calls.append(("probe", name))
        return smoke.SmokeResult(name, model, True, 1, None, False, None)

    monkeypatch.setattr("sys.argv", ["smoke.py", "--role", "chat"])
    monkeypatch.setattr(smoke, "load_config", lambda _: config)
    monkeypatch.setattr(Config, "api_key", key)
    monkeypatch.setattr(smoke, "OpenAICompatProvider", build)
    monkeypatch.setattr(smoke, "smoke_target", probe)
    assert smoke.main() == (0 if mixed else 1)
    assert calls == ([("key", "local"), ("adapter", "local"), ("probe", "local")] if mixed else [])
    assert "SKIP paid" in capsys.readouterr().out
