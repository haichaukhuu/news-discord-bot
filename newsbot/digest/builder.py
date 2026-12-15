"""Pick and rank articles for one user, and render them as Discord embeds.

Works on any article object with the fields of newsbot.feeds.Article:
title, url, source_id, source_name, published, summary, language, region, tags.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from newsbot.preferences.store import Subscription
from newsbot.preferences.topics import TOPICS

LOOKBACK = timedelta(hours=24)


def _text(article: Any) -> str:
    return f"{getattr(article, 'title', '')} {getattr(article, 'summary', '') or ''}".lower()


def _matches_topic(article: Any, topic: str) -> bool:
    tags = {t.lower() for t in (getattr(article, "tags", None) or ())}
    if topic in tags or getattr(article, "region", None) == topic:
        return True
    text = _text(article)
    terms = TOPICS.get(topic, {}).get("terms", [topic])
    return any(_contains_word(text, term) for term in terms)


def _contains_word(text: str, term: str) -> bool:
    """Substring match with word boundaries, so 'ai' doesn't match 'said'."""
    start = 0
    while (i := text.find(term, start)) != -1:
        before = text[i - 1] if i > 0 else " "
        after_i = i + len(term)
        after = text[after_i] if after_i < len(text) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        start = i + 1
    return False


def score(article: Any, sub: Subscription) -> float | None:
    """Return a relevance score, or None if the article should be left out."""
    lang = getattr(article, "language", None)
    if sub.language != "both" and lang and lang != sub.language:
        return None
    if sub.sources and getattr(article, "source_id", None) not in sub.sources:
        return None

    text = _text(article)
    keyword_hits = sum(1 for k in sub.keywords if _contains_word(text, k))
    topic_hits = sum(1 for t in sub.topics if _matches_topic(article, t))
    if (sub.keywords or sub.topics) and not (keyword_hits or topic_hits):
        return None
    return keyword_hits * 3 + topic_hits


def select_articles(
    articles: Iterable[Any], sub: Subscription, *, now: datetime | None = None, lookback: timedelta = LOOKBACK
) -> list[Any]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - lookback
    scored = []
    for a in articles:
        published = getattr(a, "published", None)
        if published is not None and published < cutoff:
            continue
        s = score(a, sub)
        if s is not None:
            ts = published.timestamp() if published else 0.0
            scored.append((s, ts, a))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [a for _, _, a in scored[: sub.max_articles]]


def build_embeds(articles: list[Any], sub: Subscription, *, title_date: str) -> list["discord.Embed"]:
    import discord

    if not articles:
        return [
            discord.Embed(
                title=f"Your news digest · {title_date}",
                description="No new articles matched your preferences in the last 24 hours. Try `/topics add` with broader topics.",
                color=discord.Color.light_grey(),
            )
        ]
    embed = discord.Embed(title=f"Your news digest · {title_date}", color=discord.Color.blurple())
    for a in articles[:25]:  # Discord allows 25 fields per embed
        summary = (getattr(a, "summary", "") or "").strip()
        if len(summary) > 180:
            summary = summary[:177].rstrip() + "..."
        source = getattr(a, "source_name", None) or getattr(a, "source_id", "")
        value = f"{summary}\n[{source}]({a.url})" if summary else f"[{source}]({a.url})"
        embed.add_field(name=a.title[:256], value=value[:1024], inline=False)
    footer = []
    if sub.topics:
        footer.append("Topics: " + ", ".join(sub.topics))
    if sub.keywords:
        footer.append("Keywords: " + ", ".join(sub.keywords))
    if footer:
        embed.set_footer(text=" · ".join(footer)[:2048])
    return [embed]
