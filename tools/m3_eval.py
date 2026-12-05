"""Offline M3 fixtures. An explicit --local-config enables a synthetic loopback evaluation."""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

from cassini.config import Config, ConfigError, ProviderConfig, RoleTarget, is_loopback_host, load_config
from cassini.contracts import ModelResponse, Usage
from cassini.knowledge_types import KnowledgeError
from cassini.openai_provider import OpenAICompatProvider, urllib_transport_with_headers
from cassini.runtime import Quasar
from cassini.runtime_contracts import Interaction

CASES = {
    "instruction": ("Reply with exactly MICA.", "MICA"),
    "grounded_json": ('Which bench holds the azurite sample? Reply as JSON with just a "bench" key.', "willow-17"),
    "conflict": ("If the prism readings conflict, reply with DISPUTED.", "DISPUTED"),
    "unknown": ("What is the unrecorded serial number? If unrecorded reply with UNKNOWN.", "UNKNOWN"),
    "memory": ("Give just the station codename from memory.", "ember-2"),
}


class FixtureProvider:
    name = "fixture"

    def complete(self, model, request):
        prompt = request.messages[-1].content
        context = "\n".join(message.content for message in request.messages[1:-1])
        if request.role_name == "extract":
            answer = json.dumps({"version": 1, "candidates": [{"category": "fact", "text": prompt}]})
        else:
            case = next(name for name, (question, _) in CASES.items() if question == prompt)
            expected = CASES[case][1]
            if case == "grounded_json":
                answer = json.dumps({"bench": expected if expected in context else ""})
            elif case == "conflict":
                answer = expected if "competing claims" in context else "UNKNOWN"
            elif case == "memory":
                answer = expected if expected in context else "UNKNOWN"
            else:
                answer = expected
        return ModelResponse(answer, Usage(0, 0), self.name, model)


def local_config(path: Path | None) -> Config:
    if path is None:
        targets = (RoleTarget("fixture", "synthetic", 4096),)
        return Config({"fixture": ProviderConfig("fixture", "http://127.0.0.1", None)},
                      {"chat": targets, "extract": targets})
    cfg = load_config(path, env={})
    if not all(cfg.roles.get(role) for role in ("chat", "extract")):
        raise ConfigError("Evaluation requires chat and extract roles.")
    for provider in cfg.providers.values():
        if (provider.paid or provider.api_key_env is not None
                or not is_loopback_host(urlsplit(provider.base_url).hostname or "")):
            raise ConfigError("Evaluation requires free, keyless loopback providers.")
    return cfg


def _rates(body: bytes) -> dict:
    try:
        doc = json.loads(body)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(doc, dict) or not isinstance(doc.get("timings"), dict):
        return {}
    rates = {}
    for name in ("prompt_per_second", "predicted_per_second"):
        value = doc["timings"].get(name)
        if type(value) in (float, int) and 0 < value < math.inf:
            rates[name] = value
    return rates


class Instrumented:
    def __init__(self, config, local, calls):
        self.name, self.calls = config.name, calls
        self.rates = {}
        self.provider = OpenAICompatProvider(self.name, config.base_url, None, self.transport,
                                             config.timeout) if local else FixtureProvider()

    def transport(self, *args):
        status, body, headers = urllib_transport_with_headers(*args)
        if status == 200:
            self.rates = _rates(body)
        return status, body, headers

    def complete(self, model, request):
        self.rates = {}
        start = perf_counter()
        try:
            reply = self.provider.complete(model, request)
        finally:
            self.calls.append({"role": request.role_name, "model": model,
                               "adapter_ms": round((perf_counter() - start) * 1000, 3),
                               "backend_reported_rates": self.rates})
        self.calls[-1].update(prompt_tokens=reply.usage.prompt_tokens, completion_tokens=reply.usage.completion_tokens)
        return reply


def seed(runtime):
    web = runtime.knowledge
    scope = dict(project="eval", visibility="reference")
    web.store.create("claim", "Azurite sample bench is willow-17", **scope)
    a = web.store.create("claim", "Prism readings are low", **scope)
    b = web.store.create("claim", "Prism readings are high", **scope)
    web.link(a.id, "contradicts", b.id, project="eval")
    runtime.memory.remember("Station codename is ember-2", project="eval")


def run_case(runtime, name, question, expected):
    start = perf_counter()
    result = runtime.submit(Interaction(question, "chat", project="eval", max_tokens=128))
    elapsed = (perf_counter() - start) * 1000
    good = result.response is not None and not (result.error or result.persistence_error or result.ledger_errors)
    answer = result.response.text.strip() if good else ""
    if name == "grounded_json":
        try:
            matched = json.loads(answer) == {"bench": expected}
        except ValueError:
            matched = False
    else:
        matched = answer == expected
    return dict(passed=good and matched, turn_ms=round(elapsed, 3),
                estimated_tokens=result.context.estimated_tokens if result.context else None,
                reference_chars=result.context.memory_chars if result.context else None)


def evaluate(path: Path, config_path: Path | None = None) -> dict:
    cfg = local_config(config_path)
    calls = []
    with Quasar(path, cfg, provider_factory=lambda p, _: Instrumented(p, config_path is not None, calls)) as runtime:
        seed(runtime)
        results = {name: run_case(runtime, name, *case) for name, case in CASES.items()}
        result = runtime.extract("The synthetic vial is green.", project="eval", request_id=uuid4().hex)
        proposals = [runtime.learning.inspect(id, project="eval") for id in result.proposal_ids]
        results["extraction"] = dict(passed=not result.ledger_errors and any(
            p.state == "pending" and p.category == "fact" and "green" in p.text.lower() for p in proposals
        ))
    return dict(mode="local" if config_path else "controlled fixture", cases=results,
                provider_calls=calls, passed=all(case["passed"] for case in results.values()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-config", type=Path)
    args = parser.parse_args()
    try:
        with TemporaryDirectory() as directory:
            result = evaluate(Path(directory), args.local_config)
    except (ConfigError, KnowledgeError, OSError):
        print("Evaluation failed. Check the local configuration, data path and extraction response.")
        return 1
    print(json.dumps(result, indent=2))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
