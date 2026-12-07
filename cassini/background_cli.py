"""Local CLI controls for authorized background work."""
import argparse
import json

from cassini.background import Background
from cassini import background_research
from cassini.background_maintenance import configure as maintenance_control
from cassini.background_maintenance import findings, scan
from cassini.experiment import cancel, evaluate, inspect, register
from cassini.knowledge_cli import _stdin
from cassini.knowledge_types import read_json
from cassini.native_startup import native
from cassini.op_contracts import OperationError


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid background arguments. Use --help for usage.\n")


def parse(argv, namespace):
    parser = Parser(prog="quasar background")
    sub = parser.add_subparsers(dest="action",required=True)
    for name in ("enable","disable","pause","resume","stop","status"):
        sub.add_parser(name)
    profile = sub.add_parser("profile")
    profile.add_argument("mode",choices=("idle","balanced","performance"))
    worker = sub.add_parser("start")
    worker.add_argument("--automatic",action="store_true")
    worker.add_argument("--once",action="store_true")
    for name in ("enqueue","inspect","cancel","retry","experiment","evaluate","experiment-status","cancel-experiment","scan","findings"):
        p = sub.add_parser(name)
        p.add_argument("project")
        p.add_argument("key")
        if name in ("enqueue","experiment"):
            p.add_argument("grant")
            p.add_argument("objective")
        if name == "scan":
            p.add_argument("grant")
        if name == "enqueue":
            p.add_argument("--duration",type=int,default=300)
        if name in ("evaluate","experiment-status","cancel-experiment"):
            p.add_argument("experiment")
    for name in ("startup-status","install-startup","remove-startup"):
        sub.add_parser(name)
    for name in ("maintenance-enable","maintenance-cancel"):
        p = sub.add_parser(name)
        for field in ("project","key","grant"):
            p.add_argument(field)
    _research_parsers(sub)
    return parser.parse_args(argv,namespace=namespace)


def _research_parsers(sub):
    action = sub.add_parser("research")
    for name in ("project","mission","grant","objective"):
        action.add_argument(name)
    action.add_argument("--duration",type=int,default=300)
    discovery = sub.add_parser("research-discover")
    for name in ("project", "mission", "grant", "request"):
        discovery.add_argument(name)
    discovery.add_argument("--duration", type=int, default=300)
    for name in ("research-status","research-cancel"):
        status = sub.add_parser(name)
        status.add_argument("project")
        status.add_argument("key")


def command(ops, args) -> int:
    service = Background(ops)
    action = args.action
    if action in ("enable","disable","pause","resume","stop","profile"):
        service.configure(action,getattr(args,"mode",None))
        result = service.status()
    elif action == "status":
        result = service.status()
    elif action == "start":
        service.serve(automatic=args.automatic,once=args.once)
        result = service.status()
    elif action == "enqueue":
        result = service.enqueue(args.project,args.key,args.grant,args.objective,args.duration)
    elif action == "inspect":
        result = service.inspect(args.project,args.key)
    elif action == "cancel":
        result = service.cancel(args.project,args.key)
    elif action == "retry":
        result = service.retry(args.project,args.key)
    elif action == "scan":
        result = scan(service,args.project,args.key,args.grant)
    elif action == "findings":
        result = findings(service,args.project,args.key)
    elif action == "experiment":
        result = register(service,args.project,args.key,args.grant,args.objective,read_json(_stdin(4096)))
    elif action in ("evaluate","experiment-status","cancel-experiment"):
        fn = {"evaluate":evaluate,"experiment-status":inspect,"cancel-experiment":cancel}[action]
        result = fn(service,args.project,args.key,args.experiment)
    else:
        result = _extension(service,args)
    print(json.dumps(result,ensure_ascii=True))
    return 0



def _extension(service,args):
    if args.action in ("startup-status","install-startup","remove-startup"):
        return native(service,args.config,args.action)
    if args.action in ("maintenance-enable","maintenance-cancel"):
        return maintenance_control(service,args.project,args.key,args.grant,enabled=args.action=="maintenance-enable")
    if args.action == "research":
        return background_research.start(service,args.project,args.mission,args.grant,args.objective,args.duration)
    if args.action == "research-discover":
        return background_research.discover(service,args.project,args.mission,args.grant,args.request,args.duration)
    if args.action == "research-status":
        return background_research.inspect(service,args.project,args.key)
    if args.action == "research-cancel":
        return background_research.cancel(service,args.project,args.key)
    raise OperationError("Unknown background command.")
