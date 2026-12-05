import argparse
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cassini.config import Config, ConfigError, MissingKeyError, load_config  # noqa: E402
from cassini.contracts import ChatMessage, ModelRequest, Provider  # noqa: E402
from cassini.openai_provider import OpenAICompatProvider  # noqa: E402


@dataclass(frozen=True)
class SmokeResult:
    provider: str
    model: str
    ok: bool
    latency_ms: int
    finish_reason: str | None
    usage_reported: bool
    error: str | None


def smoke_target(
    provider: Provider, model: str, clock: Callable[[], float] = time.monotonic
) -> SmokeResult:
    request = ModelRequest(
        "smoke", (ChatMessage("user", 'Reply with the single word "pong".'),), max_tokens=64
    )
    start = clock()
    try:
        response = provider.complete(model, request)
        finish_reason = response.finish_reason
        usage_reported = response.usage.prompt_tokens + response.usage.completion_tokens > 0
        error = None if response.text.strip() else "empty response"
    except Exception as exc:
        finish_reason, usage_reported = None, False
        error = f"{type(exc).__name__}: {exc}"
    latency_ms = int((clock() - start) * 1000)
    return SmokeResult(
        provider.name, model, error is None, latency_ms, finish_reason, usage_reported, error
    )


def format_line(result: SmokeResult) -> str:
    target = f"{result.provider} {result.model} {result.latency_ms}ms"
    if result.ok:
        usage = "yes" if result.usage_reported else "no"
        line = f"OK {target} finish={result.finish_reason} usage={usage}"
    else:
        line = f"FAIL {target} {result.error}"
    return " ".join(line.splitlines())


def _adapter(config: Config, name: str) -> tuple[Provider, str | None] | None:
    settings = config.providers[name]
    if settings.paid:
        print(f"SKIP {name} paid inference is disabled")
        return None
    try:
        key = config.api_key(name)
    except MissingKeyError:
        print(f"SKIP {name} no key in env")
        return None
    return OpenAICompatProvider(name, settings.base_url, key, timeout=settings.timeout), key


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe configured model targets.")
    parser.add_argument("--role")
    args = parser.parse_args()
    try:
        config = load_config(Path("cassini.toml"))
    except ConfigError:
        print("FAIL could not load cassini.toml")
        return 1
    if args.role is not None and args.role not in config.roles:
        print("FAIL unknown role")
        return 1
    roles = [config.roles[args.role]] if args.role is not None else config.roles.values()
    targets = dict.fromkeys(target for role in roles for target in role)
    providers = {}
    success = False
    for target in targets:
        name = target.provider
        if name not in providers:
            providers[name] = _adapter(config, name)
        if providers[name] is not None:
            provider, key = providers[name]
            result = smoke_target(provider, target.model)
            line = format_line(result)
            print(line.replace(key, "[redacted]") if key else line)
            success |= result.ok
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
