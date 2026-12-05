"""Input rules for the Quasar brain: what may be stored, and how a query becomes words.

Every `clean_*` helper returns the clean value or raises BrainError, so a bad request can
never reach the database. Kept apart from brain.py so each file stays small and readable.
"""
from __future__ import annotations

import re
from collections.abc import Sequence

from cassini.brain_contracts import KINDS, MAX_TEXT, BrainError

_TAG = re.compile(r"[\w-]{1,40}")
_WORD = re.compile(r"[^\W_]+")
_STOPWORDS = frozenset([
    "a", "an", "and", "are", "about", "as", "at", "be", "by", "did", "do", "does", "for",
    "from", "how", "i", "in", "is", "it", "its", "my", "of", "on", "or", "our", "so",
    "that", "the", "their", "there", "this", "to", "us", "was", "we", "were", "what",
    "when", "where", "which", "who", "why", "will", "with", "you", "your",
])
_SECRETS = [re.compile(p) for p in (
    r"\bAIza[0-9A-Za-z_-]{35}",
    r"\bhf_[A-Za-z0-9]{30,}",
    r"\bsk-[A-Za-z0-9_-]{16,}",
    r"\b(?:gsk|nvapi|ghp|gho|xox[abp])[_-][A-Za-z0-9_-]{16,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",  # JSON web token
    r"://[^\s/:@]+:[^\s/@]{6,}@",  # password inside a URL
)] + [re.compile(
    r"\b[\w-]*(?:api[_-]?key|access[_-]?key|secret|passw(?:or)?d)[\"']?\s*[:=]\s*[\"']?\S{8,}",
    re.IGNORECASE,
)]
MAX_QUERY_WORDS = 32  # a pasted essay as a query must stay cheap

def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def norm(text: str) -> str:
    return " ".join(text.casefold().split())


def refuse_secrets(*values: str) -> None:
    if any(pattern.search(value) for value in values for pattern in _SECRETS):
        raise BrainError("this looks like a secret, so it was not stored")


def clean_text(text: object) -> str:
    if not isinstance(text, str):
        raise BrainError("text must be a string")
    text = text.strip()
    if not text or len(text) > MAX_TEXT:
        raise BrainError(f"text must be 1 to {MAX_TEXT} characters")
    refuse_secrets(text)
    return text


def clean_kind(kind: object) -> str:
    if kind not in KINDS:
        raise BrainError(f"kind must be one of {', '.join(KINDS)}")
    return kind  # type: ignore[return-value]


def clean_project(project: object) -> str | None:
    if project is None:
        return None
    if not isinstance(project, str) or not project.strip() or len(project.strip()) > 60:
        raise BrainError("project must be 1 to 60 characters")
    refuse_secrets(project)
    return project.strip().lower()


def clean_source(source: object) -> str:
    if not isinstance(source, str) or not 1 <= len(source.strip()) <= 80:
        raise BrainError("source must be 1 to 80 characters")
    return source.strip()


def clean_tags(tags: object) -> tuple[str, ...]:
    if isinstance(tags, (str, bytes)) or not isinstance(tags, Sequence):
        raise BrainError("tags must be a list of words")
    clean: list[str] = []
    for tag in tags:
        if not isinstance(tag, str) or not _TAG.fullmatch(tag.strip().lower()):
            raise BrainError("each tag must be 1 to 40 letters, digits, _ or -")
        refuse_secrets(tag)
        if (tag := tag.strip().lower()) not in clean:
            clean.append(tag)
    return tuple(clean)


def clean_pinned(pinned: object) -> bool:
    if not isinstance(pinned, bool):
        raise BrainError("pinned must be true or false")
    return pinned


def clean_id(memory_id: object) -> int:
    if not is_int(memory_id) or memory_id < 1:  # type: ignore[operator]
        raise BrainError("memory id must be a positive integer")
    return memory_id  # type: ignore[return-value]


def clean_limit(limit: object, maximum: int) -> int:
    if not is_int(limit) or not 1 <= limit <= maximum:  # type: ignore[operator]
        raise BrainError(f"limit must be 1 to {maximum}")
    return limit  # type: ignore[return-value]


def query_words(query: str) -> list[str]:
    """Distinct search words, stopwords removed, at most MAX_QUERY_WORDS, in query order."""
    words: dict[str, None] = {}
    for match in _WORD.finditer(query.casefold()):
        word = match.group()
        if word not in _STOPWORDS:
            words[word] = None
            if len(words) == MAX_QUERY_WORDS:
                break
    return list(words)
