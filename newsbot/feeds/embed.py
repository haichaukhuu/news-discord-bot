"""Turn articles into a Discord embed for /news.

Each item reads: headline, then a short summary, then the source as a link.
"""
from __future__ import annotations

from typing import Sequence

import discord

from .models import Article

REGION_FLAGS = {"vietnam": "🇻🇳", "world": "🌍"}
SUMMARY_LEN = 220
MAX_FIELDS = 25  # Discord limit
MAX_TOTAL = 5800  # Discord caps an embed at 6000 characters


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"


def article_field(a: Article) -> tuple[str, str]:
    flag = REGION_FLAGS.get(a.region, "")
    name = _shorten(f"{flag} {a.title}".strip(), 256)
    when = f" · <t:{int(a.published.timestamp())}:R>" if a.published else ""
    source = a.source_name.replace("[", "(").replace("]", ")")
    link = f"🔗 [{source}]({a.url}){when}"
    parts = [_shorten(a.summary, SUMMARY_LEN)] if a.summary else []
    parts.append(link)
    return name, "\n".join(parts)[:1024]


def build_news_embed(
    articles: Sequence[Article], *, title: str = "Latest news"
) -> discord.Embed:
    embed = discord.Embed(title=title, colour=discord.Colour.blurple())
    if not articles:
        embed.description = "No articles found right now. Try again in a bit."
        return embed
    total = len(title)
    for a in articles[:MAX_FIELDS]:
        name, value = article_field(a)
        if total + len(name) + len(value) > MAX_TOTAL:
            break
        total += len(name) + len(value)
        embed.add_field(name=name, value=value, inline=False)
    return embed
