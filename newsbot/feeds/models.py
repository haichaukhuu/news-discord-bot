"""Data types for the feeds package."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    feeds: tuple[str, ...]
    language: str  # "vi" or "en"
    region: str  # "vietnam" or "world"
    homepage: str = ""
    # Google News search feeds append " - Publisher" to titles; strip it.
    title_suffix: str | None = None
    # Topic of each URL in ``feeds`` (same order). Missing entries: "general".
    topics: tuple[str, ...] = ()
    # Aggregator feeds (Google News searches): show the real publisher from
    # each item's <source> tag, e.g. "VnExpress (via Google News)".
    aggregator: bool = False
    # "news" or "social" (Reddit, Hacker News...).
    kind: str = "news"

    def topic_for(self, url: str) -> str:
        try:
            return self.topics[self.feeds.index(url)]
        except (ValueError, IndexError):
            return "general"


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    source_id: str
    source_name: str
    published: datetime | None
    summary: str = ""
    language: str = "en"
    region: str = "world"
    tags: tuple[str, ...] = field(default_factory=tuple)
    topic: str = "general"
    kind: str = "news"
