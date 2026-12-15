"""Discord client and the /news slash command."""

from __future__ import annotations

import logging

import aiohttp
import discord
from discord import app_commands

from . import feeds
from .config import Config, Feed
from .feeds.embed import build_news_embed
from .feeds.fetcher import USER_AGENT

log = logging.getLogger(__name__)

REGION_LABELS = {"vietnam": "Vietnam", "world": "World", "all": "Vietnam + World"}


def sources_from_config(config_feeds: tuple[Feed, ...]) -> list[feeds.Source]:
    return [
        feeds.Source(
            id=f.id,
            name=f.name,
            feeds=(f.url,),
            language=f.language,
            region=f.region,
            title_suffix=f.title_suffix,
        )
        for f in config_feeds
    ]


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
        feeds.set_sources(sources_from_config(config.feeds))
        self._register_commands()

    def _register_commands(self) -> None:
        cfg = self.config

        @self.tree.command(name="news", description="Show the latest headlines")
        @app_commands.describe(
            region="Vietnam, world, or both",
            count="How many headlines (1-10)",
        )
        @app_commands.choices(
            region=[app_commands.Choice(name=label, value=key) for key, label in REGION_LABELS.items()]
        )
        async def news(
            interaction: discord.Interaction,
            region: app_commands.Choice[str] | None = None,
            count: app_commands.Range[int, 1, 10] | None = None,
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
                )
                if ids
                else []
            )
            if not articles:
                await interaction.followup.send("Couldn't fetch any headlines right now. Try again in a bit.")
                return
            await interaction.followup.send(embed=build_news_embed(articles, title=f"Latest news: {REGION_LABELS[chosen]}"))

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession(headers={"User-Agent": USER_AGENT})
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
        await super().close()

    async def on_ready(self) -> None:
        log.info("Logged in as %s (id %s)", self.user, self.user.id if self.user else "?")
