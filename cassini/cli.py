from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from cassini import __version__
from cassini.brain_contracts import BrainError
from cassini.config import Config, ConfigError, ModelError, load_config
from cassini.knowledge_types import KnowledgeError
from cassini.runtime_contracts import Interaction, Outcome, RuntimeError

if TYPE_CHECKING:
    from cassini.runtime import Quasar


def _generation(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--role", default="chat")
    parser.add_argument("--project")
    parser.add_argument("--max-tokens", type=int)


def _memory_options(commands: argparse.ArgumentParser) -> None:
    sub = commands.add_subparsers(dest="action", required=True)
    remember = sub.add_parser("remember", help="Save an explicit memory")
    remember.add_argument("text")
    remember.add_argument("--kind", default="note")
    remember.add_argument("--project")
    remember.add_argument("--tag", action="append", default=[])
    remember.add_argument("--pinned", action="store_true")
    search = sub.add_parser("search", help="Search memory")
    search.add_argument("query")
    search.add_argument("--project")
    listing = sub.add_parser("list", help="List recent memories")
    listing.add_argument("--project")
    for name in ("get", "update", "forget"):
        command = sub.add_parser(name, help=f"{name.capitalize()} a memory by ID")
        command.add_argument("id", type=int)
        if name == "update":
            command.add_argument("--text")
            tags = command.add_mutually_exclusive_group()
            tags.add_argument("--tag", action="append")
            tags.add_argument("--clear-tags", action="store_true")
            command.add_argument("--pinned", action=argparse.BooleanOptionalAction)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quasar", description="Quasar personal intelligence runtime")
    home = Path.home() / ".quasar"
    parser.add_argument("--data-dir", type=Path, default=home / "data")
    parser.add_argument("--config", type=Path, default=home / "cassini.toml")
    commands = parser.add_subparsers(dest="command", required=True)
    ask = commands.add_parser("ask", help="Send one request")
    ask.add_argument("text")
    ask.add_argument("--conversation")
    _generation(ask)
    chat = commands.add_parser("chat", help="Start an interactive conversation")
    chat.add_argument("--conversation")
    _generation(chat)
    conversations = commands.add_parser("conversations", help="Inspect or resume a conversation")
    sub = conversations.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="List conversation IDs")
    sub.add_parser("show", help="Print recent turns").add_argument("conversation")
    resume = sub.add_parser("resume", help="Resume interactive chat")
    resume.add_argument("conversation")
    _generation(resume)
    _memory_options(commands.add_parser("memory", help="Manage persistent memory"))
    commands.add_parser("mission", add_help=False, help="Inspect and advance local missions")
    commands.add_parser("background", add_help=False, help="Manage local background work")
    commands.add_parser("ops", add_help=False, help="Local operational jobs and approvals")
    commands.add_parser("knowledge", add_help=False, help="Inspect and maintain structured knowledge")
    commands.add_parser("models", add_help=False, help="Connect and manage local models")
    commands.add_parser("status", help="Show local runtime status")
    commands.add_parser("diagnostics", help="Show runtime and database information")
    commands.add_parser("version", help="Print the application version")
    return parser


def _json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False))


def _memory(runtime: Quasar, args: argparse.Namespace) -> int:
    brain = runtime.memory
    action = args.action
    if action == "remember":
        _json(asdict(brain.remember(
            args.text, kind=args.kind, project=args.project, tags=args.tag, pinned=args.pinned,
        )))
    elif action == "search":
        _json([asdict(hit) for hit in brain.recall(args.query, project=args.project)])
    elif action == "list":
        _json([asdict(item) for item in brain.list_memories(project=args.project)])
    elif action == "update":
        _json(asdict(brain.update(
            args.id, text=args.text, tags=[] if args.clear_tags else args.tag, pinned=args.pinned,
        )))
    elif action == "forget":
        removed = brain.forget(args.id)
        _json({"id": args.id, "forgotten": removed})
        return 0 if removed else 1
    else:
        item = brain.get(args.id)
        _json(asdict(item) if item else None)
        return 0 if item else 1
    return 0


def _terminal_text(text: str) -> str:
    return "".join(c for c in text if c in "\n\t" or 32 <= ord(c) < 127 or ord(c) >= 160)


def _emit(result: Outcome) -> int:
    if result.response is not None:
        print(_terminal_text(result.response.text))
        if result.response.finish_reason == "length":
            print("The model reached its output limit.", file=sys.stderr)
    if result.error:
        messages = {
            "no_free_target": "No free provider is available for this role. Check config and credentials.",
            "context_capacity": "No model target can fit the request.",
            "credential_context": "The model request could not be sent safely.",
            "targets_exhausted": "All model targets failed or are on cooldown.",
            "provider_failed": "A provider rejected the request.",
            "memory_unavailable": "Could not read the local memory database.",
            "inference_unavailable": "Inference failed.",
            "invalid_response": "The model returned an invalid or empty reply.",
        }
        print(messages[result.error], file=sys.stderr)
    if result.retry_after is not None:
        print(f"Suggested retry in {result.retry_after:.1f} seconds.", file=sys.stderr)
    if result.ledger_errors:
        print("Could not record all model usage.", file=sys.stderr)
    if result.persistence_error:
        print("Could not save the outcome. The request may appear incomplete.", file=sys.stderr)
    return 1 if result.error or result.persistence_error or result.ledger_errors else 0


def _interaction(args: argparse.Namespace, text: str) -> Interaction:
    return Interaction(text, args.role, args.conversation, args.project, args.max_tokens, args.temperature)


def _chat(runtime: Quasar, args: argparse.Namespace) -> int:
    if args.conversation:
        for turn in runtime.history(args.conversation):
            print(_terminal_text(f"You: {turn.request}"))
            print(_terminal_text(f"Quasar: {turn.reply}") if turn.reply is not None else f"[{turn.status}]")
    while True:
        try:
            text = input("You: ")
        except EOFError:
            return 0
        if not text.strip():
            continue
        result = runtime.submit(_interaction(args, text))
        if args.conversation is None:
            print(f"Conversation: {result.conversation_id}", file=sys.stderr)
        args.conversation = result.conversation_id
        _emit(result)


def _models(config: Config | None) -> int:
    _json({
        "roles": {name: [asdict(target) for target in targets]
                  for name, targets in config.roles.items()} if config else {},
        "providers": {
            name: {"paid": item.paid, "keyless": item.api_key_env is None, "timeout": item.timeout}
            for name, item in config.providers.items()
        } if config else {},
    })
    return 0


def _dispatch(runtime: Quasar, args: argparse.Namespace) -> int:
    if args.command == "background":
        from cassini.background_cli import command
        return command(runtime.operations, args)
    if args.command == "mission":
        from cassini.mission_cli import command
        return command(runtime.operations, args)
    if args.command == "ops":
        from cassini.op_cli import command
        return command(runtime.operations, args)
    if args.command == "knowledge":
        from cassini.knowledge_cli import knowledge_command
        return knowledge_command(runtime, args)
    if args.command == "ask":
        result = runtime.submit(_interaction(args, args.text))
        print(f"Conversation: {result.conversation_id}", file=sys.stderr)
        return _emit(result)
    if args.command == "chat" or getattr(args, "action", None) == "resume":
        return _chat(runtime, args)
    if args.command == "memory":
        return _memory(runtime, args)
    if args.command == "conversations":
        records = (runtime.conversations() if args.action == "list"
                   else runtime.history(args.conversation))
        _json([asdict(item) for item in records])
        return 0
    status = runtime.status()
    if args.command == "diagnostics":
        status.update(python=sys.version.split()[0], sqlite=sqlite3.sqlite_version)
    _json(status)
    return 0


def _arguments(argv):
    parser = _parser()
    args, extra = parser.parse_known_args(argv)
    if args.command in ("ops", "mission", "background"):
        if args.command == "mission":
            from cassini.mission_cli import parse
        elif args.command == "background":
            from cassini.background_cli import parse
        else:
            from cassini.op_cli import parse
        args = parse(extra, args)
    elif args.command == "models":
        from cassini.model_cli import arguments as model_arguments

        models = argparse.ArgumentParser(prog="quasar models")
        model_arguments(models)
        args = models.parse_args(extra, namespace=args)
    elif args.command == "knowledge":
        from cassini.knowledge_cli import parse_knowledge
        args = parse_knowledge(extra, args)
    elif extra:
        parser.error("unexpected command arguments")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    if args.command == "version":
        print(f"Quasar {__version__}")
        return 0
    try:
        return _run(args)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
    except (KnowledgeError, ModelError) as exc:
        print(str(exc), file=sys.stderr)
    except ConfigError:
        print("Could not load the model configuration.", file=sys.stderr)
    except BrainError:
        print("Memory operation rejected. Check the memory input and database.", file=sys.stderr)
    except (OSError, sqlite3.Error, ValueError):
        print("Could not complete the local operation. Check the input and data directory.", file=sys.stderr)
    return 1


def _run(args: argparse.Namespace) -> int:
    needs_config = args.command in {"ask", "chat", "models", "status", "diagnostics", "knowledge", "ops", "mission", "background"} or (
        getattr(args, "action", None) == "resume"
    )
    config_error = False
    try:
        config = load_config(args.config) if needs_config and args.config.exists() else None
    except ConfigError:
        if args.command != "models" or args.action != "status":
            raise
        config, config_error = None, True
    if args.command == "models" and args.action != "list":
        from cassini.model_cli import command

        result = command(args, args.data_dir, config)
        if config_error:
            result["legacy_configuration_error"] = "Could not load the provider configuration."
        _json(result)
        return int(result.get("state") in ("failed", "configuration_error") or bool(result.get("ledger_errors")))
    if needs_config:
        config = _managed_config(args, config)
    if args.command == "models":
        return _models(config)
    from cassini.runtime import Quasar

    with Quasar(args.data_dir, config) as runtime:
        return _dispatch(runtime, args)


def _managed_config(args, config):
    from cassini.model_settings import active, effective_config, profile_settings, state

    selected = active(state(args.data_dir))
    if hasattr(args, "max_tokens"):
        _, tokens, args.temperature = profile_settings(selected) if selected and args.role == "chat" else (0, 256, None)
        if args.max_tokens is None:
            args.max_tokens = tokens
    return effective_config(config, selected)
