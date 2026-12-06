"""Shared local operations service for the CLI and trusted in-process callers."""
import os
import sqlite3
import time
from dataclasses import asdict
from uuid import uuid4

from cassini.brain_rules import clean_project
from cassini.contracts import Decision, Mode
from cassini.knowledge_types import KnowledgeError, digest, encoded, identifier, read_json, screened
from cassini.op_contracts import CATALOG, Action, OperationError, arguments, capability, decision
from cassini.op_execution import (
    checked_grant, current_action, finish, owner_consent, reconcile, require_private,
)
from cassini.op_store import JobStore, audit, private_store, scoped, transient_contention, transition


class Operations:
    def __init__(self, runtime, path, mode: Mode = Mode.LIMITED):
        self.runtime = runtime
        self.store = JobStore(path)
        self.mode = Mode(mode)
        self.owner = f"uid-{os.geteuid()}" if os.name == "posix" else "local-profile"

    def scope(self, project) -> str:
        self.runtime._ensure_open()
        screened(project, self.runtime._contains_key)
        canonical = clean_project(project) or ""
        screened(canonical, self.runtime._contains_key)
        return canonical

    def row(self, db, job, project):
        return scoped(db, identifier(job), self.owner, self.scope(None if project == "" else project))

    def capabilities(self, *, project=None) -> list[dict]:
        self.scope(project)
        installed = self.runtime._knowledge.installed()
        available = {"compute": True, "read": installed, "create": private_store(self.store.path)}
        return [dict(**asdict(spec), available=available[spec.effect],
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
            return self._propose(db, request, cap, args, project, task_mode)

    def _propose(self, db, request, cap, args, project, task_mode):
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

    def authorization(self, job, *, project=None) -> dict:
        with self.store.transaction(False) as db:
            row = self.row(db, job, project)
            grant = db.execute("SELECT id,digest,issued,expires,used,revoked FROM op_grant WHERE job=?",
                               (job,)).fetchone()
            result = dict(job=job, owner=row["owner"], mode=row["mode"], task_mode=row["task_mode"],
                          requirement=decision(capability(row["cap"]), Mode(row["mode"]), Mode(row["task_mode"])).value,
                          grant=dict(grant) if grant else None)
            screened(result, self.runtime._contains_key)
            return result

    def approve(self, job: str, *, project=None) -> dict:
        with self.store.transaction(False) as db:
            row = self.row(db, job, project)
            if row["state"] != "awaiting_approval":
                raise OperationError("This job cannot receive approval.")
            action = current_action(self, row)
        prompted = time.monotonic()
        accepted = owner_consent(action)
        if time.monotonic() - prompted >= 300:
            raise OperationError("Approval preview expired. Review it again.")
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
            if row["state"] in ("running", "completed"):
                return self._receipt(row)
            if row["state"] not in ("proposed", "queued"):
                raise OperationError("Job cannot be submitted.")
            action = current_action(self, row)
            checked_grant(db, action, int(time.time()), row["request"])
            if row["state"] != "queued":
                transition(db, job, "queued")
            return self._receipt(self.row(db, job, project))

    def run(self, job, *, project=None, fence=None) -> dict:
        with self.store.transaction() as db:
            row = self.row(db, job, project)
            if row["state"] == "completed":
                return self._receipt(row)
            if row["state"] != "queued":
                raise OperationError("A queued authorized job is required.")
            action = current_action(self, row)
            now, attempt = int(time.time()), uuid4().hex
            grant = checked_grant(db, action, now, row["request"], fence)
            db.execute("INSERT INTO op_attempt VALUES(?,?,?,?,?,NULL,'started')",
                       (job, attempt, action.fingerprint, grant, now))
            transition(db, job, "running")
        try:
            options = {"fence": fence} if fence is not None else {}
            finish(self, job, project, attempt, **options)
        except (KnowledgeError, sqlite3.Error) as exc:
            with self.store.transaction() as db:
                row = self.row(db, job, project)
                if row["state"] == "running":
                    failure = "storage_failure" if isinstance(exc, sqlite3.Error) else "validation_failure"
                    if fence and transient_contention(exc):
                        failure = "storage_contention"
                    audit(db, job, failure)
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

    def propose_learning(self, job, *, project=None) -> dict:
        """Explicit private candidate about verified execution; omit all scratch contents."""
        receipt = self.inspect(job, project=project)
        if receipt["state"] != "completed":
            raise OperationError("Learning requires a verified completed job.")
        from cassini.acquisition import process
        result = receipt["result"]
        lesson = f"Operation {receipt['cap']} completed with verified disposition."
        if receipt["cap"] == "math.multiply":
            lesson += f" Product: {result['value']}."
        body = {"version": 1, "candidates": [{"category": "observation", "text": lesson}]}
        proposals = process(self.runtime.learning, encoded(body), project=project,
                            reference=f"Local job {job}, action {receipt['digest']}", origin="document")
        return dict(job=job, proposals=[p.id for p in proposals])

    def records(self, *, project=None, job=None, view="jobs", limit=20, before=2**63-1) -> list[dict]:
        scope = self.scope(project)
        if type(before) is not int or not 1 <= before < 2**63 or type(limit) is not int or not 1 <= limit <= 50:
            raise OperationError("Invalid page size.")
        with self.store.transaction(False) as db:
            if view in ("jobs", "recovery"):
                state = " AND state IN ('running','recovery_required','interrupted')" if view == "recovery" else ""
                rows = db.execute("SELECT rowid AS cursor,* FROM op_job WHERE owner=? AND project=? AND rowid<?" + state +
                                  " ORDER BY rowid DESC LIMIT ?", (self.owner, scope, before, limit))
                return [dict(self._receipt(row), cursor=row["cursor"]) for row in rows]
            self.row(db, job, project)
            query = {"audit": "SELECT * FROM op_audit WHERE job=? AND seq<? ORDER BY seq DESC LIMIT ?",
                     "attempts": "SELECT * FROM op_attempt WHERE job=? LIMIT ?"}
            if view not in query:
                raise OperationError("Invalid record view.")
            params = (job, before, limit) if view == "audit" else (job, limit)
            result = [dict(row) for row in db.execute(query[view], params)]
            screened(result, self.runtime._contains_key)
            return result

    def diagnostics(self, *, project=None) -> dict:
        scope = self.scope(project)
        with self.store.transaction(False) as db:
            states = dict(db.execute("SELECT state,count(*) FROM op_job WHERE owner=? AND project=? GROUP BY state",
                                     (self.owner, scope)))
            failed = db.execute("SELECT id FROM op_job WHERE owner=? AND project=? AND state='failed' "
                                "ORDER BY rowid DESC LIMIT 5", (self.owner, scope))
            catalog = self.capabilities(project=project)
            return dict(registered=len(catalog), available=sum(it["available"] for it in catalog), states=states,
                        pending=states.get("awaiting_approval", 0), recovery_required=states.get("recovery_required", 0),
                        recent_failures=[r[0] for r in failed])
