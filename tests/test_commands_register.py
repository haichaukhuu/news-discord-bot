import asyncio

import discord
from discord import app_commands

from newsbot.digest import service
from newsbot.preferences import commands
from newsbot.preferences.store import PreferenceStore


def test_commands_register_on_plain_client():
    async def run():
        client = discord.Client(intents=discord.Intents.default())
        client.tree = app_commands.CommandTree(client)
        store = await commands.setup(client, PreferenceStore(":memory:"))

        async def fake_fetch(*a, **k):
            return []

        svc = await service.setup(client, store, fake_fetch)
        svc.loop.cancel()
        names = {c.name for c in client.tree.get_commands()}
        assert {"subscribe", "unsubscribe", "topics", "digest"} <= names
        topics = client.tree.get_command("topics")
        assert {c.name for c in topics.commands} == {"show", "add", "remove", "clear", "language", "balance"}
        await client.close()

    asyncio.run(run())
