"""Fetch and merge headlines from RSS/Atom feeds."""

from __future__ import annotations

import asyncio
import calendar
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import aiohttp
import feedparser

from .config import Feed

log = logging.getLogger(__name__)

USER_AGENT = "NewsBot/0.1 (+https://github.com/haichaukhuu/news-discord-bot)"


@dataclass(frozen=True)
class Article:
    title: str
    link: str
    source: str
    region: str
    published: datetime | None
    summary: str = ""


def parse_feed(content: bytes | str, feed: Feed) -> list[Article]:
    parsed = feedparser.parse(content)
    articles = []
    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        published = (
            datetime.fromtimestamp(calendar.timegm(stamp), tz=timezone.utc) if stamp else None
        )
        articles.append(
            Article(
                title=title,
                link=link,
                source=feed.name,
                region=feed.region,
                published=published,
                summary=_plain(entry.get("summary", "")),
            )
        )
    return articles


def _plain(html: str, limit: int = 200) -> str:
    """Rough HTML strip for short previews."""
    import re

    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


async def fetch_feed(session: aiohttp.ClientSession, feed: Feed, timeout: float) -> list[Article]:
    try:
        async with session.get(feed.url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            resp.raise_for_status()
            body = await resp.read()
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        log.warning("Failed to fetch %s (%s): %s", feed.name, feed.url, exc)
        return []
    return parse_feed(body, feed)


def merge(article_lists: list[list[Article]], count: int) -> list[Article]:
    """Newest first, de-duplicated by link, undated items last."""
    seen: set[str] = set()
    merged: list[Article] = []
    for article in (a for lst in article_lists for a in lst):
        if article.link in seen:
            continue
        seen.add(article.link)
        merged.append(article)
    floor = datetime.min.replace(tzinfo=timezone.utc)
    merged.sort(key=lambda a: a.published or floor, reverse=True)
    return merged[:count]


async def get_headlines(
    feeds: tuple[Feed, ...] | list[Feed],
    region: str,
    count: int,
    timeout: float = 10.0,
    session: aiohttp.ClientSession | None = None,
) -> list[Article]:
    selected = [f for f in feeds if region == "all" or f.region == region]
    if not selected:
        return []
    own_session = session is None
    session = session or aiohttp.ClientSession(headers={"User-Agent": USER_AGENT})
    try:
        results = await asyncio.gather(*(fetch_feed(session, f, timeout) for f in selected))
    finally:
        if own_session:
            await session.close()
    return merge(list(results), count)
