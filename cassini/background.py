"""Owner-invoked scheduler for existing deterministic mission capabilities."""
import sqlite3
import time
from threading import Event
from uuid import uuid4

from cassini.background_maintenance import maintain
from cassini.background_research import progress
from cassini.background_resources import MAX_TELEMETRY_AGE, reserve, resource_ready
from cassini.background_store import (
    MAX_RECOVERY_RETRIES, audit, cancel_unstarted, control, failed_without_effect, install, retire_if_authority_ended,
    retry_after_contention, schedule,
)
from cassini.knowledge_types import KnowledgeError, screened
from cassini.mission_followup import repair_in_transaction
from cassini.mission_store import mission, store_identity, valid_grant
from cassini.mission_work import _job, _next_job, _objective, _version
from cassini.missions import Missions
from cassini.op_contracts import OperationError
from cassini.op_execution import confirm_terminal
from cassini.op_store import transient_contention

# Each profile still admits only one local operation per scheduler slice.
POLL_SECONDS = {"idle": 30, "balanced": 10, "performance": 3}
LEASE_SECONDS = 90


class Background:
    def __init__(self, ops):
        self.missions = Missions(ops)
        self.ops = ops
        install(ops.store, ops.owner)

    def configure(self, action: str, profile: str | None = None) -> None:
        binding = None
        if action == "enable":
            with self.ops.store.transaction(False) as db:
                binding = store_identity(db)
            if not confirm_terminal({"owner":self.ops.owner,"storage":binding,"automatic":True},
                                    "Opt in to background launching"):
                raise OperationError("Owner declined automatic startup.")
        with self.ops.store.transaction() as db:
            current = store_identity(db)
            if binding is not None and binding != current:
                raise OperationError("Startup approval storage changed.")
            if action in ("enable", "disable"):
                db.execute("UPDATE bg_control SET automatic=? WHERE owner=?", (action == "enable", self.ops.owner))
            elif action in ("pause", "resume", "stop"):
                db.execute("""UPDATE bg_control SET paused=?, worker=NULL,epoch=epoch+1,deadline=0
                              WHERE owner=?""", (action != "resume", self.ops.owner))
            elif action == "profile" and profile in POLL_SECONDS:
                db.execute("UPDATE bg_control SET profile=? WHERE owner=?", (profile, self.ops.owner))
            else:
                raise OperationError("Unsupported background configuration.")
            audit(db, self.ops.owner, "service", action)

    def status(self) -> dict:
        with self.ops.store.transaction(False) as db:
            result = dict(control(db, self.ops.owner))
            result["live"] = result["worker"] is not None and int(time.time()) < result["deadline"]
            return result

    def enqueue(self, project: str, key: str, grant: str, child: str, duration: int = 300) -> str:
        if type(duration) is not int or not 1 <= duration <= 3600:
            raise OperationError("Invalid session duration.")
        project = self.missions.scope(project)
        screened([key, grant, child], self.ops.runtime._contains_key)
        with self.ops.store.transaction() as db:
            row = mission(db, self.ops, key, project)
            valid_grant(db, row, grant)
            obj = _objective(db, child, key)
            if not obj["parent"] or obj["cancelled"] is not None:
                raise OperationError("A live child objective is required.")
            return self._enqueue(db, project, key, grant, child, int(time.time())+duration)

    def _enqueue(self, db, project, key, grant, child, expires):
        existing = db.execute("SELECT id,grant_id FROM bg_schedule WHERE mission=? AND objective=?",
                              (key,child)).fetchone()
        if existing:
            if existing["grant_id"] != grant:
                raise OperationError("Existing schedule has different authority.")
            return existing["id"]
        now, id_ = int(time.time()), uuid4().hex
        db.execute("INSERT INTO bg_schedule VALUES(?,?,?,?,?,?,'ready',?,?,?,NULL,NULL)",
                   (id_, self.ops.owner, project, key, child, grant, now, expires, MAX_RECOVERY_RETRIES))
        audit(db, self.ops.owner, id_, "scheduled")
        return id_

    def inspect(self, project: str, key: str) -> dict:
        with self.ops.store.transaction(False) as db:
            return dict(schedule(db,self.ops.owner,self.missions.scope(project),key))

    def cancel(self, project: str, key: str) -> dict:
        with self.ops.store.transaction() as db:
            row = schedule(db,self.ops.owner,self.missions.scope(project),key)
            self._cancel(db,row)
        return self.inspect(project,key)

    def _cancel(self, db, row):
        if row["state"] in ("ready", "claimed", "blocked"):
            state = self._outcome(db,row,"cancelled")
            if state == "cancelled":
                cancel_unstarted(db,row["job"])
            self._record(db,row,state,"owner_cancel")

    def retry(self, project: str, key: str) -> dict:
        project = self.missions.scope(project)
        with self.ops.store.transaction() as db:
            row = schedule(db,self.ops.owner,project,key)
            active = mission(db,self.ops,row["mission"],project)
            valid_grant(db,active,row["grant_id"])
            if row["state"] != "blocked" or int(time.time()) >= row["expires"]:
                raise OperationError("Only a current blocked schedule may be retried.")
            if row["job"]:
                job = self.ops.row(db,row["job"],project)
                if job["state"] != "queued":
                    raise OperationError("Existing attempt must be inspected through M4.")
            self._record(db,row,"ready","owner_retry")
        return self.inspect(project,key)

    def start(self, *, automatic: bool = False) -> tuple[str,int]:
        with self.ops.store.transaction() as db:
            store_identity(db)
            row = control(db,self.ops.owner)
            now = int(time.time())
            if row["paused"] or (automatic and not row["automatic"]):
                raise OperationError("Background startup is disabled or paused.")
            if row["worker"] and row["deadline"] > now:
                raise OperationError("A background worker already holds the lease.")
            fence = uuid4().hex, row["epoch"]+1
            db.execute("UPDATE bg_control SET worker=?,epoch=?,deadline=? WHERE owner=?",
                       (*fence, now+LEASE_SECONDS, self.ops.owner))
            audit(db,self.ops.owner,"service","started")
            return fence

    def release(self, fence: tuple[str,int]) -> None:
        with self.ops.store.transaction() as db:
            if db.execute("UPDATE bg_control SET worker=NULL,deadline=0 WHERE owner=? AND worker=? AND epoch=?",
                          (self.ops.owner,*fence)).rowcount:
                audit(db,self.ops.owner,"service","released")

    def _renew(self, db, fence, now):
        row = control(db,self.ops.owner)
        if row["paused"] or fence != (row["worker"],row["epoch"]) or now >= row["deadline"]:
            raise OperationError("Background lease is inactive.")
        db.execute("UPDATE bg_control SET deadline=? WHERE owner=?", (now+LEASE_SECONDS,self.ops.owner))

    def _outcome(self, db, row, fallback):
        if not row["job"]:
            return fallback
        job = db.execute("SELECT state FROM op_job WHERE id=?", (row["job"],)).fetchone()
        if job and job["state"] == "completed":
            return "completed"
        if not job or job["state"] in ("running","recovery_required"):
            return "reconciliation_required"
        return fallback

    def _record(self, db, row, state, reason):
        db.execute("UPDATE bg_schedule SET state=?,reason=? WHERE id=?", (state, reason, row["id"]))
        event = "recovery_retry_scheduled" if reason == "storage_contention_backoff" else state
        audit(db,self.ops.owner,row["id"],event)

    def _admit(self, db, screen, fence):
        row = mission(db,self.ops,screen["mission"],screen["project"])
        valid_grant(db,row,screen["grant_id"])
        child = _objective(db,screen["objective"],row["id"])
        prior = _job(db,child["id"],_version(db,child["id"])["version"])
        if prior and prior["id"] != screen["job"]:
            raise OperationError("The objective already has foreground work.")
        if prior and prior["grant_id"] != screen["grant_id"]:
            raise OperationError("Existing attempt uses different authority.")
        recovering = (prior and screen["reason"] == "storage_contention_backoff"
                      and failed_without_effect(db,prior["id"]))
        if prior and (recovering or prior["state"] == "queued"):
            change = repair_in_transaction(db,self.missions,row,child["id"])
            if change["state"] not in ("unchanged","revised") or (recovering and change["state"] != "revised"):
                raise OperationError("Queued work requires reconciliation.")
        job = _next_job(db,self.missions,row,child,screen["grant_id"])
        changed = db.execute("""INSERT INTO bg_binding VALUES(?,?,?,?) ON CONFLICT(job) DO UPDATE
                      SET worker=excluded.worker,epoch=excluded.epoch WHERE bg_binding.schedule=excluded.schedule""",
                   (job,screen["id"],*fence)).rowcount
        if changed != 1:
            raise OperationError("Background job binding failed.")
        db.execute("UPDATE bg_schedule SET job=? WHERE id=?", (job,screen["id"]))
        self._record(db,screen,"claimed","worker_lease")
        return job

    def _select(self, fence):
        sampled_at = time.monotonic()
        ready = resource_ready(self.ops.store.path)
        with self.ops.store.transaction() as db:
            store_identity(db)
            now = int(time.time())
            self._renew(db,fence,now)
            if not ready or time.monotonic() - sampled_at > MAX_TELEMETRY_AGE:
                return None
            progress(db,self,now)
            row = db.execute("""SELECT * FROM bg_schedule WHERE owner=? AND state IN ('ready','claimed')
                                AND due<=? ORDER BY due,id LIMIT 1""", (self.ops.owner,now)).fetchone()
            if not row:
                maintain(db,self,now)
                return None
            observed = self._outcome(db,row,None)
            if observed or now >= row["expires"]:
                if not observed:
                    cancel_unstarted(db,row["job"])
                self._record(db,row,observed or "expired","observed_state")
                return None
            if row["state"] == "claimed" and failed_without_effect(db,row["job"]):
                self._record(db,row,*retry_after_contention(db,row,now))
                return None
            return self._link(db, row, fence, now)

    def _link(self, db, row, fence, now):
        db.execute("SAVEPOINT background_admission")
        try:
            job = self._admit(db,row,fence)
        except (KnowledgeError, sqlite3.Error) as exc:
            retryable = transient_contention(exc)
            if not retryable and not isinstance(exc, KnowledgeError):
                raise
            db.execute("ROLLBACK TO background_admission")
            db.execute("RELEASE background_admission")
            if retryable:
                outcome = retry_after_contention(db,row,now)
            else:
                retire_if_authority_ended(db,row,now)
                outcome = "blocked","admission_rejected"
            self._record(db,row,*outcome)
            return None
        db.execute("RELEASE background_admission")
        return row,job

    def tick(self, fence: tuple[str,int]) -> dict | None:
        # A foreground interaction using this runtime already has the lock.
        if not self.ops.runtime._lock.acquire(blocking=False):
            return None
        try:
            with reserve(self.ops.store.path.parent, background=True) as acquired:
                return self._tick(fence) if acquired else None
        finally:
            self.ops.runtime._lock.release()

    def _tick(self, fence):
        selected = self._select(fence)
        if not selected:
            return None
        row,job = selected
        retryable = False
        try:
            receipt = self.ops.run(job,project=row["project"],fence=fence)
        except (KnowledgeError, sqlite3.Error) as exc:
            retryable = transient_contention(exc)
            receipt = None
        with self.ops.store.transaction() as db:
            live = control(db,self.ops.owner)
            current = schedule(db,self.ops.owner,row["project"],row["id"])
            if fence == (live["worker"],live["epoch"]) and current["state"] == "claimed":
                self._settle(db,current,job,retryable)
        return receipt

    def _settle(self, db, row, job, retryable):
        state = self._outcome(db,row,"blocked")
        if state == "blocked" and (failed_without_effect(db,job) or (
            retryable and db.execute("""SELECT 1 FROM op_job WHERE id=? AND state='queued'
                          AND NOT EXISTS(SELECT 1 FROM op_attempt WHERE job=?)""", (job,job)).fetchone()
        )):
            self._record(db,row,*retry_after_contention(db,row,int(time.time())))
        elif state == "blocked" and retire_if_authority_ended(db, row, int(time.time())):
            self._record(db,row,state,"authority_ended")
        else:
            self._record(db,row,state,"verified" if state == "completed" else "inspect_attempt")

    def serve(self, *, automatic: bool = False, once: bool = False, stop: Event | None = None) -> None:
        stop = stop or Event()
        fence = self.start(automatic=automatic)
        try:
            while not stop.is_set():
                try:
                    self.tick(fence)
                except OperationError:
                    state = self.status()
                    if fence != (state["worker"],state["epoch"]) or not state["live"]:
                        break
                    raise
                if once:
                    break
                stop.wait(POLL_SECONDS[self.status()["profile"]])
        finally:
            self.release(fence)

