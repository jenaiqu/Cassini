"""Shared local operations service for the CLI and trusted in-process callers."""
import os
import sqlite3
import time
from dataclasses import asdict
from uuid import uuid4

from cassini.brain_rules import clean_project
from cassini.contracts import Decision, Mode
from cassini.knowledge_types import KnowledgeError, digest, identifier, read_json, screened
from cassini.op_contracts import CATALOG, Action, OperationError, arguments, capability, decision
from cassini.op_execution import (
    checked_grant, current_action, finish, owner_consent, reconcile, require_private,
)
from cassini.op_store import JobStore, audit, private_store, scoped, transition


class Operations:
    def __init__(self, runtime, path, mode: Mode = Mode.LIMITED):
        self.runtime = runtime
        self.store = JobStore(path)
        self.mode = Mode(mode)
        self.owner = f"uid-{os.geteuid()}" if os.name == "posix" else "local-profile"

    def scope(self, project) -> str:
        screened(project, self.runtime._contains_key)
        return clean_project(project) or ""

    def row(self, db, job, project):
        return scoped(db, identifier(job), self.owner, self.scope(project or None))

    def capabilities(self) -> list[dict]:
        return [dict(**asdict(spec), available=spec.effect != "create" or private_store(self.store.path),
                     approval=decision(spec, self.mode, self.mode).value, result_bytes=16384,
                     cancellation="before commit", idempotency="per request ID", audit="mandatory")
                for spec in CATALOG]

    def evidence(self, entity: str, project: str) -> dict:
        if not self.runtime._knowledge.installed():
            raise OperationError("Knowledge Web unavailable.")
        result = self.runtime.knowledge.reason(entity, "evidence", project=project or None, limit=20)
        if result["entity"] != entity or any(ref["target"] != entity for ref in result["references"]):
            raise OperationError("Evidence verification failed.")
        return result

    def resolve(self, job, cap, args, project, task_mode) -> Action:
        spec = capability(cap)
        if decision(spec, self.mode, task_mode) == Decision.DENY:
            raise OperationError("Denied by operational policy.")
        canonical = arguments(spec, args, self.runtime._contains_key)
        binding = ""
        if spec.effect == "create":
            require_private(self.store)
            identity = self.store.path.stat()
            binding = f"{identity.st_dev}/{identity.st_ino}"
        if spec.effect == "read":
            proof = self.evidence(args["entity"], project)
            binding = digest(proof)
        return Action(self.store.node, self.owner, project, job, spec.id, canonical, self.mode, task_mode, binding)

    def propose(self, request: str, cap: str, args: dict, *, project=None, task_mode=Mode.LIMITED) -> dict:
        identifier(request)
        screened(request, self.runtime._contains_key)
        project = self.scope(project)
        task_mode = Mode(task_mode)
        with self.store.transaction() as db:
            old = db.execute("SELECT * FROM op_job WHERE owner=? AND project=? AND request=?",
                             (self.owner, project, request)).fetchone()
            if old:
                canonical = arguments(capability(cap), args, self.runtime._contains_key)
                if (old["cap"], old["args"], old["task_mode"]) != (cap, canonical, task_mode):
                    raise OperationError("Conflicting request identity.")
                return self._receipt(old)
            if db.execute("SELECT count(*) FROM (SELECT 1 FROM op_job WHERE owner=? AND project=? AND "
                          "state IN ('proposed','awaiting_approval','queued','running') LIMIT 2048)",
                          (self.owner, project)).fetchone()[0] >= 2048:
                raise OperationError("Operation queue is full.")
            job = uuid4().hex
            action = self.resolve(job, cap, args, project, task_mode)
            ask = decision(capability(cap), self.mode, task_mode) == Decision.ASK
            state = "awaiting_approval" if ask else "proposed"
            db.execute("INSERT INTO op_job VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL,?)",
                       (job, self.owner, project, request, cap, action.arguments, action.binding,
                        self.mode, task_mode, action.fingerprint, state, int(time.time())))
            audit(db, job, state)
            return self._receipt(self.row(db, job, project))

    def _receipt(self, row) -> dict:
        result = {k: row[k] for k in ("id", "project", "cap", "digest", "state", "created")}
        result["result"] = read_json(row["result"]) if row["result"] else None
        screened(result, self.runtime._contains_key)
        return result

    def inspect(self, job, *, project=None, preview=False) -> dict:
        with self.store.transaction(False) as db:
            row = self.row(db, job, project)
            receipt = self._receipt(row)
            if preview:
                receipt["action"] = current_action(self, row).envelope()
            return receipt

    def approve(self, job: str, *, project=None) -> dict:
        with self.store.transaction(False) as db:
            row = self.row(db, job, project)
            if row["state"] != "awaiting_approval":
                raise OperationError("This job cannot receive approval.")
            action = current_action(self, row)
        accepted = owner_consent(action)
        with self.store.transaction() as db:
            row = self.row(db, job, project)
            if row["state"] != "awaiting_approval" or current_action(self, row) != action:
                raise OperationError("Preview is stale.")
            if accepted:
                now = int(time.time())
                db.execute("INSERT INTO op_grant VALUES(?,?,?,?,?,NULL,NULL)",
                           (job, uuid4().hex, action.fingerprint, now, now + 300))
                audit(db, job, "owner_approved")
                transition(db, job, "queued")
            else:
                audit(db, job, "owner_rejected")
                transition(db, job, "cancelled")
            return self._receipt(self.row(db, job, project))

    def submit(self, job, *, project=None) -> dict:
        with self.store.transaction() as db:
            row = self.row(db, job, project)
            if row["state"] not in ("proposed", "queued"):
                raise OperationError("Job cannot be submitted.")
            action = current_action(self, row)
            checked_grant(db, action, int(time.time()))
            if row["state"] != "queued":
                transition(db, job, "queued")
            return self._receipt(self.row(db, job, project))

    def run(self, job, *, project=None) -> dict:
        with self.store.transaction() as db:
            row = self.row(db, job, project)
            if row["state"] == "completed":
                return self._receipt(row)
            if row["state"] != "queued":
                raise OperationError("A queued authorized job is required.")
            action = current_action(self, row)
            now, attempt = int(time.time()), uuid4().hex
            grant = checked_grant(db, action, now)
            db.execute("INSERT INTO op_attempt VALUES(?,?,?,?,?,NULL,'started')",
                       (job, attempt, action.fingerprint, grant, now))
            transition(db, job, "running")
        try:
            finish(self, job, project, attempt)
        except (KnowledgeError, sqlite3.Error):
            with self.store.transaction() as db:
                row = self.row(db, job, project)
                if row["state"] == "running":
                    reconcile(db, row, "failed")
            raise OperationError("Attempt failed. Inspect its durable receipt.") from None
        return self.inspect(job, project=project)

    def stop(self, job, *, project=None, recovery=False) -> dict:
        with self.store.transaction() as db:
            row = self.row(db, job, project)
            if row["state"] == "running":
                reconcile(db, row, "interrupted" if recovery else "cancelled")
            elif not recovery and row["state"] in ("queued", "awaiting_approval", "proposed"):
                db.execute("UPDATE op_grant SET revoked=? WHERE job=?", (int(time.time()), job))
                transition(db, job, "cancelled")
            return self._receipt(self.row(db, job, project))

    def records(self, *, project=None, job=None, view="jobs", limit=20) -> list[dict]:
        scope = self.scope(project)
        if type(limit) is not int or not 1 <= limit <= 50:
            raise OperationError("Invalid page size.")
        with self.store.transaction(False) as db:
            if view in ("jobs", "recovery"):
                state = " AND state IN ('running','recovery_required','interrupted')" if view == "recovery" else ""
                rows = db.execute("SELECT * FROM op_job WHERE owner=? AND project=?" + state +
                                  " ORDER BY rowid DESC LIMIT ?", (self.owner, scope, limit))
                return [self._receipt(row) for row in rows]
            self.row(db, job, project)
            query = {"audit": "SELECT * FROM op_audit WHERE job=? ORDER BY seq DESC LIMIT ?",
                     "attempts": "SELECT * FROM op_attempt WHERE job=? LIMIT ?"}
            if view not in query:
                raise OperationError("Invalid record view.")
            result = [dict(row) for row in db.execute(query[view], (job, limit))]
            screened(result, self.runtime._contains_key)
            return result

    def diagnostics(self, *, project=None) -> dict:
        scope = self.scope(project)
        with self.store.transaction(False) as db:
            states = dict(db.execute("SELECT state,count(*) FROM op_job WHERE owner=? AND project=? GROUP BY state",
                                     (self.owner, scope)))
            failed = db.execute("SELECT id FROM op_job WHERE owner=? AND project=? AND state='failed' "
                                "ORDER BY rowid DESC LIMIT 5", (self.owner, scope))
            catalog = self.capabilities()
            return dict(registered=len(catalog), available=sum(it["available"] for it in catalog), states=states,
                        pending=states.get("awaiting_approval", 0), recovery_required=states.get("recovery_required", 0),
                        recent_failures=[r[0] for r in failed])
