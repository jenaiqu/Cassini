"""Display only bounded, public metadata in the technical console."""
import re
from datetime import datetime, timezone

AUDIT_KINDS = frozenset((
    "proposed", "awaiting_approval", "owner_approved", "owner_rejected", "queued", "running",
    "completed", "cancelled", "interrupted", "failed", "recovery_required",
    "storage_failure", "storage_contention", "validation_failure",
))


def audit_line(event: dict, *, history: bool) -> str:
    at = event["at"]
    timestamp = (datetime.fromtimestamp(at, timezone.utc).strftime("%H:%M:%SZ")
                 if type(at) is int and 0 <= at < 4102444800 else "Time unavailable")
    kind = event["kind"] if event["kind"] in AUDIT_KINDS else "other"
    job = event["job"]
    identity = f"  job {job[:8]}" if isinstance(job, str) and re.fullmatch(r"[a-f0-9]{32}", job) else ""
    return f"{timestamp}  {'History' if history else 'Live'} · Core audit #{event['seq']}  {kind}{identity}"


def model_summary(result: dict) -> dict:
    connection = result.get("connection")
    available, loaded = result.get("available"), result.get("loaded")
    return dict(selected=result.get("state") == "selected",
                connection=connection if connection in ("reachable", "unavailable") else "unknown",
                available=available if type(available) is bool else None,
                loaded=loaded if type(loaded) is bool else None,
                configuration_error=result.get("state") == "configuration_error"
                or bool(result.get("legacy_configuration_error")))
