"""Typed, in-process desktop calls to the authoritative Quasar services."""
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from cassini import __version__
from cassini.background import Background
from cassini.background_resources import sample_telemetry
from cassini.background_research import inspect as research_status
from cassini.config import ConfigError, load_config
from cassini.inference_diagnostics import capture, outcome_details
from cassini.knowledge_query import KnowledgeQuery
from cassini.knowledge_types import screened
from cassini.mission_records import inspect as mission_records
from cassini.model_cli import command as models
from cassini.model_settings import active, effective_config, profile_settings, state
from cassini.project_decisions import history as decision_history
from cassini.runtime import Quasar
from cassini.runtime_contracts import Interaction
from skevro.stream import delivery

MODEL_ACTIONS = {
    "discover": {"runtime", "url"},
    "connect": {"runtime", "url", "model", "gguf"},
    "status": set(),
    "test": {"prompt"},
    "disconnect": set(),
    "register": {"file", "checksum"},
    "remove": {"id"},
}


class DesktopCore:
    def __init__(self, data: Path, config: Path) -> None:
        self.data = data
        self.config = config

    def legacy(self):
        return load_config(self.config) if self.config.exists() else None

    def model(self, action: str, **values) -> dict:
        if action not in MODEL_ACTIONS or values.keys() != MODEL_ACTIONS[action]:
            raise ValueError("Unsupported desktop model operation.")
        if action == "status":
            try:
                legacy = self.legacy()
            except ConfigError:
                result = models(SimpleNamespace(action=action), self.data, None)
                return dict(result, legacy_configuration_error="Check the legacy provider configuration.")
            return models(SimpleNamespace(action=action), self.data, legacy)
        legacy = self.legacy() if action == "test" else None
        return models(SimpleNamespace(action=action, **values), self.data, legacy)

    def diagnostics(self) -> dict:
        with Quasar(self.data) as runtime:
            return dict(runtime.status(), version=__version__, core="ready",
                        database="SQLite", desktop_transport="in-process")

    def resources(self) -> dict:
        snapshot = sample_telemetry(self.data / "conversations.db")
        measured = {key: value for key, value in asdict(snapshot).items() if key != "started_at"}
        return dict(measured, sampled_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    logical_processors=os.cpu_count())

    def conversations(self) -> list:
        with Quasar(self.data) as runtime:
            return [asdict(item) for item in runtime.conversations()[-100:]]

    def turns(self, conversation: str, *, limit: int = 40) -> list:
        with Quasar(self.data) as runtime:
            turns = [asdict(turn) for turn in runtime.history(conversation, limit=limit)]
        if turns:
            timestamps(self.data / "conversations.db", conversation, turns)
        return turns

    def chat_model(self) -> dict:
        selected = active(state(self.data))
        if selected:
            _, limit, _ = profile_settings(selected)
            return dict(model=selected["model"], runtime=selected["runtime"],
                        profile=selected["profile"], output_tokens=limit)
        config = self.legacy()
        return dict(runtime="Configured providers" if config and config.roles.get("chat") else "No model selected")

    def send(self, text: str, conversation: str | None) -> dict:
        if len(text) > 8192:
            raise ValueError("Messages are limited to 8192 characters.")
        selected = active(state(self.data))
        _, tokens, temperature = profile_settings(selected) if selected else (4096, 256, None)
        legacy, stream = self.legacy(), delivery.get()
        options = ({"provider_factory": stream.provider}
                   if stream and selected and selected["runtime"] == "ollama" and legacy is None else {})
        with Quasar(self.data, effective_config(legacy, selected), **options) as runtime, capture() as attempts:
            result = runtime.submit(Interaction(text, "chat", conversation, max_tokens=tokens, temperature=temperature))
        reply = dict(asdict(result), inference_diagnostics=outcome_details(result, attempts))
        if attempts and attempts[-1]["code"] == "cancelled":
            reply["error"] = "cancelled"
        return reply

    def knowledge(self, query: str, project: str, *, kind: str | None = None) -> list:
        with Quasar(self.data, self.legacy()) as runtime:
            web = runtime.knowledge
            return [asdict(item) for item in web.search(KnowledgeQuery(query, project or None, kind=kind, limit=30))]

    def inspect_knowledge(self, key: str, project: str) -> dict:
        with Quasar(self.data, self.legacy()) as runtime:
            web = runtime.knowledge
            scope = project or None
            return dict(record=asdict(web.store.get(key, project=scope)),
                        provenance=web.provenance(key, project=scope),
                        edges=[asdict(edge) for edge in web.walk(key, project=scope, limit=16)])

    def operations(self, project: str) -> dict:
        with Quasar(self.data, self.legacy()) as runtime:
            ops = runtime.operations
            bg = Background(ops)
            scheduler = bg.status()
            scope = ops.scope(project or None)
            events = _audit(ops.store.path, ops.owner, scope, None)
            screened(events, runtime._contains_key)
            return dict(scheduler={key: scheduler[key] for key in ("live", "paused", "automatic", "profile")},
                        jobs=ops.records(project=scope or None), events=events, owner=ops.owner, scope=scope)

    def events(self, project: str, *, owner: str, after: int) -> list:
        return _audit(self.data / "conversations.db", owner, project, after)

    def inspect_job(self, project: str, job: str) -> dict:
        with Quasar(self.data, self.legacy()) as runtime:
            ops = runtime.operations
            scope = project or None
            receipt = ops.inspect(job, project=scope)
            return dict(job=receipt, authorization=ops.authorization(job, project=scope),
                        attempts=ops.records(project=scope, job=job, view="attempts"),
                        audit=ops.records(project=scope, job=job, view="audit"))

    def job_control(self, project: str, job: str, action: str) -> dict:
        if action not in ("queue", "cancel"):
            raise ValueError("Unsupported desktop job action.")
        with Quasar(self.data, self.legacy()) as runtime:
            ops = runtime.operations
            operation = ops.submit if action == "queue" else ops.stop
            return operation(job, project=project or None)

    def projects(self, project: str, *, related: bool = False) -> dict:
        with Quasar(self.data, self.legacy()) as runtime:
            bg = Background(runtime.operations)
            scope = bg.missions.scope(project)
            with bg.ops.store.transaction(False) as db:
                rows = db.execute("""SELECT id FROM m5_mission WHERE owner=? AND node=? AND project=?
                    ORDER BY created DESC,id LIMIT 30""", (bg.ops.owner, bg.ops.store.node, scope))
                keys = [row[0] for row in rows]
            result = dict(missions=[bg.missions.inspect(scope, key) for key in keys],
                          decisions=decision_history(bg.missions, scope))
            if related:
                result["jobs"] = bg.ops.records(project=scope, limit=15)
                result["knowledge"] = [asdict(item) for item in runtime.knowledge.search(
                    KnowledgeQuery("", scope, limit=15))]
            return result

    def inspect_mission(self, project: str, key: str) -> dict:
        with Quasar(self.data, self.legacy()) as runtime:
            bg = Background(runtime.operations)
            service = bg.missions
            return {view: mission_records(service, project, key, view)
                    for view in ("progress", "checkpoints", "grants", "audit")}

    def research(self, project: str, key: str) -> dict:
        with Quasar(self.data, self.legacy()) as runtime:
            return research_status(Background(runtime.operations), project, key)


def _audit(path: Path, owner: str, project: str, after: int | None) -> list:
    # An initial snapshot shows recent history. Polls drain forward from the last seen row.
    direction = "DESC" if after is None else "ASC"
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
        db.row_factory = sqlite3.Row
        records = db.execute(f"""SELECT a.seq,a.kind,a.at,a.job FROM op_audit a
            JOIN op_job j ON j.id=a.job WHERE j.owner=? AND j.project=? AND a.seq>?
            ORDER BY a.seq {direction} LIMIT 25""", (owner, project, after or 0))
        return [dict(row) for row in records]


def timestamps(path: Path, conversation: str, turns: list) -> None:
    by_id = {turn["id"]: turn for turn in turns}
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro", uri=True, timeout=.2)) as db:
        records = db.execute("""SELECT seq,kind,ts,CASE WHEN kind IN ('completed','failed')
             THEN json_extract(data,'$.turn') END FROM events
             WHERE task_id=? AND seq>=? ORDER BY seq LIMIT ?""",
                             (conversation, min(by_id), 4*len(by_id)+1))
        for seq, kind, timestamp, target in records:
            turn = by_id.get(seq if kind == "request" else target)
            if turn is not None:
                turn["requested_at" if kind == "request" else "finished_at"] = timestamp
