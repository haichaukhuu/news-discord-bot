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


# Topic names the feeds module uses that differ from ours.
FEED_TOPIC_ALIASES = {"tech": "technology"}


def _matches_topic(article: Any, topic: str) -> bool:
    if TOPICS.get(topic, {}).get("match_all"):
        return True
    feed_topic = getattr(article, "topic", None)
    if feed_topic and FEED_TOPIC_ALIASES.get(feed_topic, feed_topic) == topic:
        return True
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
    specific = [t for t in sub.topics if not TOPICS.get(t, {}).get("match_all")]
    topic_hits = sum(1 for t in specific if _matches_topic(article, t))
    general = len(specific) != len(sub.topics)
    if (sub.keywords or sub.topics) and not (keyword_hits or topic_hits or general):
        return None
    # "General news" lets any article in, at a lower weight than a topic match.
    return keyword_hits * 3 + topic_hits + (0.5 if general else 0)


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
    ranked = [a for _, _, a in scored]
    return _balance(ranked, sub.max_articles, sub.vietnam_share)


def _balance(ranked: list[Any], n: int, vietnam_share: float) -> list[Any]:
    """Take about ``vietnam_share`` of ``n`` from Vietnamese news and the rest from
    world news, keeping rank order within each. If one side runs short, the other fills in."""
    vn = [a for a in ranked if getattr(a, "region", None) == "vietnam"]
    world = [a for a in ranked if getattr(a, "region", None) != "vietnam"]
    want_vn = round(n * vietnam_share)
    take_vn = min(len(vn), max(want_vn, n - len(world)))
    take_world = min(len(world), n - take_vn)
    chosen = set(map(id, vn[:take_vn] + world[:take_world]))
    return [a for a in ranked if id(a) in chosen]


def format_item_body(article: Any, summary_limit: int = 280) -> str:
    """Summary, then a line naming the source with the link: headline goes in the field name."""
    summary = " ".join((getattr(article, "summary", "") or "").split())
    if len(summary) > summary_limit:
        summary = summary[: summary_limit - 3].rstrip() + "..."
    source = getattr(article, "source_name", None) or getattr(article, "source_id", None) or "Unknown source"
    flag = "🇻🇳" if getattr(article, "region", None) == "vietnam" else "🌍"
    when = ""
    published = getattr(article, "published", None)
    if published is not None:
        when = f" · <t:{int(published.timestamp())}:R>"
    ref = f"{flag} Source: **{source}**{when} · [Read more]({article.url})"
    body = f"{summary}\n{ref}" if summary else ref
    return body[:1024]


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
    # Discord caps an embed at 25 fields and 6000 characters, so long digests span several embeds.
    embeds: list[discord.Embed] = []
    embed = discord.Embed(title=f"Your news digest · {title_date}", color=discord.Color.blurple())
    size = len(embed.title)
    for a in articles:
        name, value = a.title[:256], format_item_body(a)
        if len(embed.fields) == 25 or size + len(name) + len(value) > 5500:
            embeds.append(embed)
            embed = discord.Embed(color=discord.Color.blurple())
            size = 0
        embed.add_field(name=name, value=value, inline=False)
        size += len(name) + len(value)
    vn = sum(1 for a in articles if getattr(a, "region", None) == "vietnam")
    footer = [f"{vn} Vietnam · {len(articles) - vn} world"]
    if sub.topics:
        footer.append("Topics: " + ", ".join(TOPICS.get(t, {}).get("label", t) for t in sub.topics))
    if sub.keywords:
        footer.append("Keywords: " + ", ".join(sub.keywords))
    embed.set_footer(text=" · ".join(footer)[:2048])
    embeds.append(embed)
    return embeds[:10]  # at most 10 embeds per message
