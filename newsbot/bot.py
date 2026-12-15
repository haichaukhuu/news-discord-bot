"""Discord client and the /news slash command."""

from __future__ import annotations

import logging

import aiohttp
import discord
from discord import app_commands

from .config import Config
from .digest import service as digest_service
from .preferences import commands as preference_commands
from .news import USER_AGENT, Article, get_headlines

log = logging.getLogger(__name__)

REGION_LABELS = {"vietnam": "Vietnam", "world": "World", "all": "Vietnam + World"}


def build_embed(articles: list[Article], region: str) -> discord.Embed:
    embed = discord.Embed(
        title=f"Latest news: {REGION_LABELS[region]}",
        colour=discord.Colour.dark_red() if region == "vietnam" else discord.Colour.blurple(),
    )
    for article in articles:
        when = f" · <t:{int(article.published.timestamp())}:R>" if article.published else ""
        value = f"[{article.source}]({article.link}){when}"
        if article.summary:
            value = f"{article.summary}\n{value}"
        embed.add_field(name=article.title[:256], value=value[:1024], inline=False)
    return embed


class NewsBot(discord.Client):
    def __init__(self, config: Config) -> None:
        super().__init__(intents=discord.Intents.default())
        self.config = config
        self.tree = app_commands.CommandTree(self)
        self.http_session: aiohttp.ClientSession | None = None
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
            articles = await get_headlines(
                cfg.feeds,
                chosen,
                count or cfg.default_count,
                timeout=cfg.fetch_timeout,
                session=self.http_session,
            )
            if not articles:
                await interaction.followup.send("Couldn't fetch any headlines right now. Try again in a bit.")
                return
            await interaction.followup.send(embed=build_embed(articles, chosen))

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
