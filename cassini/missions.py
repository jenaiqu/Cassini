"""Local-owner missions and immutable standing-grant issuance records."""
import time

from cassini.knowledge_types import digest, encoded, read_json, screened, string
from cassini.mission_store import install, mission, new_id, record, store_identity
from cassini.op_contracts import OperationError, arguments, capability
from cassini.op_execution import confirm_terminal, require_private

DAY = 86400
CAPS = ("math.multiply", "knowledge.evidence")


def item(ops, value: dict, project: str) -> dict:
    if not isinstance(value, dict) or value.keys() != {"cap", "args"} or value["cap"] not in CAPS:
        raise OperationError("Unsupported mission operation.")
    spec = capability(value["cap"])
    args = read_json(arguments(spec, value["args"], ops.runtime._contains_key))
    if spec.effect == "read":
        ops.evidence(args["entity"], project)
    return dict(cap=spec.id, args=args)


class Missions:
    def __init__(self, ops):
        self.ops = ops
        install(ops.store)

    def scope(self, project: str) -> str:
        scope = self.ops.scope(project)
        if not scope:
            raise OperationError("A named project is required.")
        return scope

    def create(self, project: str, purpose: str, criteria: str, scope: list) -> dict:
        project = self.scope(project)
        screened([purpose, criteria, scope], self.ops.runtime._contains_key)
        purpose, criteria = string(purpose, 1000), string(criteria, 1000)
        if not isinstance(scope, list) or not 1 <= len(scope) <= 16:
            raise OperationError("Supply one to sixteen exact local operations.")
        items = [item(self.ops, entry, project) for entry in scope]
        if len({encoded(entry) for entry in items}) != len(items):
            raise OperationError("Duplicate mission operations.")
        key = new_id()
        with self.ops.store.transaction() as db:
            db.execute("INSERT INTO m5_mission VALUES(?,?,?,?,?,?,?,'draft',?)",
                       (key, self.ops.owner, project, self.ops.store.node, purpose, criteria,
                        encoded(items), int(time.time())))
            record(db, key, "proposed", key)
        return self.inspect(project, key)

    def inspect(self, project: str, key: str) -> dict:
        with self.ops.store.transaction(False) as db:
            row = dict(mission(db, self.ops, key, self.scope(project)))
        row["scope"] = read_json(row["scope"])
        screened(row, self.ops.runtime._contains_key)
        return row

    def authorize(self, project: str, key: str, *, days: int = 30, renew: str | None = None) -> dict:
        if type(days) is not int or not 1 <= days <= 30:
            raise OperationError("Grant duration must be between 1 and 30 days.")
        require_private(self.ops.store)
        snapshot = self.inspect(project, key)
        needed = "draft" if renew is None else "active"
        if snapshot["state"] != needed:
            raise OperationError("Mission state does not allow grant issuance.")
        with self.ops.store.transaction(False) as db:
            storage = store_identity(db)
        now = int(time.time())
        preview = dict(mission=snapshot, valid_from=now, expires=now+days*DAY, previous=renew, storage=storage,
                       effects=["compute", "scoped read"], minimum_interval_seconds=1, inflight_per_mission=1)
        start = time.monotonic()
        if not confirm_terminal(preview, "Review mission and standing grant"):
            raise OperationError("Owner declined standing grant.")
        if time.monotonic() - start >= 300:
            raise OperationError("Standing grant preview expired.")
        key_id = new_id()
        with self.ops.store.transaction() as db:
            self._issue(db, snapshot, preview, key_id)
        return dict(id=key_id, mission=key, expires=preview["expires"], previous=renew)

    def _issue(self, db, snapshot, preview, key_id):
        key, project = snapshot["id"], snapshot["project"]
        row = mission(db, self.ops, key, project)
        live = dict(row)
        live["scope"] = read_json(live["scope"])
        if live != snapshot or not preview["valid_from"] <= int(time.time()) < preview["expires"]:
            raise OperationError("Standing grant preview is stale.")
        if preview["storage"] != store_identity(db):
            raise OperationError("Standing grant storage changed.")
        renew = preview["previous"]
        if renew is not None:
            changed = db.execute("UPDATE m5_grant SET revoked=? WHERE mission=? AND id=? AND revoked IS NULL",
                                 (int(time.time()), key, renew)).rowcount
            if changed != 1:
                raise OperationError("Previous grant is unavailable.")
        db.execute("INSERT INTO m5_grant VALUES(?,?,?,?,NULL,?,?,?)",
                   (key_id, key, preview["valid_from"], preview["expires"], renew, digest(preview), preview["storage"]))
        db.execute("UPDATE m5_mission SET state='active' WHERE id=?", (key,))
        record(db, key, "renewed" if renew else "owner_approved", key_id)

    def revoke(self, project: str, key: str, grant: str) -> None:
        with self.ops.store.transaction() as db:
            mission(db, self.ops, key, self.scope(project))
            if db.execute("UPDATE m5_grant SET revoked=? WHERE mission=? AND id=? AND revoked IS NULL",
                          (int(time.time()), key, grant)).rowcount != 1:
                raise OperationError("Standing grant unavailable.")
            record(db, key, "revoked", grant)

    def set_state(self, project: str, key: str, state: str) -> dict:
        project = self.scope(project)
        with self.ops.store.transaction() as db:
            row = mission(db, self.ops, key, project)
            if (row["state"], state) not in (("active","suspended"), ("suspended","active"),
                                             ("active","revoked"), ("suspended","revoked")):
                raise OperationError("Invalid mission state transition.")
            db.execute("UPDATE m5_mission SET state=? WHERE id=?", (state, key))
            record(db, key, state, key)
        return self.inspect(project, key)
