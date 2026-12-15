"""Registry of news sources.

The list itself lives in config.toml (see the notes there on why Reuters and
AP go through Google News, and which URLs are unverified). The bot loads it
at startup with ``set_sources``; anything that fetches before that gets the
repo's config.toml via ``load_default_sources``.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Iterable

from .models import Source

from ..config import TOPICS  # noqa: E402  (single source of truth)

SOURCES: dict[str, Source] = {}
VIETNAM_SOURCES: list[str] = []
WORLD_SOURCES: list[str] = []


def _reindex() -> None:
    VIETNAM_SOURCES[:] = [s.id for s in SOURCES.values() if s.region == "vietnam"]
    WORLD_SOURCES[:] = [s.id for s in SOURCES.values() if s.region == "world"]


def set_sources(sources: Iterable[Source]) -> None:
    """Replace the source registry in place.

    Sources sharing an id are merged into one source with several feeds.
    """
    merged: dict[str, Source] = {}
    for src in sources:
        topics = src.topics + ("general",) * (len(src.feeds) - len(src.topics))
        src = replace(src, topics=topics)
        if src.id in merged:
            prev = merged[src.id]
            src = replace(prev, feeds=prev.feeds + src.feeds, topics=prev.topics + src.topics)
        merged[src.id] = src
    if not merged:
        raise ValueError("At least one source is required")
    SOURCES.clear()
    SOURCES.update(merged)
    _reindex()


def sources_from_feeds(feeds) -> list[Source]:
    """Build sources from ``newsbot.config.Feed`` entries."""
    return [
        Source(
            id=f.id,
            name=f.name,
            feeds=(f.url,),
            language=f.language,
            region=f.region,
            title_suffix=f.title_suffix,
            topics=(f.topic,),
            aggregator=f.aggregator,
            kind=f.kind,
        )
        for f in feeds
    ]


def load_default_sources(path: str | Path | None = None) -> None:
    from ..config import load_config

    if path is None:
        path = Path(__file__).resolve().parents[2] / "config.toml"
    set_sources(sources_from_feeds(load_config(path, require_token=False).feeds))


def ensure_sources() -> None:
    if not SOURCES:
        load_default_sources()
