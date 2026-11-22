import math

import pytest

from cassini.config import Config, ProviderConfig
from cassini.ratelimit import Limits, RateLimiter


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_rpm_limit_blocks_then_frees():
    clock = Clock()
    limiter = RateLimiter({"a": Limits(rpm=2)}, clock=clock)
    assert limiter.try_acquire("a", 0) == 0.0
    clock.t += 1
    assert limiter.try_acquire("a", 0) == 0.0
    clock.t += 1
    assert limiter.try_acquire("a", 0) == 58.0
    clock.t = 1060.0
    assert limiter.try_acquire("a", 0) == 0.0
    assert limiter.try_acquire("a", 0) == 1.0


def test_tpm_limit_counts_tokens():
    clock = Clock()
    limiter = RateLimiter({"a": Limits(tpm=1000)}, clock=clock)
    assert limiter.try_acquire("a", 600) == 0.0
    clock.t += 10
    assert limiter.try_acquire("a", 600) == 50.0
    assert limiter.try_acquire("a", 400) == 0.0
    clock.t = 1060.0
    assert limiter.try_acquire("a", 600) == 0.0


def test_request_larger_than_tpm_can_never_run():
    limiter = RateLimiter({"a": Limits(tpm=1000)}, clock=Clock())
    assert limiter.try_acquire("a", 1001) == math.inf
    assert limiter.try_acquire("a", 1000) == 0.0


def test_tpm_wait_frees_enough_tokens():
    clock = Clock()
    limiter = RateLimiter({"a": Limits(tpm=1000)}, clock=clock)
    for tokens in (300, 300, 300):
        assert limiter.try_acquire("a", tokens) == 0.0
        clock.t += 10
    assert limiter.try_acquire("a", 500) == 40.0


def test_both_limits_use_the_longer_wait():
    clock = Clock()
    limiter = RateLimiter({"a": Limits(rpm=2, tpm=1000)}, clock=clock)
    assert limiter.try_acquire("a", 100) == 0.0
    clock.t += 10
    assert limiter.try_acquire("a", 800) == 0.0
    clock.t += 10
    assert limiter.try_acquire("a", 300) == 50.0


def test_providers_are_independent():
    limiter = RateLimiter({"a": Limits(rpm=1), "b": Limits(rpm=1)}, clock=Clock())
    assert limiter.try_acquire("a", 0) == 0.0
    assert limiter.try_acquire("b", 0) == 0.0
    assert limiter.try_acquire("a", 0) > 0


def test_unlimited_provider_is_always_allowed():
    limiter = RateLimiter({"a": Limits()}, clock=Clock())
    assert all(limiter.try_acquire("a", 10**9) == 0.0 for _ in range(100))


def test_unknown_provider_and_negative_tokens_are_rejected():
    limiter = RateLimiter({"a": Limits()}, clock=Clock())
    with pytest.raises(ValueError):
        limiter.try_acquire("nope", 1)
    with pytest.raises(ValueError):
        limiter.try_acquire("a", -1)


def test_from_config_reads_provider_limits():
    providers = {
        "a": ProviderConfig("a", "https://x.example/v1", "K", rpm=1),
        "b": ProviderConfig("b", "https://y.example/v1", "K", tpm=100),
    }
    clock = Clock()
    limiter = RateLimiter.from_config(Config(providers, {}), clock=clock)
    assert limiter.try_acquire("a", 0) == 0.0
    assert limiter.try_acquire("a", 0) == 60.0
    assert limiter.try_acquire("b", 101) == math.inf
