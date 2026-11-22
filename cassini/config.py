import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


class ConfigError(Exception):
    pass


class MissingKeyError(ConfigError):
    pass


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    api_key_env: str
    paid: bool = False
    rpm: int | None = None
    tpm: int | None = None


@dataclass(frozen=True)
class RoleTarget:
    provider: str
    model: str


@dataclass(frozen=True)
class Config:
    providers: Mapping[str, ProviderConfig]
    roles: Mapping[str, tuple[RoleTarget, ...]]
    _env: Mapping[str, str] = field(default_factory=lambda: os.environ, repr=False,
                                    compare=False, kw_only=True)

    def api_key(self, provider: str) -> str:
        name = self.providers[provider].api_key_env
        key = self._env.get(name)
        if key is None or not key.strip():
            raise MissingKeyError(f"{provider}: missing environment variable {name}")
        return key


def _provider(name: str, settings: object) -> ProviderConfig:
    if not isinstance(settings, dict):
        raise ConfigError(f"{name}: expected a provider table")
    if settings.keys() - {"base_url", "api_key_env", "paid", "rpm", "tpm"}:
        raise ConfigError(f"{name}: unknown provider setting")
    base_url = settings.get("base_url")
    key_env = settings.get("api_key_env")
    if not isinstance(base_url, str) or not isinstance(key_env, str) or not key_env.strip():
        raise ConfigError(f"{name}: base_url and api_key_env are required")
    try:
        host = urlsplit(base_url).hostname
    except ValueError as exc:
        raise ConfigError(f"{name}: invalid base_url") from exc
    if not host or not (
        base_url.startswith("https://")
        or (base_url.startswith("http://") and host in {"localhost", "127.0.0.1"})
    ):
        raise ConfigError(f"{name}: base_url must use HTTPS or local HTTP")
    for limit in ("rpm", "tpm"):
        if limit in settings and (type(settings[limit]) is not int or settings[limit] <= 0):
            raise ConfigError(f"{name}: {limit} must be a positive integer")
    paid = settings.get("paid", False)
    if not isinstance(paid, bool):
        raise ConfigError(f"{name}: paid must be a boolean")
    return ProviderConfig(name, base_url, key_env, paid, settings.get("rpm"), settings.get("tpm"))


def _targets(
    name: str, entries: object, providers: Mapping[str, ProviderConfig]
) -> tuple[RoleTarget, ...]:
    if not isinstance(entries, list) or not entries:
        raise ConfigError(f"{name}: expected a non-empty list of targets")
    targets = []
    for entry in entries:
        if not isinstance(entry, str):
            raise ConfigError(f"{name}: expected a provider:model string")
        provider, _, model = entry.partition(":")
        if not model.strip():
            raise ConfigError(f"{name}: expected a model in {entry!r}")
        if provider not in providers:
            raise ConfigError(f"{name}: unknown provider {provider!r}")
        targets.append(RoleTarget(provider, model))
    return tuple(targets)


def load_config(path: str | Path, env: Mapping[str, str] | None = None) -> Config:
    try:
        with Path(path).open("rb") as source:
            document = tomllib.load(source)
    except (OSError, ValueError) as exc:
        raise ConfigError(f"{path}: unable to read TOML config") from exc
    if document.keys() - {"providers", "roles"}:
        raise ConfigError("unknown top-level setting")
    settings = document.get("providers")
    if not isinstance(settings, dict) or not settings:
        raise ConfigError("expected a non-empty providers table")
    providers = {name: _provider(name, table) for name, table in settings.items()}
    roles = document.get("roles", {})
    if not isinstance(roles, dict):
        raise ConfigError("expected a roles table")
    targets = {name: _targets(name, entries, providers) for name, entries in roles.items()}
    return Config(providers, targets, _env=os.environ if env is None else env)
