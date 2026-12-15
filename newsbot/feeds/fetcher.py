"""Fetch and parse RSS feeds concurrently."""
from __future__ import annotations

import asyncio
import calendar
import html
import logging
import re
import time
from datetime import datetime, timezone

import aiohttp
import feedparser

from .dedupe import dedupe
from .models import Article, Source
from .sources import SOURCES

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; NewsDiscordBot/1.0)"
CACHE_TTL = 300  # seconds; avoid re-downloading a feed on every /news

_cache: dict[str, tuple[float, list[Article]]] = {}
_TAG_RE = re.compile(r"<[^>]+>")


def clean_text(value: str, max_len: int = 300) -> str:
    text = html.unescape(_TAG_RE.sub(" ", value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return text


def _published(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        st = entry.get(key)
        if st:
            return datetime.fromtimestamp(calendar.timegm(st), tz=timezone.utc)
    return None


def parse_feed(source: Source, content: bytes | str) -> list[Article]:
    parsed = feedparser.parse(content)
    articles = []
    for e in parsed.entries:
        title = clean_text(e.get("title", ""), 500)
        url = e.get("link", "")
        if not title or not url:
            continue
        if source.title_suffix and title.endswith(source.title_suffix):
            title = title[: -len(source.title_suffix)].rstrip()
        summary = clean_text(e.get("summary", ""))
        # Google News summaries just repeat the title as a link.
        if source.title_suffix and summary.startswith(title):
            summary = ""
        tags = tuple(
            t.get("term", "").strip() for t in e.get("tags", []) if t.get("term")
        )
        articles.append(
            Article(
                title=title,
                url=url,
                source_id=source.id,
                source_name=source.name,
                published=_published(e),
                summary=summary,
                language=source.language,
                region=source.region,
                tags=tags,
            )
        )
    return articles


async def _fetch_one(
    session: aiohttp.ClientSession,
    source: Source,
    url: str,
    timeout: aiohttp.ClientTimeout,
) -> list[Article]:
    now = time.monotonic()
    cached = _cache.get(url)
    if cached and now - cached[0] < CACHE_TTL:
        return cached[1]
    try:
        async with session.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=timeout
        ) as resp:
            resp.raise_for_status()
            body = await resp.read()
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        log.warning("Feed %s (%s) failed: %s", source.id, url, exc)
        return cached[1] if cached else []
    articles = parse_feed(source, body)
    if not articles:
        log.warning("Feed %s (%s) returned no items", source.id, url)
    _cache[url] = (now, articles)
    return articles


async def fetch_articles(
    source_ids: list[str] | None = None,
    *,
    limit: int | None = None,
    since: datetime | None = None,
    session: aiohttp.ClientSession | None = None,
    timeout: float = 15.0,
) -> list[Article]:
    """Fetch articles from the given sources (all if None), newest first.

    Unknown source ids raise ValueError. A feed that fails is skipped
    (logged), so one broken site never breaks the command.
    """
    ids = list(SOURCES) if not source_ids else list(dict.fromkeys(source_ids))
    unknown = [i for i in ids if i not in SOURCES]
    if unknown:
        raise ValueError(f"Unknown source id(s): {', '.join(unknown)}")

    client_timeout = aiohttp.ClientTimeout(total=timeout)
    own = session is None
    if own:
        session = aiohttp.ClientSession()
    try:
        jobs = [
            _fetch_one(session, SOURCES[i], url, client_timeout)
            for i in ids
            for url in SOURCES[i].feeds
        ]
        results = await asyncio.gather(*jobs)
    finally:
        if own:
            await session.close()

    articles = [a for batch in results for a in batch]
    if since is not None:
        articles = [a for a in articles if a.published and a.published >= since]
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    articles.sort(key=lambda a: a.published or epoch, reverse=True)
    articles = dedupe(articles)
    return articles[:limit] if limit else articles


def clear_cache() -> None:
    _cache.clear()
