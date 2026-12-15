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
