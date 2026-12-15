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
from .sources import SOURCES, ensure_sources

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; NewsDiscordBot/1.0)"
CACHE_TTL = 300  # seconds; avoid re-downloading a feed on every /news

_cache: dict[str, tuple[float, list[Article]]] = {}
_TAG_RE = re.compile(r"<[^>]+>")
# Boilerplate that social feeds put in the summary instead of real text.
_SOCIAL_NOISE = re.compile(
    r"(submitted by\s+/u/\S+.*$)|(Article URL:.*$)", re.IGNORECASE | re.DOTALL
)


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


def parse_feed(
    source: Source, content: bytes | str, topic: str = "general"
) -> list[Article]:
    parsed = feedparser.parse(content)
    articles = []
    for e in parsed.entries:
        title = clean_text(e.get("title", ""), 500)
        url = e.get("link", "")
        if not title or not url:
            continue
        source_name = source.name
        publisher = (e.get("source") or {}).get("title", "").strip()
        if source.title_suffix and title.endswith(source.title_suffix):
            title = title[: -len(source.title_suffix)].rstrip()
        elif source.aggregator and publisher and title.endswith(" - " + publisher):
            title = title[: -len(publisher) - 3].rstrip()
        if source.aggregator and publisher:
            source_name = f"{publisher} (via {source.name})"
        summary = clean_text(e.get("summary", ""))
        if source.kind == "social":
            summary = _SOCIAL_NOISE.sub("", summary).strip()
        # Google News summaries just repeat the title (and publisher).
        if (source.title_suffix or source.aggregator) and summary.startswith(title):
            summary = ""
        tags = tuple(
            t.get("term", "").strip() for t in e.get("tags", []) if t.get("term")
        )
        articles.append(
            Article(
                title=title,
                url=url,
                source_id=source.id,
                source_name=source_name,
                published=_published(e),
                summary=summary,
                language=source.language,
                region=source.region,
                tags=tags,
                topic=topic,
                kind=source.kind,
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
    articles = parse_feed(source, body, source.topic_for(url))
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
    topics: list[str] | None = None,
    balance: bool = False,
) -> list[Article]:
    """Fetch articles from the given sources (all if None), newest first.

    ``topics`` keeps only feeds of those topics. ``balance`` alternates
    Vietnam and world articles so a limited list is roughly 50/50.
    Unknown source ids raise ValueError. A feed that fails is skipped
    (logged), so one broken site never breaks the command.
    """
    ensure_sources()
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
            if not topics or SOURCES[i].topic_for(url) in topics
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
    if balance:
        articles = balance_regions(articles)
    return articles[:limit] if limit else articles


def balance_regions(articles: list[Article]) -> list[Article]:
    """Interleave Vietnam and world articles, each kept newest first."""
    vn = [a for a in articles if a.region == "vietnam"]
    world = [a for a in articles if a.region != "vietnam"]
    out: list[Article] = []
    for i in range(max(len(vn), len(world))):
        out.extend(x[i] for x in (vn, world) if i < len(x))
    return out


def clear_cache() -> None:
    _cache.clear()
