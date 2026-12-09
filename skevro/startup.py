"""Actual startup checks for the desktop, with an independent loopback probe."""
import sqlite3
from contextlib import closing
from time import monotonic

from cassini.config import ConfigError
from cassini.local_models import models
from cassini.model_settings import active, effective_config, state
from cassini.openai_provider import configured_provider
from cassini.runtime_contracts import RuntimeError as CoreError

STORES = ("conversations.db", "brain.db", "usage.db")


def initialize(backend, emit, start_probe=None) -> tuple[dict, dict | None]:
    emit("Running", "Quasar Core")
    result = backend.diagnostics()
    emit("Ready", "Quasar Core and local inference gateway initialized")
    emit("Running", "SQLite integrity")
    checked = all([quick_check(backend.data / name) for name in STORES])
    emit("Ready" if checked else "Degraded", "SQLite integrity checked" if checked else "SQLite check time budget reached")
    emit("Running", "Provider configuration")
    try:
        selected = active(state(backend.data))
        legacy = backend.legacy()
    except ConfigError:
        emit("Degraded", "Provider configuration requires attention in Systems")
        emit("Skipped", "Runtime check requires valid settings")
        return result, None
    emit("Ready", "Provider configuration read")
    if selected is None:
        emit("Skipped", "No managed model selected" if not legacy else "Legacy routing will be checked on first request")
    else:
        emit("Ready", "Selected managed model configuration validated")
        route = effective_config(None, selected)
        provider = next(iter(route.providers.values()))
        configured_provider(provider, None)
        emit("Ready", "Managed chat route validated")
        emit("Pending", "Local runtime check")
        if start_probe:
            start_probe(selected)
    return result, selected


def quick_check(path) -> bool:
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro", uri=True, timeout=.25)) as db:
        deadline = monotonic() + .06
        db.set_progress_handler(lambda: monotonic() >= deadline, 500)
        try:
            result = db.execute("PRAGMA quick_check(1)").fetchone()
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT:
                return False
            raise
        except sqlite3.DatabaseError:
            raise CoreError(f"Could not read {path.name}. Inspect or restore this profile.") from None
        if result != ("ok",):
            raise CoreError(f"SQLite integrity check failed for {path.name}. Inspect or restore this profile.")
    return True


def check_model(selected: dict, emit) -> str:
    emit("Running", "Checking local runtime and selected model")
    try:
        runtime, endpoint = selected["runtime"], selected["endpoint"]
        available = selected["model"] in models(runtime, endpoint)
    except ConfigError as error:
        emit("Degraded", str(error))
        emit("Skipped", "Model availability and residency require a reachable runtime")
        return "Startup: runtime unavailable · Retry"
    if not available:
        emit("Degraded", "Local runtime reachable; selected model is not listed")
        return "Startup: selected model unavailable · Retry"
    emit("Ready", "Local runtime reachable; selected model listed")
    if runtime == "ollama":
        try:
            resident = selected["model"] in models(runtime, endpoint, loaded=True)
            emit("Ready" if resident else "Skipped", "Model resident" if resident else "Model is not resident")
        except ConfigError:
            emit("Degraded", "Ollama residency could not be checked")
    emit("Skipped", "Inference readiness requires an explicit model test")
    return "Startup: model listed · View status"
