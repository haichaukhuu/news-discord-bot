"""Duplicate detection across feeds and across runs."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import Article

_TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "ref", "at_")


def canonical_url(url: str) -> str:
    """Normalize a URL so trivially different links compare equal."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith(_TRACKING_PREFIXES)
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, urlencode(sorted(query)), ""))


def title_key(title: str) -> str:
    """Lowercase, accent-folded, punctuation-free title for fuzzy matching."""
    text = unicodedata.normalize("NFKD", title.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("đ", "d")
    return re.sub(r"[\W_]+", " ", text).strip()


def keys_for(article: Article) -> tuple[str, str]:
    return ("u:" + canonical_url(article.url), "t:" + title_key(article.title))


def dedupe(articles: Iterable[Article]) -> list[Article]:
    """Drop articles whose URL or title was already seen, keeping first."""
    seen: set[str] = set()
    out: list[Article] = []
    for a in articles:
        ks = keys_for(a)
        if any(k in seen for k in ks if len(k) > 2):
            continue
        seen.update(ks)
        out.append(a)
    return out


class SeenStore:
    """Remembers articles already delivered, optionally persisted to JSON.

    Keeps at most ``max_items`` keys (oldest dropped first).
    """

    def __init__(self, path: str | Path | None = None, max_items: int = 5000):
        self.path = Path(path) if path else None
        self.max_items = max_items
        self._keys: dict[str, None] = {}
        if self.path and self.path.exists():
            try:
                for k in json.loads(self.path.read_text("utf-8")):
                    self._keys[k] = None
            except (ValueError, OSError):
                self._keys = {}

    def is_seen(self, article: Article) -> bool:
        return any(k in self._keys for k in keys_for(article))

    def filter_new(self, articles: Iterable[Article]) -> list[Article]:
        return [a for a in articles if not self.is_seen(a)]

    def mark_seen(self, articles: Iterable[Article]) -> None:
        for a in articles:
            for k in keys_for(a):
                self._keys.pop(k, None)
                self._keys[k] = None
        while len(self._keys) > self.max_items:
            self._keys.pop(next(iter(self._keys)))
        self.save()

    def save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(list(self._keys)), "utf-8")
        tmp.replace(self.path)
