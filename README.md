# NewsBot

A Discord bot that posts the latest news from Vietnam and around the world.

## Commands

- `/news [region] [count]`: latest headlines, newest first. `region` is Vietnam, World or Vietnam + World; `count` is 1 to 10.

## Setup

1. Create an application and bot at https://discord.com/developers/applications, copy the bot token.
2. Invite the bot with the `bot` and `applications.commands` scopes.
3. Install and configure:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # then put your token in DISCORD_TOKEN
   ```

4. Run it:

   ```bash
   python -m newsbot
   ```

Set `DISCORD_GUILD_ID` to your server's ID while testing so `/news` shows up instantly; global commands can take up to an hour to appear.

## Configuration

`config.toml` holds the news sources and defaults. Out of the box: VnExpress, Tuổi Trẻ, VietNamNet, Reuters, BBC News and AP News. Add a source with a `[[feeds]]` block (`id`, `name`, `url`, `region` = `vietnam` or `world`, optional `language` and `title_suffix`). Reuters and AP no longer publish RSS, so they come through Google News search feeds limited to their sites. The same story from several feeds (same link or same headline) is shown once, and each feed is cached for 5 minutes.

The fetching code lives in `newsbot/feeds/` (`fetch_articles`, `SOURCES`, `SeenStore` for remembering what was already sent). The token always comes from the `DISCORD_TOKEN` environment variable (or `.env`), never the config file.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Requires Python 3.11+.
