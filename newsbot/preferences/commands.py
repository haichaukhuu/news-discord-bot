"""Slash commands: /subscribe, /unsubscribe and the /topics group.

Works with a plain discord.Client that has a CommandTree at ``client.tree``.
Call ``setup(client)`` from the client's ``setup_hook`` before syncing the tree.
"""

from __future__ import annotations

import discord
from discord import app_commands

from .store import PreferenceStore
from .topics import TOPICS
from newsbot.digest.schedule import parse_time, validate_timezone

KIND_CHOICES = [
    app_commands.Choice(name="Topic", value="topic"),
    app_commands.Choice(name="Keyword", value="keyword"),
    app_commands.Choice(name="Source", value="source"),
]
LANGUAGE_CHOICES = [
    app_commands.Choice(name="Vietnamese and English", value="both"),
    app_commands.Choice(name="Vietnamese only", value="vi"),
    app_commands.Choice(name="English only", value="en"),
]
DELIVERY_CHOICES = [
    app_commands.Choice(name="Direct message", value="dm"),
    app_commands.Choice(name="A server channel", value="channel"),
]
COMMON_TIMEZONES = [
    "Asia/Ho_Chi_Minh", "Asia/Bangkok", "Asia/Singapore", "Asia/Tokyo", "Australia/Sydney",
    "Europe/London", "Europe/Berlin", "America/New_York", "America/Los_Angeles", "UTC",
]


def known_sources() -> dict[str, str]:
    """Source id -> display name, from the feeds package when it is available."""
    try:
        from newsbot.feeds import SOURCES  # type: ignore
    except Exception:
        return {}
    return {sid: getattr(src, "name", sid) for sid, src in SOURCES.items()}


def describe(sub) -> discord.Embed:
    embed = discord.Embed(title="Your news preferences", color=discord.Color.blurple())
    sources = known_sources()
    embed.add_field(
        name="Topics", value=", ".join(TOPICS.get(t, {}).get("label", t) for t in sub.topics) or "All", inline=False
    )
    embed.add_field(name="Keywords", value=", ".join(sub.keywords) or "None", inline=False)
    embed.add_field(name="Sources", value=", ".join(sources.get(s, s) for s in sub.sources) or "All", inline=False)
    lang = {"both": "Vietnamese and English", "vi": "Vietnamese", "en": "English"}[sub.language]
    embed.add_field(name="Language", value=lang, inline=True)
    vn = round(sub.vietnam_share * 100)
    embed.add_field(name="Balance", value=f"{vn}% Vietnam / {100 - vn}% world", inline=True)
    if sub.enabled:
        where = "DM" if sub.delivery == "dm" else f"<#{sub.channel_id}>"
        digest = f"Daily at {sub.digest_time} ({sub.timezone}) to {where}, up to {sub.max_articles} articles"
    else:
        digest = "Off. Turn it on with /subscribe"
    embed.add_field(name="Daily digest", value=digest, inline=False)
    return embed


async def setup(client: discord.Client, store: PreferenceStore | None = None) -> PreferenceStore:
    """Register the commands on ``client.tree``. Returns the store (also set as ``client.prefs``)."""
    store = store or getattr(client, "prefs", None) or PreferenceStore()
    client.prefs = store  # type: ignore[attr-defined]
    tree: app_commands.CommandTree = client.tree  # type: ignore[attr-defined]

    @tree.command(name="subscribe", description="Get a daily news digest by DM or in a channel")
    @app_commands.describe(
        time="Delivery time, 24-hour, e.g. 07:30",
        deliver_to="Where the digest goes",
        channel="The channel to post in (when delivering to a channel; defaults to this one)",
        language="Article languages to include",
        timezone="IANA timezone, e.g. Asia/Ho_Chi_Minh",
        max_articles="How many articles per digest (3 to 25)",
    )
    @app_commands.choices(deliver_to=DELIVERY_CHOICES, language=LANGUAGE_CHOICES)
    async def subscribe(
        interaction: discord.Interaction,
        time: str = "07:00",
        deliver_to: app_commands.Choice[str] | None = None,
        channel: discord.TextChannel | None = None,
        language: app_commands.Choice[str] | None = None,
        timezone: str | None = None,
        max_articles: app_commands.Range[int, 3, 25] = 10,
    ):
        current = store.get(interaction.user.id)
        try:
            digest_time = parse_time(time)
            tz = validate_timezone(timezone or current.timezone)
        except ValueError as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return

        delivery = deliver_to.value if deliver_to else ("channel" if channel else "dm")
        channel_id = guild_id = None
        if delivery == "channel":
            target = channel or interaction.channel
            if not isinstance(target, discord.TextChannel) or interaction.guild is None:
                await interaction.response.send_message(
                    "Pick a server text channel, or choose Direct message.", ephemeral=True
                )
                return
            perms = target.permissions_for(interaction.guild.me)
            if not (perms.send_messages and perms.embed_links):
                await interaction.response.send_message(
                    f"I can't post embeds in {target.mention}. Give me Send Messages and Embed Links there.",
                    ephemeral=True,
                )
                return
            channel_id, guild_id = target.id, interaction.guild.id

        sub = store.subscribe(
            interaction.user.id,
            digest_time=digest_time,
            timezone=tz,
            language=language.value if language else current.language,
            delivery=delivery,
            channel_id=channel_id,
            guild_id=guild_id,
            max_articles=max_articles,
        )
        await interaction.response.send_message(
            "Subscribed. Use `/topics add` to choose what you see, and `/digest` to preview it now.",
            embed=describe(sub),
            ephemeral=True,
        )

    @subscribe.autocomplete("timezone")
    async def tz_autocomplete(interaction: discord.Interaction, current: str):
        cur = current.lower()
        return [app_commands.Choice(name=z, value=z) for z in COMMON_TIMEZONES if cur in z.lower()][:25]

    @tree.command(name="unsubscribe", description="Stop your daily news digest (keeps your topics)")
    async def unsubscribe(interaction: discord.Interaction):
        stopped = store.unsubscribe(interaction.user.id)
        msg = "Your daily digest is off. Your topics are kept for next time." if stopped else "You had no active digest."
        await interaction.response.send_message(msg, ephemeral=True)

    topics = app_commands.Group(name="topics", description="Choose the topics, keywords and sources you follow")

    @topics.command(name="show", description="Show your news preferences")
    async def show(interaction: discord.Interaction):
        await interaction.response.send_message(embed=describe(store.get(interaction.user.id)), ephemeral=True)

    @topics.command(name="add", description="Follow a topic, keyword or source")
    @app_commands.describe(kind="What to add", value="Topic name, keyword (any language) or source")
    @app_commands.choices(kind=KIND_CHOICES)
    async def add(interaction: discord.Interaction, kind: app_commands.Choice[str], value: str):
        err = _validate(kind.value, value)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        added = store.add_item(interaction.user.id, kind.value, value)
        msg = f"Added {kind.name.lower()} **{value.strip()}**." if added else f"You already follow **{value.strip()}**."
        await interaction.response.send_message(msg, embed=describe(store.get(interaction.user.id)), ephemeral=True)

    @topics.command(name="remove", description="Stop following a topic, keyword or source")
    @app_commands.choices(kind=KIND_CHOICES)
    async def remove(interaction: discord.Interaction, kind: app_commands.Choice[str], value: str):
        removed = store.remove_item(interaction.user.id, kind.value, value)
        msg = f"Removed **{value.strip()}**." if removed else f"You weren't following **{value.strip()}**."
        await interaction.response.send_message(msg, embed=describe(store.get(interaction.user.id)), ephemeral=True)

    @topics.command(name="clear", description="Remove all topics, keywords and sources (or one kind)")
    @app_commands.choices(kind=KIND_CHOICES)
    async def clear(interaction: discord.Interaction, kind: app_commands.Choice[str] | None = None):
        n = store.clear_items(interaction.user.id, kind.value if kind else None)
        await interaction.response.send_message(f"Cleared {n} item(s). You'll now get all news.", ephemeral=True)

    @topics.command(name="language", description="Choose which article languages you get")
    @app_commands.choices(language=LANGUAGE_CHOICES)
    async def language_cmd(interaction: discord.Interaction, language: app_commands.Choice[str]):
        store.set_language(interaction.user.id, language.value)
        await interaction.response.send_message(f"Language set to {language.name}.", ephemeral=True)

    @topics.command(name="balance", description="Set how much of your digest is Vietnam news vs world news")
    @app_commands.describe(vietnam_percent="Percent of articles from Vietnam (the rest are world news). Default 50")
    async def balance(interaction: discord.Interaction, vietnam_percent: app_commands.Range[int, 0, 100]):
        store.set_vietnam_share(interaction.user.id, vietnam_percent / 100)
        await interaction.response.send_message(
            f"Digest balance set to {vietnam_percent}% Vietnam / {100 - vietnam_percent}% world.", ephemeral=True
        )

    @add.autocomplete("value")
    @remove.autocomplete("value")
    async def value_autocomplete(interaction: discord.Interaction, current: str):
        kind = getattr(interaction.namespace, "kind", None)
        cur = current.lower()
        if interaction.command and interaction.command.name == "remove":
            sub = store.get(interaction.user.id)
            options = {v: v for v in (sub.topics + sub.keywords + sub.sources if not kind else getattr(sub, kind + "s"))}
        elif kind == "topic":
            options = {k: v["label"] for k, v in TOPICS.items()}
        elif kind == "source":
            options = known_sources()
        else:
            return []
        return [
            app_commands.Choice(name=label, value=key)
            for key, label in options.items()
            if cur in key.lower() or cur in label.lower()
        ][:25]

    tree.add_command(topics)
    return store


def _validate(kind: str, value: str) -> str | None:
    v = value.strip().lower()
    if not v:
        return "Give a value to add."
    if len(v) > 60:
        return "Keep it under 60 characters."
    if kind == "topic" and v not in TOPICS:
        return "Unknown topic. Choose one of: " + ", ".join(TOPICS)
    if kind == "source":
        sources = known_sources()
        if sources and v not in sources:
            return "Unknown source. Choose one of: " + ", ".join(sources)
    return None
