"""RSS news fetching: Vietnamese and world sources, deduplicated."""
from .dedupe import SeenStore, canonical_url, dedupe
from .fetcher import clear_cache, fetch_articles, parse_feed
from .models import Article, Source
from .sources import SOURCES, VIETNAM_SOURCES, WORLD_SOURCES, set_sources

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
]
