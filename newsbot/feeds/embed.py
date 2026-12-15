"""Turn articles into a Discord embed for /news."""
from __future__ import annotations

from typing import Sequence

import discord

from .models import Article

_REGION_TITLES = {"vietnam": "🇻🇳 Vietnam", "world": "🌍 World"}


def _line(a: Article) -> str:
    when = f" · <t:{int(a.published.timestamp())}:R>" if a.published else ""
    title = a.title.replace("[", "(").replace("]", ")")
    return f"• [{title}]({a.url})\n  *{a.source_name}*{when}"


def build_news_embed(
    articles: Sequence[Article], *, title: str = "Latest news"
) -> discord.Embed:
    embed = discord.Embed(title=title, colour=discord.Colour.blurple())
    if not articles:
        embed.description = "No articles found right now. Try again in a bit."
        return embed
    for region in ("vietnam", "world"):
        lines = [_line(a) for a in articles if a.region == region]
        if not lines:
            continue
        # Embed field values are capped at 1024 characters.
        value = ""
        for ln in lines:
            if len(value) + len(ln) + 1 > 1024:
                break
            value += ("\n" if value else "") + ln
        embed.add_field(name=_REGION_TITLES[region], value=value, inline=False)
    return embed
