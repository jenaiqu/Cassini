"""Single-use grants and verification within the operational SQLite write transaction."""
import hashlib
import json
import os
import sqlite3
import time
from uuid import uuid4

from cassini.contracts import Decision, Mode
from cassini.knowledge_types import digest, encoded, read_json
from cassini.op_contracts import Action, OperationError, capability, decision
from cassini.op_store import private_store, transition


def owner_consent(action: Action) -> bool:
    """Trusted local foreground interaction. Redirected streams cannot supply consent."""
    return confirm_terminal(action.envelope(), "Private create-only SQLite operation. Review all fields.")


def confirm_terminal(payload: dict, title: str) -> bool:
    challenge = uuid4().hex[:12]
    if os.name != "posix":
        raise OperationError("Local owner approval unavailable on this platform.")
    try:
        with open("/dev/tty", "w", encoding="utf-8") as out, open("/dev/tty", encoding="utf-8") as inp:
            out.write(f"\n{title}\n")
            out.write(json.dumps(payload, ensure_ascii=True, indent=2))
            out.write(f"\nApprove this action once by typing {challenge} (anything else rejects): ")
            out.flush()
            return inp.readline(64).strip() == challenge
    except OSError:
        raise OperationError("A local controlling terminal is required for approval.") from None


def require_private(store) -> None:
    if not private_store(store.path):
        raise OperationError("Private owner-controlled POSIX storage is required for scratch notes.")


def current_action(service, row) -> Action:
    action = service.resolve(row["id"], row["cap"], read_json(row["args"]), row["project"], Mode(row["task_mode"]))
    if action.fingerprint != row["digest"]:
        raise OperationError("Action binding has changed.")
    return action


def checked_grant(db, action: Action, now: int, request: str = "", fence=None):
    if request.startswith("m5:"):
        from cassini.background_store import check_fence
        from cassini.mission_store import check_job

        check_job(db, action.job, request)
        check_fence(db, action.job, fence)
    spec = capability(action.capability)
    requirement = decision(spec, Mode(action.mode), Mode(action.task_mode))
    if requirement == Decision.DENY:
        raise OperationError("Operation denied.")
    if requirement != Decision.ASK:
        return None
    grant = db.execute("SELECT * FROM op_grant WHERE job=?", (action.job,)).fetchone()
    if (not grant or grant["digest"] != action.fingerprint or grant["used"] is not None
            or grant["revoked"] is not None or not grant["issued"] <= now < grant["expires"]):
        raise OperationError("A current single-use owner approval is required.")
    return grant["id"]


def _scratch(db, action, args, grant, now):
    if not grant:
        raise OperationError("Scratch creation requires a grant.")
    note = uuid4().hex
    db.execute("INSERT INTO op_note VALUES(?,?,?,?,?,?)", (action.job, note, action.owner,
                                                         action.project, args["text"], now))
    row = db.execute("SELECT text FROM op_note WHERE job=? AND id=? AND owner=? AND project=?",
                     (action.job, note, action.owner, action.project)).fetchone()
    if not row or row["text"] != args["text"]:
        raise OperationError("Scratch readback failed.")
    return dict(note=note, sha256=hashlib.sha256(row["text"].encode()).hexdigest())


def verified_result(service, db, action, grant, now):
    args = read_json(action.arguments)
    if action.capability == "scratch.create_note":
        require_private(service.store)
        return _scratch(db, action, args, grant, now)
    if action.capability == "math.multiply":
        a, b = args["a"], args["b"]
        value = a * b
        if (a and divmod(value, a) != (b, 0)) or (not a and value != 0):
            raise OperationError("Calculation verification failed.")
        return dict(value=value)
    if action.capability == "knowledge.evidence":
        result = service.evidence(args["entity"], action.project)
        if digest(result) != action.binding:
            raise OperationError("Evidence changed during inspection.")
        return result
    raise OperationError("Unsupported execution.")


def finish(service, job, project, attempt, *, fence=None):
    with service.store.transaction() as db:
        row = service.row(db, job, project)
        if row["state"] != "running":
            raise OperationError("Attempt is no longer running.")
        action = current_action(service, row)
        now = int(time.time())
        grant = checked_grant(db, action, now, row["request"], fence)
        result = verified_result(service, db, action, grant, now)
        payload = encoded(result)
        if len(payload.encode()) > 16384:
            raise OperationError("Result exceeds operation budget.")
        if grant and db.execute("UPDATE op_grant SET used=? WHERE id=? AND used IS NULL", (now, grant)).rowcount != 1:
            raise OperationError("Grant consumption failed.")
        updated = db.execute("UPDATE op_attempt SET finished=?,disposition='verified' WHERE id=? AND job=?",
                   (now, attempt, job))
        if updated.rowcount != 1 or db.execute("UPDATE op_job SET result=? WHERE id=?", (payload, job)).rowcount != 1:
            raise OperationError("Completion receipt failed.")
        transition(db, job, "completed")


def reconcile(db: sqlite3.Connection, row, requested: str = "interrupted") -> None:
    job = row["id"]
    # All enabled effects commit with completion under the same SQLite writer lock.
    note = db.execute("SELECT 1 FROM op_note WHERE job=?", (job,)).fetchone()
    state = "recovery_required" if note or row["cap"] not in (
        "math.multiply", "knowledge.evidence", "scratch.create_note"
    ) else requested
    now = int(time.time())
    db.execute("UPDATE op_attempt SET finished=?,disposition=? WHERE job=?",
               (now, "unknown" if state == "recovery_required" else "no_effect", job))
    db.execute("UPDATE op_grant SET revoked=? WHERE job=? AND used IS NULL", (now, job))
    transition(db, job, state)
