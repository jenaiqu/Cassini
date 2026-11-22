import dataclasses

import pytest

from cassini.config import ConfigError, MissingKeyError, load_config

VALID = """
[providers.groq]
base_url = "https://api.groq.com/openai/v1"
api_key_env = "GROQ_API_KEY"
rpm = 30
tpm = 6000

[providers.nvidia]
base_url = "https://integrate.api.nvidia.com/v1"
api_key_env = "NVIDIA_API_KEY"
rpm = 40

[providers.paidco]
base_url = "https://api.paidco.example/v1"
api_key_env = "PAIDCO_API_KEY"
paid = true

[providers.local]
base_url = "http://localhost:11434/v1"
api_key_env = "LOCAL_API_KEY"

[roles]
fast = ["groq:llama-3.3-70b-versatile", "nvidia:meta/llama-3.1-70b-instruct"]
code = ["nvidia:meta/llama-3.1-70b-instruct"]
offline = ["local:llama3:8b"]
"""


def write(tmp_path, text):
    path = tmp_path / "cassini.toml"
    path.write_text(text, encoding="utf-8")
    return path


def load(tmp_path, text=VALID, env=None):
    return load_config(write(tmp_path, text), env={} if env is None else env)


def test_providers_are_loaded(tmp_path):
    cfg = load(tmp_path)
    groq = cfg.providers["groq"]
    assert (groq.name, groq.base_url, groq.api_key_env) == (
        "groq",
        "https://api.groq.com/openai/v1",
        "GROQ_API_KEY",
    )
    assert (groq.paid, groq.rpm, groq.tpm) == (False, 30, 6000)
    assert cfg.providers["nvidia"].tpm is None
    assert cfg.providers["paidco"].paid is True


def test_roles_keep_their_order(tmp_path):
    cfg = load(tmp_path)
    chain = [(t.provider, t.model) for t in cfg.roles["fast"]]
    assert chain == [
        ("groq", "llama-3.3-70b-versatile"),
        ("nvidia", "meta/llama-3.1-70b-instruct"),
    ]


def test_model_may_contain_colons(tmp_path):
    target = load(tmp_path).roles["offline"][0]
    assert (target.provider, target.model) == ("local", "llama3:8b")


def test_config_objects_are_frozen(tmp_path):
    cfg = load(tmp_path)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.providers["groq"].rpm = 1


def test_api_key_comes_from_env(tmp_path):
    cfg = load(tmp_path, env={"GROQ_API_KEY": "k1"})
    assert cfg.api_key("groq") == "k1"


def test_missing_or_blank_key_raises(tmp_path):
    cfg = load(tmp_path, env={"GROQ_API_KEY": "   "})
    with pytest.raises(MissingKeyError):
        cfg.api_key("groq")
    with pytest.raises(MissingKeyError):
        cfg.api_key("nvidia")


def test_missing_key_is_a_config_error():
    assert issubclass(MissingKeyError, ConfigError)


def test_keys_never_appear_in_repr(tmp_path):
    cfg = load(tmp_path, env={"GROQ_API_KEY": "supersecret"})
    cfg.api_key("groq")
    assert "supersecret" not in repr(cfg)


def test_env_defaults_to_os_environ(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "from-os")
    cfg = load_config(write(tmp_path, VALID))
    assert cfg.api_key("groq") == "from-os"


def test_secret_in_file_is_rejected(tmp_path):
    bad = VALID.replace("rpm = 30", 'rpm = 30\napi_key = "sk-123"')
    with pytest.raises(ConfigError, match="groq"):
        load(tmp_path, bad)


def test_missing_base_url_is_rejected(tmp_path):
    bad = VALID.replace('base_url = "https://api.groq.com/openai/v1"\n', "")
    with pytest.raises(ConfigError, match="groq"):
        load(tmp_path, bad)


def test_plain_http_is_rejected_except_local(tmp_path):
    bad = VALID.replace("https://api.groq.com/openai/v1", "http://api.groq.com/openai/v1")
    with pytest.raises(ConfigError, match="groq"):
        load(tmp_path, bad)
    assert load(tmp_path).providers["local"].base_url == "http://localhost:11434/v1"


@pytest.mark.parametrize("bad_value", ["0", "-5", '"fast"', "1.5"])
def test_bad_rate_limits_are_rejected(tmp_path, bad_value):
    bad = VALID.replace("rpm = 30", f"rpm = {bad_value}")
    with pytest.raises(ConfigError, match="groq"):
        load(tmp_path, bad)


def test_role_with_unknown_provider_is_rejected(tmp_path):
    bad = VALID + '\nbroken = ["nope:model"]\n'
    with pytest.raises(ConfigError, match="nope"):
        load(tmp_path, bad)


def test_empty_role_is_rejected(tmp_path):
    bad = VALID + "\nempty = []\n"
    with pytest.raises(ConfigError, match="empty"):
        load(tmp_path, bad)


def test_role_entry_without_colon_is_rejected(tmp_path):
    bad = VALID + '\nbroken = ["groq"]\n'
    with pytest.raises(ConfigError, match="broken"):
        load(tmp_path, bad)


def test_no_providers_is_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load(tmp_path, '[roles]\nfast = ["x:y"]\n')


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="missing.toml"):
        load_config(tmp_path / "missing.toml", env={})


def test_invalid_toml_is_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load(tmp_path, "this is = = not toml")
