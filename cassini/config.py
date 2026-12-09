import ipaddress
import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


class ConfigError(Exception):
    pass


class ModelError(ConfigError):
    """Rejected local model settings or an unavailable model runtime."""


class MissingKeyError(ConfigError):
    pass


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    api_key_env: str | None
    paid: bool = False
    rpm: int | None = None
    tpm: int | None = None
    timeout: float = 60
    ollama_direct_answer: bool = field(default=False, kw_only=True)


@dataclass(frozen=True)
class RoleTarget:
    provider: str
    model: str
    context_limit: int | None = None


@dataclass(frozen=True)
class Config:
    providers: Mapping[str, ProviderConfig]
    roles: Mapping[str, tuple[RoleTarget, ...]]
    _env: Mapping[str, str] = field(default_factory=lambda: os.environ, repr=False,
                                    compare=False, kw_only=True)

    def api_key(self, provider: str) -> str | None:
        name = self.providers[provider].api_key_env
        if name is None:
            return None
        key = self._env.get(name)
        if key is None or not key.strip():
            raise MissingKeyError(f"{provider}: missing environment variable {name}")
        return key


def is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _provider_endpoint(name: str, base_url: object) -> tuple[str, bool]:
    if not isinstance(base_url, str):
        raise ConfigError(f"{name}: base_url is required")
    try:
        url = urlsplit(base_url)
        host = url.hostname
        url.port  # validate an explicit port
    except ValueError:
        raise ConfigError(f"{name}: invalid base_url") from None
    if not host or url.username is not None or url.password is not None:
        raise ConfigError(f"{name}: base_url requires a host and no credentials")
    local = is_loopback_host(host)
    if url.scheme != "https" and not (url.scheme == "http" and local):
        raise ConfigError(f"{name}: base_url must use HTTPS or local HTTP")
    return base_url, local


def _provider(name: str, settings: object) -> ProviderConfig:
    if not isinstance(settings, dict):
        raise ConfigError(f"{name}: expected a provider table")
    allowed = {"base_url", "api_key_env", "paid", "rpm", "tpm", "keyless", "request_timeout"}
    if settings.keys() - allowed:
        raise ConfigError(f"{name}: unknown provider setting")
    base_url, local = _provider_endpoint(name, settings.get("base_url"))
    key_env = settings.get("api_key_env")
    keyless = settings.get("keyless", False)
    if not isinstance(keyless, bool):
        raise ConfigError(f"{name}: keyless must be a boolean")
    if keyless:
        if not local or "api_key_env" in settings:
            raise ConfigError(f"{name}: keyless requires loopback and no api_key_env")
    elif not isinstance(key_env, str) or not key_env.strip():
        raise ConfigError(f"{name}: api_key_env is required")
    timeout = settings.get("request_timeout", 60)
    if type(timeout) not in (int, float) or not 0 < timeout <= 600:
        raise ConfigError(f"{name}: request_timeout must be greater than 0 and at most 600 seconds")
    for limit in ("rpm", "tpm"):
        if limit in settings and (type(settings[limit]) is not int or settings[limit] <= 0):
            raise ConfigError(f"{name}: {limit} must be a positive integer")
    paid = settings.get("paid", False)
    if not isinstance(paid, bool):
        raise ConfigError(f"{name}: paid must be a boolean")
    return ProviderConfig(
        name, base_url, key_env, paid, settings.get("rpm"), settings.get("tpm"), timeout
    )


def _targets(
    name: str, entries: object, providers: Mapping[str, ProviderConfig]
) -> tuple[RoleTarget, ...]:
    if not isinstance(entries, list) or not entries:
        raise ConfigError(f"{name}: expected a non-empty list of targets")
    return tuple(_target(name, entry, providers) for entry in entries)


def _target(
    name: str, entry: object, providers: Mapping[str, ProviderConfig]
) -> RoleTarget:
    limit = None
    if isinstance(entry, str):
        provider, _, model = entry.partition(":")
    elif isinstance(entry, dict) and not entry.keys() - {"provider", "model", "context_limit"}:
        provider, model = entry.get("provider"), entry.get("model")
        limit = entry.get("context_limit")
        if "context_limit" in entry and (type(limit) is not int or limit <= 0):
            raise ConfigError(f"{name}: context_limit must be a positive integer")
    else:
        raise ConfigError(f"{name}: expected a provider:model string or target table")
    if not isinstance(model, str) or not model.strip():
        raise ConfigError(f"{name}: expected a target model")
    if not isinstance(provider, str) or provider not in providers:
        raise ConfigError(f"{name}: unknown provider {provider!r}")
    return RoleTarget(provider, model, limit)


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
