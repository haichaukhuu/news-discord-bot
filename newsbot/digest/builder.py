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

# Popular stories outside the user's topics: how many may appear per digest,
# and how much a trending story is boosted.
MAX_OFF_TOPIC_TRENDING = 2
TRENDING_BONUS = 0.75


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


def _title_tokens(article: Any) -> frozenset[str]:
    words = "".join(c if c.isalnum() else " " for c in getattr(article, "title", "").lower()).split()
    return frozenset(w for w in words if len(w) > 2)


def trending_ids(articles: list[Any], min_sources: int = 2, similarity: float = 0.4) -> set[int]:
    """ids of articles that look popular: the same story from at least ``min_sources``
    different sources (similar headlines), a social post (Reddit, Hacker News), which
    those sites already rank by popularity, or one the feeds module tags "trending"."""
    toks = [_title_tokens(a) for a in articles]
    out: set[int] = set()
    for i, a in enumerate(articles):
        if getattr(a, "kind", None) == "social" or getattr(a, "topic", None) == "trending":
            out.add(id(a))
            continue
        sources = {getattr(a, "source_id", None)}
        for j, b in enumerate(articles):
            if i == j or not toks[i] or not toks[j]:
                continue
            if len(toks[i] & toks[j]) / len(toks[i] | toks[j]) >= similarity:
                sources.add(getattr(b, "source_id", None))
        if len(sources) >= min_sources:
            out.add(id(a))
    return out


def score(article: Any, sub: Subscription, *, trending: bool = False) -> float | None:
    """Return a relevance score, or None if the article should be left out."""
    s = _score(article, sub)
    if s is None:
        return None
    on_topic, value = s
    if trending:
        return value + TRENDING_BONUS
    if not on_topic and value == 0 and (sub.keywords or sub.topics):
        return None
    return value


def _score(article: Any, sub: Subscription) -> tuple[bool, float] | None:
    """(matched a keyword or specific topic, score), or None if filtered out by language/source."""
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
    # "General news" lets any article in, at a lower weight than a topic match.
    return bool(keyword_hits or topic_hits), keyword_hits * 3 + topic_hits + (0.5 if general else 0)


def select_articles(
    articles: Iterable[Any], sub: Subscription, *, now: datetime | None = None, lookback: timedelta = LOOKBACK
) -> list[Any]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - lookback
    recent = [a for a in articles if getattr(a, "published", None) is None or a.published >= cutoff]
    hot = trending_ids(recent)
    scored = []
    off_topic_trending = 0
    candidates = []
    for a in recent:
        base = _score(a, sub)
        if base is None:
            continue
        on_topic, _ = base
        ts = a.published.timestamp() if getattr(a, "published", None) else 0.0
        candidates.append((score(a, sub, trending=id(a) in hot), score(a, sub), on_topic, ts, a))
    # Rank with the trending boost, but let only a few off-topic trending stories keep it.
    candidates.sort(key=lambda c: (c[0] if c[0] is not None else -1, c[3]), reverse=True)
    for boosted, plain, on_topic, ts, a in candidates:
        s = boosted
        if id(a) in hot and not on_topic:
            off_topic_trending += 1
            if off_topic_trending > MAX_OFF_TOPIC_TRENDING:
                s = plain
        if s is not None:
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
