"""Operator controls for local models, separate from runtime installation."""
import argparse
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from cassini import gguf_registry
from cassini.brain_rules import refuse_secrets
from cassini.config import Config, MissingKeyError
from cassini.contracts import ChatMessage, ModelRequest, ProviderError
from cassini.gateway import Gateway, GatewayError
from cassini.ledger import UsageLedger
from cassini.local_models import PROFILES, RUNTIMES, ModelError, endpoint, model_id, models, residency
from cassini.model_settings import active, effective_config, profile_settings, state
from cassini.inference_diagnostics import capture, reply_hint
from cassini.openai_provider import configured_provider
from cassini.ratelimit import RateLimiter
from cassini.spend import SpendGuard


def arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("list", "status", "disconnect", "warm", "unload"):
        sub.add_parser(action)
    for action in ("discover", "connect"):
        command = sub.add_parser(action)
        command.add_argument("runtime", choices=RUNTIMES, nargs="?", default="ollama")
        command.add_argument("--url", help="Optional local loopback server address")
        if action == "connect":
            command.add_argument("--model", help="Exact model ID from models discover")
            command.add_argument("--gguf", help="Associate a registered file with an approved llama.cpp model")
    sub.add_parser("select").add_argument("model")
    sub.add_parser("test").add_argument("prompt")
    profile = sub.add_parser("profile")
    profile.add_argument("profile", choices=PROFILES)
    profile.add_argument("--context", type=int)
    profile.add_argument("--max-tokens", type=int)
    profile.add_argument("--temperature", type=float)
    sub.add_parser("loading").add_argument("minutes", type=int, help="Ollama warm duration, 0 for on-demand")
    command = sub.add_parser("register")
    command.add_argument("file", type=Path)
    command.add_argument("--checksum", action="store_true")
    sub.add_parser("remove").add_argument("id")


def _current(directory: Path) -> dict:
    selected = active(state(directory))
    if selected is None:
        raise ModelError("No managed primary model is selected. Run models connect first.")
    return selected


def _save(directory, previous, selected):
    def update(document):
        if document.get("active") != previous:
            raise ModelError("The primary model changed concurrently. Inspect status and try again.")
        if key := selected.get("gguf"):
            if key not in document.get("gguf", {}):
                raise ModelError("No GGUF registration has this ID.")
            if gguf_registry.file_status(document["gguf"][key]) != "header_valid":
                raise ModelError("The GGUF file is missing or changed. Check its registration first.")
        document["active"] = dict(selected, generation=uuid4().hex)
        document.pop("last_test", None)

    return state(directory, update)["active"]


def _choose(args, directory):
    prior = active(state(directory))
    if args.action == "select":
        if prior is None:
            raise ModelError("Run models connect before selecting a different model.")
        selected = dict(prior, model=model_id(args.model))
        if selected["model"] != prior["model"]:
            selected.pop("gguf", None)
        available = models(selected["runtime"], selected["endpoint"])
    else:
        url = endpoint(args.runtime, args.url)
        available = models(args.runtime, url)
        if args.model is None and len(available) != 1:
            if not available:
                raise ModelError("No models are available. Start the runtime with an installed model.")
            return dict(state="choose_model", models=available,
                        instruction=f"Run models connect {args.runtime} --model MODEL.")
        preferences = {key: prior[key] for key in ("profile", "context_limit", "max_tokens", "temperature")
                       if prior and key in prior}
        selected = dict(profile="standard") | preferences | dict(
            runtime=args.runtime, endpoint=url, model=model_id(available[0] if args.model is None else args.model))
        if prior and args.runtime == "ollama" and "warm_minutes" in prior:
            selected["warm_minutes"] = prior["warm_minutes"]
        if args.gguf:
            if args.runtime != "llama.cpp":
                raise ModelError("A registered GGUF can only be associated with an approved llama.cpp server.")
            selected["gguf"] = args.gguf
    if selected["model"] not in available:
        raise ModelError("That model is unavailable on this runtime. Run models discover.")
    return dict(state="selected", primary=_save(directory, prior, selected))


def _status(directory, legacy):
    document = state(directory)
    result = dict(profiles={name: dict(context_limit=ctx, max_tokens=tokens)
                            for name, (ctx, tokens) in PROFILES.items()},
                  host=dict(logical_cpus=os.cpu_count(), gpu_memory="unknown"),
                  registrations=[dict(entry, compatibility=gguf_registry.file_status(entry),
                                      runtime_status="external_runtime_required")
                                 for entry in document.get("gguf", {}).values()],
                  last_test=document.get("last_test"))
    try:
        selected = active(document)
    except ModelError as exc:
        return dict(result, state="configuration_error", error=str(exc))
    if selected is None:
        return dict(result, state="disconnected", legacy_chat_configured=bool(legacy and legacy.roles.get("chat")))
    context, tokens, temperature = profile_settings(selected)
    result.update(state="selected", primary=selected, connection="unavailable", available=None, loaded=None,
                  inference=dict(context_limit=context, max_tokens=tokens, temperature=temperature))
    if key := selected.get("gguf"):
        entry = document.get("gguf", {}).get(key)
        result["gguf_association"] = dict(id=key, file=gguf_registry.file_status(entry) if entry else "unregistered",
                                          relationship="owner_declared")
    try:
        listed = models(selected["runtime"], selected["endpoint"])
        result.update(connection="reachable", available=selected["model"] in listed)
        if selected["runtime"] == "ollama":
            result["loaded"] = selected["model"] in models("ollama", selected["endpoint"], loaded=True)
            result["supported_loading_commands"] = ["loading", "warm", "unload"]
    except ModelError as exc:
        result["error"] = str(exc)
    return result


def _change(args, directory):
    selected = _current(directory)
    if args.action == "profile":
        changed = dict(selected, profile=args.profile)
        for name, value in (("context_limit", args.context), ("max_tokens", args.max_tokens),
                            ("temperature", args.temperature)):
            changed.pop(name, None)
            if value is not None:
                changed[name] = value
        profile_settings(changed)
        return _save(directory, selected, changed)
    if selected["runtime"] != "ollama":
        raise ModelError("Quasar supports lifecycle controls only for Ollama.")
    if args.action == "loading":
        if not 0 <= args.minutes <= 60:
            raise ModelError("Choose an Ollama warm duration from 0 to 60 minutes.")
        return _save(directory, selected, dict(selected, warm_minutes=args.minutes))
    minutes = 0 if args.action == "unload" else selected.get("warm_minutes", 5)
    if args.action == "warm" and not minutes:
        raise ModelError("On-demand loading is selected. Set models loading MINUTES first.")
    loaded = residency(selected["endpoint"], selected["model"], minutes)
    if loaded != (minutes > 0):
        raise ModelError("Ollama did not report the requested residency state.")
    return dict(model=selected["model"], loaded=loaded)


def _keys(config):
    keys = set()
    for name in config.providers if config else ():
        try:
            key = config.api_key(name)
        except MissingKeyError:
            continue
        if key:
            keys.add(key)
    return keys


def _test(directory, prompt, legacy):
    selected = _current(directory)
    if not prompt.strip():
        raise ModelError("Enter a nonempty test prompt.")
    keys = _keys(legacy)
    if any(key in prompt for key in keys):
        raise ModelError("The prompt contains a configured credential.")
    refuse_secrets(prompt)
    config = effective_config(None, selected)
    provider, = config.providers.values()
    adapter = configured_provider(provider, None)
    _, tokens, temperature = profile_settings(selected)
    request = ModelRequest("chat", (ChatMessage("user", prompt),), tokens, temperature)
    reply = None
    with UsageLedger(directory / "usage.db") as ledger, capture() as attempts:
        gateway = Gateway(config, {provider.name: adapter}, RateLimiter.from_config(config),
                          ledger, SpendGuard({provider.name: False}))
        begun = perf_counter()
        try:
            result = gateway.complete(request)
            reply = result.text if result.text.strip() else None
        except (GatewayError, ProviderError):
            pass
        result = dict(state="verified" if reply is not None else "failed", model=selected["model"],
                      latency_ms=round((perf_counter() - begun)*1000, 2), ledger_errors=gateway.ledger_errors,
                      diagnostics={"attempts": list(attempts)})
    def save(document):
        if document.get("active") == selected:
            document["last_test"] = result

    state(directory, save)
    if reply is None:
        return dict(result, error=reply_hint(result["diagnostics"])
                    or "The selected model did not return a usable reply. Check models status.")
    for key in sorted(keys, key=len, reverse=True):
        reply = reply.replace(key, "[redacted]")
    return dict(result, response=reply)


def command(args: argparse.Namespace, directory: Path, legacy: Config | None) -> dict:
    action = args.action
    if action == "discover":
        url = endpoint(args.runtime, args.url)
        return dict(runtime=args.runtime, connection="reachable", models=models(args.runtime, url))
    if action in ("connect", "select"):
        return _choose(args, directory)
    if action == "status":
        return _status(directory, legacy)
    if action == "disconnect":
        def clear(document):
            document.pop("active", None)
            document.pop("last_test", None)
        state(directory, clear)
        return dict(state="disconnected")
    if action == "register":
        return gguf_registry.register(directory, args.file, checksum=args.checksum)
    if action == "remove":
        return gguf_registry.remove(directory, args.id)
    if action == "test":
        return _test(directory, args.prompt, legacy)
    return _change(args, directory)
