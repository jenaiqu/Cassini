"""Foreground client for persistent missions."""
import argparse
import json

from cassini.knowledge_cli import _stdin
from cassini.knowledge_types import read_json
from cassini.mission_followup import advance_adaptive, discover, repair
from cassini.mission_records import checkpoint, inspect, retain
from cassini.mission_work import add_dependency, advance, cancel, generate, revise
from cassini.missions import Missions
from cassini.op_contracts import OperationError
from cassini.project_decisions import confirm, history


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid mission arguments. Use --help for usage.\n")


def parse(argv: list[str], namespace: argparse.Namespace) -> argparse.Namespace:
    parser = Parser(prog="quasar mission")
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("create", help="Read purpose, criteria and operation scope as JSON from stdin")
    for name in ("discover", "repair"):
        action = sub.add_parser(name)
        action.add_argument("mission")
        action.add_argument("grant")
        action.add_argument("request" if name == "discover" else "objective")
    sub.add_parser("confirm-decision")
    sub.add_parser("decisions").add_argument("--before", type=int, default=2**63-1)
    _legacy_parsers(sub)
    return parser.parse_args(argv, namespace=namespace)


def _legacy_parsers(sub):
    for name in ("show","approve","renew","revoke","suspend","resume","retire","generate","advance",
                 "depend","revise","cancel","inspect","checkpoint","retain"):
        action = sub.add_parser(name)
        action.add_argument("mission")
        if name in ("approve","renew"):
            action.add_argument("--days", type=int, default=30)
        if name in ("renew","revoke","generate","advance"):
            action.add_argument("grant")
        if name == "generate":
            action.add_argument("request")
            action.add_argument("--plan")
        if name == "advance":
            action.add_argument("--adapt", action="store_true")
        if name in ("advance","depend","revise","cancel","retain"):
            action.add_argument("objective")
        if name == "depend":
            action.add_argument("prerequisite")
        if name == "revise":
            action.add_argument("expected", type=int)
        if name == "inspect":
            action.add_argument("view", choices=("progress","research","grants","audit","history","checkpoints","restore"))
            action.add_argument("subject", nargs="?")
            action.add_argument("--before", type=int, default=2**63-1)


def _payload(keys: set[str]) -> dict:
    obj = read_json(_stdin(16384), 16384)
    if not isinstance(obj, dict) or obj.keys() != keys:
        raise OperationError("Invalid mission payload fields.")
    return obj


def command(ops, args: argparse.Namespace) -> int:
    service = Missions(ops)
    result = _dispatch(service, args)
    print(json.dumps(result, ensure_ascii=True))
    return 0


def _dispatch(service, args):
    match args.action:
        case "discover":
            return discover(service, args.project, args.mission, args.grant, args.request)
        case "repair":
            return repair(service, args.project, args.mission, args.grant, args.objective)
        case "confirm-decision":
            return confirm(service, args.project, **_payload({"statement","rationale","refs","previous"}))
        case "decisions":
            return history(service, args.project, args.before)
        case _:
            return _mission_command(service, args)


def _mission_command(service, args):
    route = (args.project, getattr(args, "mission", None))
    context = (service, *route)
    match args.action:
        case "create":
            result = service.create(args.project, **_payload({"purpose","criteria","scope"}))
        case "show":
            result = service.inspect(*route)
        case "approve" | "renew":
            result = service.authorize(*route, days=args.days, renew=getattr(args, "grant", None))
        case "revoke":
            result = service.revoke(*route, args.grant)
        case "suspend" | "resume" | "retire":
            result = service.set_state(*route, {"suspend":"suspended","resume":"active","retire":"revoked"}[args.action])
        case "generate":
            result = generate(*context, args.grant, args.request, args.plan)
        case "advance":
            runner = advance_adaptive if args.adapt else advance
            result = runner(*context, args.grant, args.objective)
        case "depend":
            result = add_dependency(*context, args.objective, args.prerequisite)
        case "revise":
            result = revise(*context, args.objective, args.expected, **_payload({"entry","reason"}))
        case "cancel":
            result = cancel(*context, args.objective)
        case "inspect":
            result = inspect(*context, args.view, args.subject, args.before)
        case "checkpoint":
            result = checkpoint(*context)
        case "retain":
            result = retain(*context, args.objective, **_payload({"kind","body","refs"}))
        case _:
            raise OperationError("Unsupported mission command.")
    return result
