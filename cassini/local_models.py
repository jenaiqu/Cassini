"""Loopback discovery and model lifecycle calls for installed local runtimes."""
import ipaddress
import json
import re
from http.client import HTTPException
from urllib.parse import urlsplit

from cassini.contracts import ProviderError
from cassini.openai_provider import urllib_transport_with_headers


class ModelError(ValueError):
    pass


RUNTIMES = {"ollama": 11434, "llama.cpp": 8080}
PROFILES = {"fast": (2048, 128), "standard": (4096, 256), "deep": (4096, 512)}


def endpoint(runtime: str, supplied: str | None = None) -> str:
    if runtime not in RUNTIMES:
        raise ModelError("Choose ollama or llama.cpp.")
    value = supplied if supplied is not None else f"http://127.0.0.1:{RUNTIMES[runtime]}"
    try:
        if not re.fullmatch(r"http://[A-Za-z0-9.\[\]:]+/?", value):
            raise ValueError
        url = urlsplit(value)
        host = url.hostname
        ip = ipaddress.ip_address("127.0.0.1" if host == "localhost" else host or "")
        if not ip.is_loopback or url.port == 0:
            raise ValueError
    except ValueError:
        raise ModelError("Use a local HTTP loopback address, for example http://127.0.0.1:11434.") from None
    address = f"[{ip}]" if ip.version == 6 else str(ip)
    return f"http://{address}:{url.port or 80}"


def model_id(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 512 or not value.isprintable():
        raise ModelError("The local runtime supplied an invalid model identifier.")
    return value


def _call(base: str, path: str, data: dict | None = None) -> dict:
    try:
        payload = None if data is None else json.dumps(data).encode("utf-8")
        status, raw, _ = urllib_transport_with_headers(
            base + path, {"Content-Type": "application/json"}, payload,
            3 if data is None else 60, method="GET" if data is None else "POST",
        )
    except (OSError, HTTPException):
        raise ModelError("The local runtime is unavailable. Start it locally and check its port.") from None
    except ProviderError:
        raise ModelError("The local runtime returned an oversized reply.") from None
    if status != 200:
        raise ModelError(f"The local runtime returned HTTP {status}. Check its runtime type and server settings.")
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError):
        raise ModelError("The local runtime returned malformed JSON.") from None
    if not isinstance(document, dict):
        raise ModelError("The local runtime returned an unexpected document.")
    return document


def models(runtime: str, base: str, *, loaded: bool = False) -> list[str]:
    base = endpoint(runtime, base)
    if loaded and runtime != "ollama":
        raise ModelError("This runtime does not report model residency through Quasar.")
    if runtime == "ollama":
        data = _call(base, "/api/ps" if loaded else "/api/tags").get("models")
        field = "name"
    else:
        data = _call(base, "/v1/models").get("data")
        field = "id"
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ModelError("The local runtime returned an invalid model list.")
    return sorted({model_id(item.get(field)) for item in data})


def residency(base: str, model: str, minutes: int) -> bool:
    """Request an explicit Ollama load/unload, then check what the server reports."""
    base = endpoint("ollama", base)
    if model not in models("ollama", base):
        raise ModelError("The selected model is no longer available in Ollama.")
    result = _call(base, "/api/generate", {"model": model, "stream": False, "keep_alive": f"{minutes}m"})
    if result.get("done") is not True:
        raise ModelError("Ollama did not confirm the lifecycle operation.")
    return model in models("ollama", base, loaded=True)
