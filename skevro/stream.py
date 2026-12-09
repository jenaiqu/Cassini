"""Progressive final-answer text for a selected, keyless Ollama runtime."""
import ipaddress
import json
import socket
from contextvars import ContextVar
from http.client import HTTPConnection, HTTPException, IncompleteRead
from threading import Event, Lock
from urllib.parse import urlsplit

from cassini.contracts import ProviderError
from cassini.inference_diagnostics import record
from cassini.openai_provider import MAX_RESPONSE_BYTES, OpenAICompatProvider

delivery = ContextVar("skevro_chat_delivery", default=None)


class Stream:
    def __init__(self):
        self.stopped = Event()
        self.enabled = Event()
        self.lock = Lock()
        self.pending = []
        self.socket = None

    def stop(self):
        self.stopped.set()
        with self.lock:
            if self.socket:
                try:
                    self.socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def check(self):
        if self.stopped.is_set():
            record("transport", "cancelled")
            raise ProviderError("Generation was cancelled.", retryable=False)

    def write(self, text: str):
        with self.lock:
            self.pending.append(text)

    def take(self) -> str:
        with self.lock:
            text = "".join(self.pending)
            self.pending.clear()
            return text

    def provider(self, config, key):
        if key or config.paid or config.api_key_env or config.name != "managed-local":
            raise ValueError("Streaming requires the keyless managed provider.")
        self.enabled.set()
        return OpenAICompatProvider(config.name, config.base_url, key, transport=self.exchange,
                                    timeout=config.timeout, ollama_direct_answer=config.ollama_direct_answer)

    def exchange(self, url, headers, body, timeout):
        self.check()
        payload = json.loads(body)
        payload.update(stream=True, stream_options={"include_usage": True})
        target = urlsplit(url)
        if target.scheme != "http" or not ipaddress.ip_address(target.hostname or "").is_loopback:
            raise ProviderError("Streaming requires a loopback server.", retryable=False)
        connection = HTTPConnection(target.hostname, target.port, timeout=timeout)
        try:
            connection.connect()
            with self.lock:
                # HTTPConnection closes its handle when the response owns the stream.
                self.socket = connection.sock.dup()
            self.check()
            connection.request("POST", target.path, body=json.dumps(payload).encode(), headers=dict(headers))
            with connection.getresponse() as response:
                meta = {key.lower(): value for key, value in response.getheaders()}
                body = self.read_body(response, meta)
                self.check()
                return response.status, body, meta
        except (OSError, HTTPException):
            self.check()
            raise
        finally:
            with self.lock:
                if self.socket:
                    self.socket.close()
                    self.socket = None
            connection.close()

    def read_body(self, response, meta: dict) -> bytes:
        if response.status == 200 and meta.get("content-type", "").lower().startswith("text/event-stream"):
            meta["content-type"] = "application/json"
            return self.read_events(response)
        body = response.read(MAX_RESPONSE_BYTES + 1)
        if remaining := getattr(response, "length", None):
            raise IncompleteRead(body, remaining)
        return body

    def read_events(self, response) -> bytes:
        parts, reason, usage = [], None, {}
        remaining = MAX_RESPONSE_BYTES
        while True:
            self.check()
            line = response.readline(min(remaining+1, 128 * 1024))
            self.check()
            if not line:
                return _final(parts, reason, usage)
            remaining -= len(line)
            if remaining < 0 or len(line) == 128 * 1024:
                raise ProviderError("The streamed response exceeded the size limit.", retryable=False)
            if not line.startswith(b"data:"):
                continue
            encoded = line[5:].strip()
            if encoded == b"[DONE]":
                return _final(parts, reason, usage)
            content, finish, counts = _event(encoded)
            if content:
                parts.append(content)
                self.write(content)
            if finish:
                reason = finish
            if counts:
                usage = counts


def _event(encoded: bytes) -> tuple[str, str | None, dict]:
    try:
        value = json.loads(encoded)
        if "error" in value:
            raise ValueError
        counts = value.get("usage") or {}
        choices = value["choices"]
        if not choices:
            return "", None, counts
        choice = choices[0]
        if choice.get("index", 0) != 0:
            raise ValueError
        content = choice.get("delta", {}).get("content") or ""
        if not isinstance(content, str):
            raise ValueError
        content.encode("utf-8")
        return content, choice.get("finish_reason"), counts
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        record("response_parse", "malformed_response")
        raise ProviderError("The server returned invalid streaming data.", retryable=False) from None


def _final(parts: list[str], reason: str | None, usage: dict) -> bytes:
    if reason is None:
        record("transport", "interrupted_response")
        raise ProviderError("The stream ended without a terminal response.", retryable=False)
    return json.dumps({"choices": [{"message": {"content": "".join(parts)}, "finish_reason": reason}],
                       "usage": usage}, ensure_ascii=True).encode()
