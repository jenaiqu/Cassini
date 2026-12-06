"""Permanent foreground client for the shared operational service."""
import argparse
import json

from cassini.knowledge_cli import _Parser, _stdin
from cassini.knowledge_types import read_json
from cassini.op_contracts import OperationError
from cassini.op_planning import describe, draft, stage


def parse(argv: list[str], namespace: argparse.Namespace) -> argparse.Namespace:
    parser = _Parser(prog="quasar ops", description="Inspect, propose and run local operations")
    parser.add_argument("--project")
    subs = parser.add_subparsers(dest="action", required=True)
    for name in ("capabilities", "diagnostics", "jobs", "recovery"):
        subs.add_parser(name)
    subs.add_parser("describe").add_argument("cap")
    for name in ("status", "preview", "approve", "reject", "submit", "run", "audit", "attempts",
                 "cancel", "reconcile", "show-plan"):
        subs.add_parser(name).add_argument("id")
    p = subs.add_parser("propose", help="Read capability arguments as JSON from stdin")
    p.add_argument("cap")
    p.add_argument("--request-id", required=True)
    for name in ("plan", "plan-model"):
        subs.add_parser(name, help="Read a JSON draft or a model planning objective from stdin").add_argument(
            "--request-id", required=True)
    p = subs.add_parser("stage", help="Resolve a draft step as an individual job")
    p.add_argument("id")
    p.add_argument("step")
    return parser.parse_args(argv, namespace=namespace)


def command(ops, a: argparse.Namespace) -> int:
    scope = dict(project=a.project)
    match a.action:
        case "capabilities":
            result = ops.capabilities()
        case "describe":
            result = next((c for c in ops.capabilities() if c["id"] == a.cap), None)
            if result is None:
                raise OperationError("Unknown capability.")
        case "diagnostics":
            result = ops.diagnostics(**scope)
        case "propose":
            result = ops.propose(a.request_id, a.cap, read_json(_stdin(16384), 16384), **scope)
        case "approve" | "run" | "submit":
            result = getattr(ops, a.action)(a.id, **scope)
        case "cancel" | "reject" | "reconcile":
            result = ops.stop(a.id, **scope, recovery=a.action == "reconcile")
        case "preview" | "status":
            result = ops.inspect(a.id, **scope, preview=a.action == "preview")
        case "audit" | "attempts" | "jobs" | "recovery":
            result = ops.records(view=a.action, job=getattr(a, "id", None), **scope)
        case "plan" | "plan-model":
            result = draft(ops, a.request_id, _stdin(16384), **scope, model=a.action == "plan-model")
        case "show-plan":
            result = describe(ops, a.id, **scope)
        case "stage":
            result = stage(ops, a.id, a.step, **scope)
        case _:
            raise OperationError("Unknown operation.")
    print(json.dumps(result, ensure_ascii=True))
    return int(isinstance(result, dict) and result.get("state") in ("failed", "recovery_required", "interrupted"))
