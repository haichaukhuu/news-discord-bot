"""Background loop that sends each subscriber their daily digest, plus /digest to preview it.

Call ``setup(client)`` from ``setup_hook`` after ``newsbot.preferences.commands.setup``.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

import discord
from discord import app_commands
from discord.ext import tasks

from newsbot.preferences.store import PreferenceStore, Subscription
from .builder import LOOKBACK, build_embeds, select_articles
from .schedule import is_due, local_date

log = logging.getLogger(__name__)

FetchFn = Callable[..., Awaitable[list[Any]]]


async def _default_fetch(source_ids: list[str] | None = None, **kw) -> list[Any]:
    from newsbot.feeds import fetch_articles  # type: ignore

    return await fetch_articles(source_ids, **kw)


class DigestService:
    def __init__(self, client: discord.Client, store: PreferenceStore, fetch: FetchFn = _default_fetch):
        self.client = client
        self.store = store
        self.fetch = fetch
        self.loop = tasks.loop(minutes=1)(self._tick)
        self.loop.before_loop(self._before)

    async def _before(self) -> None:
        await self.client.wait_until_ready()

    async def _tick(self) -> None:
        now = datetime.now(timezone.utc)
        for sub in self.store.active_subscriptions():
            try:
                if is_due(now, sub.digest_time, sub.timezone, sub.last_sent_date):
                    await self.send(sub, now=now)
            except Exception:
                log.exception("Digest for user %s failed", sub.user_id)

    async def build(self, sub: Subscription, *, now: datetime | None = None) -> list[discord.Embed]:
        now = now or datetime.now(timezone.utc)
        kwargs: dict[str, Any] = {"since": now - LOOKBACK}
        if getattr(self.client, "http_session", None) is not None:
            kwargs["session"] = self.client.http_session
        config = getattr(self.client, "config", None)
        if getattr(config, "fetch_timeout", None):
            kwargs["timeout"] = config.fetch_timeout
        articles = await self.fetch(sub.sources or None, **kwargs)
        picked = select_articles(articles, sub, now=now)
        return build_embeds(picked, sub, title_date=local_date(now, sub.timezone))

    async def send(self, sub: Subscription, *, now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        embeds = await self.build(sub, now=now)
        if sub.delivery == "channel":
            channel = self.client.get_channel(sub.channel_id) or await self.client.fetch_channel(sub.channel_id)
            await channel.send(content=f"<@{sub.user_id}>", embeds=embeds,
                               allowed_mentions=discord.AllowedMentions(users=True))
        else:
            user = self.client.get_user(sub.user_id) or await self.client.fetch_user(sub.user_id)
            await user.send(embeds=embeds)
        # Mark sent even on an empty digest so it isn't retried every minute.
        self.store.mark_sent(sub.user_id, local_date(now, sub.timezone))
        log.info("Sent digest to user %s (%s)", sub.user_id, sub.delivery)


async def setup(client: discord.Client, store: PreferenceStore | None = None, fetch: FetchFn | None = None) -> DigestService:
    store = store or getattr(client, "prefs", None) or PreferenceStore()
    service = DigestService(client, store, fetch or _default_fetch)
    client.digest = service  # type: ignore[attr-defined]
    tree: app_commands.CommandTree = client.tree  # type: ignore[attr-defined]

    @tree.command(name="digest", description="Preview your news digest right now")
    async def digest(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            embeds = await service.build(store.get(interaction.user.id))
        except Exception:
            log.exception("Digest preview failed")
            await interaction.followup.send("Couldn't fetch news right now. Try again in a minute.", ephemeral=True)
            return
        await interaction.followup.send(embeds=embeds, ephemeral=True)

    service.loop.start()
    return service
