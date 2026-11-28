import sqlite3

import pytest

from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.contracts import (
    ChatMessage,
    ModelRequest,
    ModelResponse,
    ProviderError,
    RateLimitError,
    Usage,
)
from cassini.gateway import AllTargetsFailed, Attempt, Gateway, GatewayError, estimate_tokens
from cassini.ledger import UsageLedger
from cassini.ratelimit import Limits, RateLimiter
from cassini.spend import SpendGuard

REQUEST = ModelRequest("fast", (ChatMessage("user", "x" * 40),), max_tokens=100)  # estimate: 110


class Clock:
    def __call__(self):
        return 1000.0


class Fake:
    def __init__(self, name, *script):
        self.name = name
        self.script = list(script)
        self.calls = []

    def complete(self, model, request):
        self.calls.append((model, request))
        item = self.script.pop(0) if self.script else "ok"
        if isinstance(item, Exception):
            raise item
        return ModelResponse(item, Usage(10, 5), self.name, model)


def build(fakes, paid=(), limits=None, caps=None, cost_fn=None, ledger_path=":memory:"):
    providers = {
        f.name: ProviderConfig(f.name, "https://x.example/v1", "KEY", paid=f.name in paid)
        for f in fakes
    }
    roles = {"fast": tuple(RoleTarget(f.name, f"{f.name}-model") for f in fakes)}
    ledger = UsageLedger(ledger_path)
    limiter = RateLimiter(limits or {f.name: Limits() for f in fakes}, clock=Clock())
    spend = SpendGuard({f.name: f.name in paid for f in fakes}, caps)
    gateway = Gateway(Config(providers, roles), {f.name: f for f in fakes}, limiter, ledger, spend, cost_fn)
    return gateway, ledger


def by_provider(ledger):
    return {t.provider: t for t in ledger.totals()}


def test_first_target_answers_and_is_recorded():
    a, b = Fake("a", "hello"), Fake("b")
    gateway, ledger = build([a, b])
    response = gateway.complete(REQUEST)
    assert (response.text, response.provider, response.model) == ("hello", "a", "a-model")
    assert b.calls == []
    assert a.calls[0][0] == "a-model"
    total = by_provider(ledger)["a"]
    assert (total.calls, total.failed_calls, total.prompt_tokens, total.completion_tokens) == (1, 0, 10, 5)


def test_retryable_error_fails_over_and_both_calls_are_recorded():
    a = Fake("a", ProviderError("boom", retryable=True, status=503))
    b = Fake("b", "from b")
    gateway, ledger = build([a, b])
    assert gateway.complete(REQUEST).text == "from b"
    totals = by_provider(ledger)
    assert (totals["a"].calls, totals["a"].failed_calls, totals["a"].prompt_tokens) == (1, 1, 0)
    assert (totals["b"].calls, totals["b"].failed_calls) == (1, 0)


def test_provider_rate_limit_error_fails_over():
    a = Fake("a", RateLimitError("slow down"))
    gateway, _ = build([a, Fake("b", "from b")])
    assert gateway.complete(REQUEST).text == "from b"


def test_non_retryable_error_is_raised_without_failover():
    a = Fake("a", ProviderError("bad request", retryable=False, status=400))
    b = Fake("b")
    gateway, ledger = build([a, b])
    with pytest.raises(ProviderError) as info:
        gateway.complete(REQUEST)
    assert info.value.status == 400
    assert b.calls == []
    assert by_provider(ledger)["a"].failed_calls == 1


def test_all_targets_failing_raises_with_the_attempts():
    a = Fake("a", ProviderError("x", retryable=True, status=500))
    b = Fake("b", RateLimitError("y"))
    gateway, _ = build([a, b])
    with pytest.raises(AllTargetsFailed) as info:
        gateway.complete(REQUEST)
    assert isinstance(info.value, GatewayError)
    assert info.value.attempts == [
        Attempt("a", "a-model", "provider_error"),
        Attempt("b", "b-model", "provider_error"),
    ]
    assert info.value.retry_after == 30.0


def test_rate_limited_target_is_skipped_without_being_called():
    a, b = Fake("a", "first"), Fake("b", "second")
    gateway, ledger = build([a, b], limits={"a": Limits(rpm=1), "b": Limits()})
    assert gateway.complete(REQUEST).text == "first"
    assert gateway.complete(REQUEST).text == "second"
    assert len(a.calls) == 1
    assert {name: t.calls for name, t in by_provider(ledger).items()} == {"a": 1, "b": 1}


def test_all_rate_limited_reports_retry_after():
    a, b = Fake("a"), Fake("b")
    gateway, _ = build([a, b], limits={"a": Limits(rpm=1), "b": Limits(rpm=1)})
    gateway.complete(REQUEST)
    gateway.complete(REQUEST)
    with pytest.raises(AllTargetsFailed) as info:
        gateway.complete(REQUEST)
    assert [x.reason for x in info.value.attempts] == ["rate_limited", "rate_limited"]
    assert info.value.retry_after == 60.0


def test_request_too_large_for_every_target_has_no_retry_after():
    gateway, _ = build([Fake("a"), Fake("b")], limits={"a": Limits(tpm=50), "b": Limits(tpm=50)})
    with pytest.raises(AllTargetsFailed) as info:
        gateway.complete(REQUEST)
    assert [x.reason for x in info.value.attempts] == ["rate_limited", "rate_limited"]
    assert info.value.retry_after is None


def test_limiter_is_charged_the_estimate():
    a, b = Fake("a"), Fake("b")
    gateway, _ = build([a, b], limits={"a": Limits(tpm=200), "b": Limits()})
    assert gateway.complete(REQUEST).provider == "a"
    assert gateway.complete(REQUEST).provider == "b"


def test_paid_target_without_a_cap_is_skipped():
    a, b = Fake("a"), Fake("b")
    gateway, _ = build([a, b], paid={"a"}, cost_fn=lambda p, m, u: 0.25)
    assert gateway.complete(REQUEST).provider == "b"
    assert a.calls == []


def test_paid_target_without_a_cost_function_is_skipped():
    a = Fake("a")
    gateway, _ = build([a], paid={"a"}, caps={"a": 10.0})
    with pytest.raises(AllTargetsFailed) as info:
        gateway.complete(REQUEST)
    assert info.value.attempts == [Attempt("a", "a-model", "spend_blocked")]
    assert a.calls == []


def test_paid_target_records_cost_and_stops_after_the_cap():
    a, b = Fake("a"), Fake("b")
    gateway, ledger = build([a, b], paid={"a"}, caps={"a": 1.0}, cost_fn=lambda p, m, u: 0.75)
    assert gateway.complete(REQUEST).provider == "a"
    assert ledger.spent("a") == 0.75
    assert gateway.complete(REQUEST).provider == "a"
    assert ledger.spent("a") == 1.5
    assert gateway.complete(REQUEST).provider == "b"
    assert len(a.calls) == 2


def test_free_calls_cost_nothing():
    gateway, ledger = build([Fake("a")], cost_fn=lambda p, m, u: 99.0)
    gateway.complete(REQUEST)
    assert ledger.spent("a") == 0.0


def test_unknown_role_is_rejected():
    gateway, _ = build([Fake("a")])
    with pytest.raises(GatewayError, match="nope"):
        gateway.complete(ModelRequest("nope", REQUEST.messages))


def test_every_configured_provider_needs_an_implementation():
    providers = {n: ProviderConfig(n, "https://x.example/v1", "KEY") for n in ("a", "b")}
    roles = {"fast": (RoleTarget("a", "m"), RoleTarget("b", "m"))}
    with pytest.raises(ValueError, match="b"):
        Gateway(
            Config(providers, roles),
            {"a": Fake("a")},
            RateLimiter({"a": Limits(), "b": Limits()}, clock=Clock()),
            UsageLedger(":memory:"),
            SpendGuard({"a": False, "b": False}),
        )


def test_estimate_tokens():
    assert estimate_tokens(REQUEST) == 110
    assert estimate_tokens(ModelRequest("fast", ())) == 0
    request = ModelRequest("fast", (ChatMessage("user", "abc"), ChatMessage("user", "de")))
    assert estimate_tokens(request) == 2


def test_task_id_reaches_the_ledger(tmp_path):
    path = tmp_path / "usage.db"
    gateway, ledger = build([Fake("a")], ledger_path=path)
    gateway.complete(REQUEST, task_id="task-7")
    ledger.close()
    con = sqlite3.connect(path)
    rows = con.execute("SELECT provider, role, task_id, ok FROM usage").fetchall()
    con.close()
    assert rows == [("a", "fast", "task-7", 1)]
