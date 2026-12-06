"""CLI syntax and dispatch for scoped Knowledge Web operations."""
import argparse
import json
import sys
from dataclasses import asdict, is_dataclass

from cassini.acquisition import consolidate, process, record_outcome
from cassini.knowledge_context import references
from cassini.knowledge_exchange import MAX_BYTES, export, validate_exchange
from cassini.knowledge_query import KnowledgeQuery
from cassini.knowledge_types import KnowledgeError, integer, read_json


def _stdin(limit: int) -> str:
    stream = getattr(sys.stdin, "buffer", sys.stdin)
    raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise KnowledgeError("Input exceeds the command size limit.")
    try:
        return raw.decode("utf-8") if isinstance(raw, bytes) else raw
    except UnicodeError:
        raise KnowledgeError("Input must be UTF-8.") from None


def _data(arg: str | None) -> dict | None:
    if arg is None:
        return None
    value = read_json(_stdin(16384) if arg == "-" else arg, 16384)
    if not isinstance(value, dict):
        raise KnowledgeError("Expected a structured object.")
    return value


def _record_options(sub) -> None:
    make = sub.add_parser("create", help="Save an operator-authored structured record")
    make.add_argument("kind")
    make.add_argument("text")
    make.add_argument("--visibility", default="private")
    edit = sub.add_parser("revise", help="Append a correction or retire a record")
    edit.add_argument("id")
    edit.add_argument("text")
    edit.add_argument("--rev", required=True, type=int)
    edit.add_argument("--reason", required=True)
    edit.add_argument("--lifecycle", default="current")
    for parser in (make, edit):
        parser.add_argument("--data", help="Structured JSON fields, or - for stdin")
        parser.add_argument("--source")
    for name in ("get", "provenance", "history", "validations", "edge-history", "proposal", "similar", "job"):
        action = sub.add_parser(name)
        action.add_argument("id")
        if name == "history":
            action.add_argument("--before", type=int)
        if name == "edge-history":
            action.add_argument("--rev", type=int, required=True)
        if name in ("history", "validations", "edge-history", "similar"):
            action.add_argument("--limit", type=int, default=20)
    search = sub.add_parser("search")
    search.add_argument("text", nargs="?", default="")
    search.add_argument("--kind")
    search.add_argument("--status")
    search.add_argument("--lifecycle", default="current")
    search.add_argument("--limit", type=int, default=10)


def _graph_options(sub) -> None:
    link = sub.add_parser("link")
    for name in ("source", "relation", "target"):
        link.add_argument(name)
    link.add_argument("--candidate", action="store_true")
    link.add_argument("--reason", default="operator declaration")
    walk = sub.add_parser("walk")
    walk.add_argument("id")
    walk.add_argument("--direction", default="both")
    walk.add_argument("--relation")
    walk.add_argument("--depth", type=int, default=1)
    walk.add_argument("--limit", type=int, default=20)
    reason = sub.add_parser("reason", help="Inspect current state, evidence, conflicts, dependencies or gaps")
    reason.add_argument("operation")
    reason.add_argument("id")
    reason.add_argument("--limit", type=int, default=20)
    for name in ("resolve", "validate"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--reason", required=True)
        if name == "validate":
            p.add_argument("--status", required=True)
            p.add_argument("--evidence", required=True)
            p.add_argument("--rev", type=int, required=True)
    preview = sub.add_parser("context", help="Explain reference selection within a character budget")
    preview.add_argument("text")
    preview.add_argument("--budget", type=int, default=1000)


def _learning_options(sub) -> None:
    a = sub.add_parser("acquire")
    a.add_argument("category")
    a.add_argument("text")
    a.add_argument("--mode", default="explicit", choices=("explicit", "automatic"))
    a.add_argument("--source")
    a.add_argument("--visibility", default="private")
    a.add_argument("--data", help="Structured JSON fields, or - for stdin")
    a.add_argument("--outcome")
    a.add_argument("--target")
    a.add_argument("--rev", type=int)
    sub.add_parser("pending").add_argument("--limit", type=int, default=20)
    review = sub.add_parser("review")
    review.add_argument("id")
    review.add_argument("decision", choices=("approve", "reject"))
    review.add_argument("--reason", required=True)
    sub.add_parser("auto").add_argument("setting", choices=("on", "off"))
    for name in ("process", "extract"):
        p = sub.add_parser(name, help="Read authorized source material from stdin")
        p.add_argument("--reference", default="operator-selected document")
        if name == "extract":
            p.add_argument("--request-id", required=True, help="Unique 32-character hex job ID")
    turn = sub.add_parser("learn-turn")
    turn.add_argument("conversation")
    turn.add_argument("turn", type=int)
    outcome = sub.add_parser("outcome")
    outcome.add_argument("text")
    outcome.add_argument("result", choices=("success", "failure"))
    for field in ("conditions", "lesson", "source"):
        outcome.add_argument("--" + field, required=True)
    outcome.add_argument("--cause", default="")
    merge = sub.add_parser("consolidate", help="Preview retention of a canonical record")
    merge.add_argument("keep")
    merge.add_argument("retire")
    merge.add_argument("--keep-revision", required=True, type=int)
    merge.add_argument("--retire-revision", required=True, type=int)
    merge.add_argument("--apply", action="store_true")
    merge.add_argument("--reason", default="")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.exit(2, "Invalid knowledge command arguments. Use --help for usage.\n")


def parse_knowledge(argv: list[str], namespace: argparse.Namespace) -> argparse.Namespace:
    parser = _Parser(prog="quasar knowledge", description="Manage structured local knowledge")
    parser.add_argument("--project", help="Exact project scope (omit for the global namespace)")
    sub = parser.add_subparsers(dest="action", required=True)
    _record_options(sub)
    _graph_options(sub)
    _learning_options(sub)
    sub.add_parser("diagnostics")
    sub.add_parser("export").add_argument("ids", nargs="+")
    sub.add_parser("check-exchange", help="Validate exchange JSON from stdin")
    return parser.parse_args(argv, namespace=namespace)


def _record_command(web, a, scope):
    match a.action:
        case "create":
            return web.store.create(a.kind, a.text, **scope, visibility=a.visibility,
                                    source_id=a.source, data=_data(a.data))
        case "revise":
            return web.store.revise(a.id, a.text, **scope, expected_revision=a.rev, reason=a.reason,
                                    source_id=a.source, lifecycle=a.lifecycle, data=_data(a.data))
        case "get":
            return web.store.get(a.id, **scope)
        case "similar":
            return web.similar(a.id, **scope, limit=a.limit)
        case "search":
            return web.search(KnowledgeQuery(a.text, a.project, a.kind, a.status, a.lifecycle, a.limit))


def _graph_command(web, a, scope):
    match a.action:
        case "link":
            return web.link(a.source, a.relation, a.target, **scope, reason=a.reason, candidate=a.candidate)
        case "walk":
            return web.walk(a.id, **scope, relation=a.relation, direction=a.direction, depth=a.depth, limit=a.limit)
        case "reason":
            return web.reason(a.id, a.operation, **scope, limit=a.limit)
        case "history":
            return web.store.history(a.id, **scope, limit=a.limit, before=a.before)
        case "provenance":
            return web.provenance(a.id, **scope)
        case "validations":
            return web.validations(a.id, **scope, limit=a.limit)
        case "edge-history":
            return web.relationship_history(a.id, a.rev, **scope, limit=a.limit)
        case "validate":
            return web.validate(a.id, a.status, **scope, evidence_id=a.evidence,
                                expected_revision=a.rev, reason=a.reason)
        case "resolve":
            return web.resolve(a.id, a.reason, **scope)
        case "context":
            result = references(web, a.text, a.project, integer(a.budget, 4096))
            return dict(matched=result.matched, included=result.included, omitted_for_budget=result.omitted_for_budget)
        case "diagnostics":
            return web.diagnostics(**scope)
        case "export":
            return export(web, a.ids, **scope)
        case "check-exchange":
            doc = validate_exchange(web, _stdin(MAX_BYTES))
            return dict(valid=True, items=len(doc["items"]), relationships=len(doc["edges"]))


def _learning_command(runtime, a, scope):
    match a.action:
        case "job":
            return runtime.extraction_status(a.id, **scope)
        case "extract":
            return runtime.extract(_stdin(4096), **scope, request_id=a.request_id, reference=a.reference)
        case "learn-turn":
            return runtime.learn_turn(a.conversation, a.turn, **scope)
        case "process":
            return process(runtime.learning, _stdin(32768), **scope, reference=a.reference)
        case "auto":
            runtime.learning.configure_auto(a.setting == "on", **scope)
            return dict(automatic=a.setting == "on")
        case "acquire":
            return runtime.learning.acquire(a.category, a.text, **scope, source_id=a.source, mode=a.mode,
                                            data=_data(a.data), outcome_id=a.outcome, target_id=a.target,
                                            expected_revision=a.rev, visibility=a.visibility)
        case "proposal":
            return runtime.learning.inspect(a.id, **scope)
        case "pending":
            return runtime.learning.pending(**scope, limit=a.limit)
        case "review":
            return runtime.learning.review(a.id, **scope, approve=a.decision == "approve", reason=a.reason)
        case "outcome":
            return record_outcome(runtime.learning, a.text, **scope, success=a.result == "success",
                                  conditions=a.conditions, lesson=a.lesson, cause=a.cause, source_id=a.source)
        case "consolidate":
            return consolidate(runtime.learning, a.keep, a.retire, **scope, expected_keep=a.keep_revision,
                               expected_retire=a.retire_revision, apply=a.apply, reason=a.reason)
        case _:
            raise KnowledgeError("Unknown knowledge operation.")


def knowledge_command(runtime, args: argparse.Namespace) -> int:
    scope = {"project": args.project}
    result = _record_command(runtime.knowledge, args, scope)
    if result is None:
        result = _graph_command(runtime.knowledge, args, scope)
    if result is None:
        result = _learning_command(runtime, args, scope)
    print(json.dumps(result, default=asdict, ensure_ascii=True))
    return int(is_dataclass(result) and bool(getattr(result, "ledger_errors", 0)))
