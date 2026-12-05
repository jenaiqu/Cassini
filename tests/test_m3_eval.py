import pytest

from cassini.config import ConfigError
from tools.m3_eval import _rates, evaluate, local_config


def test_offline_harness_checks_six_real_paths(tmp_path):
    result = evaluate(tmp_path)
    assert result["passed"] and result["mode"] == "controlled fixture"
    assert len(result["provider_calls"]) == 6
    assert result["cases"]["grounded_json"]["reference_chars"] > 0
    assert all(not call["backend_reported_rates"] for call in result["provider_calls"])


def test_evaluation_rejects_a_remote_fallback_and_paid_local(tmp_path):
    path = tmp_path / "fixture.toml"
    for settings in ('base_url="https://remote.invalid"\napi_key_env="SYNTHETIC"',
                     'base_url="http://127.0.0.1"\nkeyless=true\npaid=true'):
        path.write_text(f'[providers.p]\n{settings}\n[roles]\nchat=["p:m"]\nextract=["p:m"]', encoding="utf-8")
        with pytest.raises(ConfigError, match="loopback"):
            local_config(path)


def test_throughput_only_uses_positive_backend_measurements():
    assert _rates(b'{"usage":{"completion_tokens":9}}') == {}
    assert _rates(b'{"timings":{"prompt_per_second":3.25,"predicted_per_second":false}}') == {
        "prompt_per_second": 3.25,
    }
