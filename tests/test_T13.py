"""T13: the gateway survives bad keys and bookkeeping failures, honors provider
cooldowns, and reports every skipped target. The ledger is safe to share."""
import math
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from cassini.contracts import (
    ChatMessage, Decision, ModelRequest, ModelResponse, ProviderError, RateLimitError, Usage,
)
from cassini.gateway import AllTargetsFailed, Attempt, Gateway
from cassini.ledger import LedgerError, UsageLedger
from cassini.ratelimit import Limits, RateLimiter

REQUEST = ModelRequest("worker", (ChatMessage("user", "hi"),))
OK = "ok"
RECORD = object()


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class FakeProvider:
    """Plays its script in order (an exception is raised, OK returns a reply);
    once one item is left, that item repeats."""

    def __init__(self, name, script):
        self.name = name
        self.script = list(script) or [OK]
        self.calls = 0

    def complete(self, model, request):
        self.calls += 1
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        return ModelResponse("ok", Usage(1, 1), self.name, model, "stop")


class FakeLedger:
    def __init__(self):
        self.records = []
        self.fail = False

    def record(self, **kwargs):
        if self.fail:
            raise RuntimeError("disk full")
        self.records.append(kwargs)


class FakeSpend:
    def __init__(self):
        self.records = []
        self.fail_record = False

    def check(self, provider, cost):
        return Decision.ALLOW

    def record(self, provider, cost):
        if self.fail_record:
            raise RuntimeError("spend store down")
        self.records.append((provider, cost))


def build(names, script=None, paid=(), cost_fn=None, on_attempt=RECORD):
    script = script or {}
    clock = Clock()
    providers = {name: FakeProvider(name, script.get(name, [])) for name in names}
    config = SimpleNamespace(
        roles={"worker": [SimpleNamespace(provider=n, model=f"m-{n}") for n in names]},
        providers={n: SimpleNamespace(paid=n in paid) for n in names},
    )
    events = []
    if on_attempt is RECORD:
        on_attempt = lambda task_id, attempt: events.append((task_id, attempt))  # noqa: E731
    ledger, spend = FakeLedger(), FakeSpend()
    limiter = RateLimiter({n: Limits() for n in names}, clock)
    gateway = Gateway(
        config, providers, limiter, ledger, spend, cost_fn=cost_fn, on_attempt=on_attempt
    )
    return SimpleNamespace(
        gateway=gateway, providers=providers, clock=clock, ledger=ledger, spend=spend,
        events=events,
    )


def reasons(env):
    return [(attempt.provider, attempt.reason) for _, attempt in env.events]


# --- failing over on target-level errors ---------------------------------------

@pytest.mark.parametrize("status, reason", [
    (401, "auth_failed"), (403, "auth_failed"), (404, "model_not_found"),
])
def test_target_level_failures_fail_over(status, reason):
    error = ProviderError("nope", retryable=False, status=status)
    env = build(["a", "b"], script={"a": [error]})
    response = env.gateway.complete(REQUEST, task_id="t1")
    assert response.provider == "b"
    assert env.events == [("t1", Attempt("a", "m-a", reason))]
    assert [record.get("ok", True) for record in env.ledger.records] == [False, True]


@pytest.mark.parametrize("status", [400, 413, 422, None])
def test_request_level_failures_still_abort(status):
    error = ProviderError("bad request", retryable=False, status=status)
    env = build(["a", "b"], script={"a": [error]})
    with pytest.raises(ProviderError):
        env.gateway.complete(REQUEST)
    assert env.providers["b"].calls == 0
    assert env.ledger.records[0]["ok"] is False


def test_every_rejected_key_is_reported():
    error = ProviderError("no", retryable=False, status=401)
    env = build(["a", "b"], script={"a": [error], "b": [error]})
    with pytest.raises(AllTargetsFailed) as caught:
        env.gateway.complete(REQUEST)
    assert caught.value.attempts == [
        Attempt("a", "m-a", "auth_failed"), Attempt("b", "m-b", "auth_failed"),
    ]
    assert caught.value.retry_after is None


# --- cooldowns ---------------------------------------------------------------

@pytest.mark.parametrize("error, cooldown", [
    (RateLimitError("slow", retry_after=5), 5),
    (RateLimitError("slow"), 30),
    (RateLimitError("slow", retry_after=86400), 3600),
    (ProviderError("busy", retryable=True, status=503, retry_after=12), 12),
    (ProviderError("bad key", retryable=False, status=401), 300),
    (ProviderError("bad key", retryable=False, status=403), 300),
])
def test_a_failing_provider_cools_down(error, cooldown):
    env = build(["a", "b"], script={"a": [error, OK]})
    env.gateway.complete(REQUEST)
    assert env.providers["a"].calls == 1
    env.clock.advance(cooldown - 1)
    env.gateway.complete(REQUEST)
    assert env.providers["a"].calls == 1
    env.clock.advance(2)
    assert env.gateway.complete(REQUEST).provider == "a"
    assert env.providers["a"].calls == 2


def test_plain_server_errors_do_not_cool_down():
    error = ProviderError("down", retryable=True, status=503)
    env = build(["a", "b"], script={"a": [error, OK]})
    env.gateway.complete(REQUEST)
    assert env.gateway.complete(REQUEST).provider == "a"


def test_a_missing_model_does_not_block_the_whole_provider():
    error = ProviderError("gone", retryable=False, status=404)
    env = build(["a", "b"], script={"a": [error, OK]})
    env.gateway.complete(REQUEST)
    assert env.gateway.complete(REQUEST).provider == "a"


def test_a_cooling_provider_is_skipped_as_rate_limited():
    env = build(["a", "b"], script={"a": [RateLimitError("slow", retry_after=5)]})
    env.gateway.complete(REQUEST, task_id="t")
    env.gateway.complete(REQUEST, task_id="t")
    assert reasons(env) == [("a", "provider_error"), ("a", "rate_limited")]


@pytest.mark.parametrize("hint, expected", [(5, 5), (None, 30), (86400, 3600)])
def test_the_providers_wait_hint_reaches_the_caller(hint, expected):
    env = build(["a"], script={"a": [RateLimitError("slow", retry_after=hint)]})
    with pytest.raises(AllTargetsFailed) as caught:
        env.gateway.complete(REQUEST)
    assert caught.value.retry_after == expected


def test_the_remaining_wait_shrinks_as_time_passes():
    env = build(["a"], script={"a": [RateLimitError("slow", retry_after=5)]})
    with pytest.raises(AllTargetsFailed):
        env.gateway.complete(REQUEST)
    env.clock.advance(2)
    with pytest.raises(AllTargetsFailed) as caught:
        env.gateway.complete(REQUEST)
    assert caught.value.attempts == [Attempt("a", "m-a", "rate_limited")]
    assert caught.value.retry_after == pytest.approx(3)


# --- bookkeeping never costs a response ----------------------------------------

def test_a_ledger_failure_never_loses_a_response():
    env = build(["a"])
    env.ledger.fail = True
    assert env.gateway.complete(REQUEST).provider == "a"
    assert env.gateway.ledger_errors == 1


def test_a_ledger_failure_does_not_stop_failover():
    env = build(["a", "b"], script={"a": [ProviderError("down", retryable=True, status=503)]})
    env.ledger.fail = True
    assert env.gateway.complete(REQUEST).provider == "b"
    assert env.gateway.ledger_errors == 2


def test_a_ledger_failure_does_not_hide_a_request_error():
    env = build(["a"], script={"a": [ProviderError("bad", retryable=False, status=400)]})
    env.ledger.fail = True
    with pytest.raises(ProviderError, match="bad"):
        env.gateway.complete(REQUEST)


def test_a_paid_call_is_billed():
    env = build(["a"], paid=("a",), cost_fn=lambda *args: 0.5)
    env.gateway.complete(REQUEST)
    assert env.spend.records == [("a", 0.5)]
    assert env.ledger.records[0]["cost_usd"] == 0.5


def test_if_billing_fails_the_response_is_kept_and_the_provider_is_blocked():
    env = build(["a", "b"], paid=("a",), cost_fn=lambda *args: 0.5)
    env.spend.fail_record = True
    assert env.gateway.complete(REQUEST).provider == "a"
    assert env.gateway.complete(REQUEST).provider == "b"
    assert env.providers["a"].calls == 1
    assert env.events[-1][1] == Attempt("a", "m-a", "spend_blocked")


def test_if_pricing_fails_the_response_is_kept_and_the_provider_is_blocked():
    def no_price(*args):
        raise RuntimeError("no price")

    env = build(["a", "b"], paid=("a",), cost_fn=no_price)
    assert env.gateway.complete(REQUEST).provider == "a"
    assert env.gateway.complete(REQUEST).provider == "b"
    assert env.providers["a"].calls == 1


# --- the attempt hook ------------------------------------------------------------

def test_skips_and_failures_reach_the_hook_but_successes_do_not():
    assert build(["a"]).events == []
    env = build(["a", "b"], paid=("a",), cost_fn=None)
    env.gateway.complete(REQUEST, task_id="t9")
    assert env.events == [("t9", Attempt("a", "m-a", "spend_blocked"))]


def test_a_broken_hook_cannot_break_a_call():
    def boom(task_id, attempt):
        raise RuntimeError("hook bug")

    env = build(
        ["a", "b"], script={"a": [ProviderError("down", retryable=True, status=503)]},
        on_attempt=boom,
    )
    assert env.gateway.complete(REQUEST).provider == "b"


def test_the_hook_is_optional():
    env = build(["a", "b"], script={"a": [ProviderError("down", retryable=True)]}, on_attempt=None)
    assert env.gateway.complete(REQUEST).provider == "b"


# --- RateLimiter.penalize -------------------------------------------------------

def make_limiter(clock, **limits):
    return RateLimiter({"a": Limits(**limits)}, clock)


def test_penalize_blocks_until_time_is_up():
    clock = Clock()
    limiter = make_limiter(clock)
    limiter.penalize("a", 10)
    assert limiter.try_acquire("a", 5) == pytest.approx(10)
    clock.advance(6)
    assert limiter.try_acquire("a", 5) == pytest.approx(4)
    clock.advance(4)
    assert limiter.try_acquire("a", 5) == 0


def test_blocked_calls_do_not_use_up_quota():
    clock = Clock()
    limiter = make_limiter(clock, rpm=1)
    limiter.penalize("a", 10)
    assert limiter.try_acquire("a", 1) > 0
    assert limiter.try_acquire("a", 1) > 0
    clock.advance(10)
    assert limiter.try_acquire("a", 1) == 0
    assert limiter.try_acquire("a", 1) > 0


def test_penalties_only_ever_lengthen():
    for first, second in ((10, 3), (3, 10)):
        limiter = make_limiter(Clock())
        limiter.penalize("a", first)
        limiter.penalize("a", second)
        assert limiter.try_acquire("a", 0) == pytest.approx(10)


def test_a_zero_penalty_changes_nothing():
    limiter = make_limiter(Clock())
    limiter.penalize("a", 0)
    assert limiter.try_acquire("a", 0) == 0


@pytest.mark.parametrize("seconds", [-1, math.inf, math.nan])
def test_penalize_rejects_bad_durations(seconds):
    with pytest.raises(ValueError):
        make_limiter(Clock()).penalize("a", seconds)


def test_penalize_rejects_unknown_providers():
    with pytest.raises(ValueError):
        make_limiter(Clock()).penalize("nope", 5)


# --- UsageLedger ---------------------------------------------------------------

def test_the_ledger_uses_wal_and_a_schema_version(tmp_path):
    path = tmp_path / "usage.db"
    UsageLedger(path).close()
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert db.execute("PRAGMA user_version").fetchone()[0] == 1
    db.close()


def test_an_unversioned_ledger_is_adopted(tmp_path):
    path = tmp_path / "usage.db"
    UsageLedger(path).close()
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 0")
    db.close()
    UsageLedger(path).close()
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA user_version").fetchone()[0] == 1
    db.close()


def test_a_newer_ledger_is_refused_and_not_left_open(tmp_path):
    path = tmp_path / "usage.db"
    UsageLedger(path).close()
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(LedgerError):
        UsageLedger(path)
    path.unlink()


def test_threads_can_share_one_ledger(tmp_path):
    ledger = UsageLedger(tmp_path / "usage.db")
    errors = []

    def work():
        try:
            for _ in range(25):
                ledger.record(provider="p", model="m", role="r", usage=Usage(1, 1))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert sum(total.calls for total in ledger.totals()) == 100
    ledger.close()


def test_two_ledgers_can_share_one_file(tmp_path):
    path = tmp_path / "usage.db"
    first, second = UsageLedger(path), UsageLedger(path)
    for _ in range(10):
        first.record(provider="p", model="m", role="r", usage=Usage(1, 1))
        second.record(provider="p", model="m", role="r", usage=Usage(1, 1))
    assert sum(total.calls for total in first.totals()) == 20
    first.close()
    second.close()
