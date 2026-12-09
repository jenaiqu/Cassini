"""Model Manager selections and registrations in the existing usage database."""
import json
import os
import stat
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from cassini.config import Config, ProviderConfig, RoleTarget
from cassini.local_models import PROFILES, ModelError, endpoint, model_id

TABLE = """CREATE TABLE IF NOT EXISTS local_model_settings(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), document TEXT NOT NULL)"""
PROVIDER_NAME = "managed-local"


def _read(db) -> dict:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_model_settings'").fetchone():
        return {}
    row = db.execute("SELECT document FROM local_model_settings WHERE singleton=1").fetchone()
    if row is None:
        return {}
    try:
        document = json.loads(row[0])
        if isinstance(document, dict):
            return document
    except (ValueError, RecursionError):
        pass
    raise ModelError("Could not read the local Model Manager settings.")


def state(directory: Path, update: Callable[[dict], None] | None = None) -> dict:
    path = directory / "usage.db"
    if update is None:
        if not path.is_file():
            return {}
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
            document = _read(db)
        if document:
            _check_write_location(path)
        return document
    from cassini.runtime import _private_database, _private_directory

    _private_directory(directory)
    _check_write_location(path)
    with closing(sqlite3.connect(_private_database(path), timeout=5)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            raise ModelError("The usage database schema is unsupported.")
        db.execute(TABLE)
        document = _read(db)
        update(document)
        db.execute("""INSERT INTO local_model_settings VALUES(1,?)
                   ON CONFLICT(singleton) DO UPDATE SET document=excluded.document""",
                   (json.dumps(document, ensure_ascii=False),))
        return document


def _check_write_location(path):
    files = (path, *(path.with_name(path.name + suffix) for suffix in ("-wal", "-shm", "-journal")))
    for candidate in (*files, *path.absolute().parents):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            if candidate in files:
                continue
            raise
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ModelError("Model settings require a data directory without symbolic links or junctions.")
        if candidate in files:
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ModelError("Model settings require regular, unshared database files.")
            if os.name == "posix" and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
                raise ModelError("Model settings require owner-private database files.")
    if os.name == "posix":
        parent = path.parent.stat()
        if parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
            raise ModelError("Model settings require an owner-private data directory.")


def profile_settings(selected: dict) -> tuple[int, int, float | None]:
    try:
        default_context, default_tokens = PROFILES[selected["profile"]]
    except (KeyError, TypeError):
        raise ModelError("Choose a supported inference profile.") from None
    context = selected.get("context_limit", default_context)
    tokens = selected.get("max_tokens", default_tokens)
    temperature = selected.get("temperature")
    if type(context) is not int or not 512 <= context <= 4096:
        raise ModelError("Set the context limit to 512–4096 tokens.")
    if type(tokens) is not int or not 1 <= tokens <= min(2048, context - 128):
        raise ModelError("Set the output limit below the context limit with 128 tokens reserved for input.")
    if temperature is not None and (type(temperature) not in (int, float) or not 0 <= temperature <= 2):
        raise ModelError("Set the temperature between 0 and 2.")
    return context, tokens, temperature


def active(document: dict) -> dict | None:
    selected = document.get("active")
    if selected is None:
        return None
    try:
        profile_settings(selected)
        if endpoint(selected["runtime"], selected["endpoint"]) != selected["endpoint"]:
            raise ValueError
        model_id(selected["model"])
        return selected
    except (KeyError, TypeError, ValueError, ModelError):
        raise ModelError("The saved primary model settings are invalid. Run models disconnect to reset.") from None


def effective_config(config: Config | None, selected: dict | None) -> Config | None:
    if selected is None:
        return config
    config = config or Config({}, {})
    name = PROVIDER_NAME
    while name in config.providers:
        name += "-local"
    context, _, _ = profile_settings(selected)
    provider = ProviderConfig(name, selected["endpoint"] + "/v1", None,
                              ollama_direct_answer=selected["runtime"] == "ollama"
                              and selected["profile"] != "deep")
    target = RoleTarget(name, selected["model"], context)
    return replace(config, providers={**config.providers, name: provider}, roles={**config.roles, "chat": (target,)})
