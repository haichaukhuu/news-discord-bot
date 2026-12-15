"""Discord client and the /news slash command."""

from __future__ import annotations

import logging

import aiohttp
import discord
from discord import app_commands

from . import feeds
from .config import TOPICS, Config
from .feeds.embed import build_news_embed
from .feeds.fetcher import USER_AGENT
from .digest import service as digest_service
from .preferences import commands as preference_commands

log = logging.getLogger(__name__)

REGION_LABELS = {"vietnam": "Vietnam", "world": "World", "all": "Vietnam + World"}
TOPIC_LABELS = {
    "general": "General",
    "tech": "Tech",
    "ai": "AI",
    "business": "Business",
    "finance": "Finance",
    "economy": "Economy",
    "jobs": "Job market",
    "education": "Education",
    "trending": "Trending",
}
assert set(TOPIC_LABELS) == set(TOPICS)


def news_title(region: str, topic: str | None) -> str:
    label = REGION_LABELS[region]
    return f"Latest news: {label}" + (f" · {TOPIC_LABELS[topic]}" if topic else "")


def source_ids_for(region: str) -> list[str]:
    if region == "vietnam":
        return list(feeds.VIETNAM_SOURCES)
    if region == "world":
        return list(feeds.WORLD_SOURCES)
    return list(feeds.SOURCES)


class NewsBot(discord.Client):
    def __init__(self, config: Config) -> None:
        super().__init__(intents=discord.Intents.default())
        self.config = config
        self.tree = app_commands.CommandTree(self)
        self.http_session: aiohttp.ClientSession | None = None
        feeds.set_sources(feeds.sources_from_feeds(config.feeds))
        self._register_commands()

    def _register_commands(self) -> None:
        cfg = self.config

        @self.tree.command(name="news", description="Show the latest headlines")
        @app_commands.describe(
            region="Vietnam, world, or both",
            count="How many headlines (1-10)",
            topic="Only one topic (default: all topics)",
        )
        @app_commands.choices(
            region=[app_commands.Choice(name=label, value=key) for key, label in REGION_LABELS.items()],
            topic=[app_commands.Choice(name=label, value=key) for key, label in TOPIC_LABELS.items()],
        )
        async def news(
            interaction: discord.Interaction,
            region: app_commands.Choice[str] | None = None,
            count: app_commands.Range[int, 1, 10] | None = None,
            topic: app_commands.Choice[str] | None = None,
        ) -> None:
            chosen = region.value if region else cfg.default_region
            await interaction.response.defer(thinking=True)
            ids = source_ids_for(chosen)
            articles = (
                await feeds.fetch_articles(
                    ids,
                    limit=count or cfg.default_count,
                    timeout=cfg.fetch_timeout,
                    session=self.http_session,
                    topics=[topic.value] if topic else None,
                    balance=chosen == "all",
                )
                if ids
                else []
            )
            if not articles:
                await interaction.followup.send("Couldn't fetch any headlines right now. Try again in a bit.")
                return
            await interaction.followup.send(embed=build_news_embed(articles, title=news_title(chosen, topic.value if topic else None)))

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession(headers={"User-Agent": USER_AGENT})
        await preference_commands.setup(self)
        await digest_service.setup(self)
        if self.config.guild_id:
            guild = discord.Object(id=self.config.guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %d command(s) to guild %s", len(synced), self.config.guild_id)
        else:
            synced = await self.tree.sync()
            log.info("Synced %d global command(s)", len(synced))

    async def close(self) -> None:
        if self.http_session:
            await self.http_session.close()
        if getattr(self, "prefs", None):
            self.prefs.close()
        await super().close()

    async def on_ready(self) -> None:
        log.info("Logged in as %s (id %s)", self.user, self.user.id if self.user else "?")
