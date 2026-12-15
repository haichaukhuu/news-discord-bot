"""RSS news fetching: Vietnamese and world sources, deduplicated."""
from .dedupe import SeenStore, canonical_url, dedupe
from .fetcher import balance_regions, clear_cache, fetch_articles, parse_feed
from .models import Article, Source
from .sources import (
    SOURCES,
    TOPICS,
    VIETNAM_SOURCES,
    WORLD_SOURCES,
    ensure_sources,
    load_default_sources,
    set_sources,
    sources_from_feeds,
)

__all__ = [
    "Article",
    "SOURCES",
    "SeenStore",
    "Source",
    "VIETNAM_SOURCES",
    "WORLD_SOURCES",
    "canonical_url",
    "clear_cache",
    "dedupe",
    "fetch_articles",
    "parse_feed",
    "set_sources",
    "TOPICS",
    "ensure_sources",
    "load_default_sources",
    "sources_from_feeds",
    "balance_regions",
]
