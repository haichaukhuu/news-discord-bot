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

`config.toml` holds the news sources and defaults. Add a source with a `[[feeds]]` block (`name`, `url`, `region` = `vietnam` or `world`). The token always comes from the `DISCORD_TOKEN` environment variable (or `.env`), never the config file.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Requires Python 3.11+.

## Preferences and daily digest

| Command | What it does |
|---|---|
| `/subscribe [time] [deliver_to] [channel] [language] [timezone] [max_articles]` | Turn on a daily digest by DM or in a channel. Defaults: 07:00, DM, Asia/Ho_Chi_Minh, 10 articles. |
| `/unsubscribe` | Turn the digest off (keeps your topics). |
| `/topics show` | Show your preferences. |
| `/topics add kind:<topic\|keyword\|source> value:<...>` | Follow a built-in topic (vietnam, world, politics, business, technology, science, health, sports, entertainment, education), any keyword in Vietnamese or English, or a news source. |
| `/topics remove` / `/topics clear` | Unfollow one item, or everything. |
| `/topics language` | Vietnamese, English, or both. |
| `/digest` | Preview your digest right now. |

Preferences are stored in SQLite at `DATABASE_PATH` (default `data/newsbot.db`). A digest is sent once a day at your time; if the bot is offline then, it catches up within 2 hours, otherwise skips that day. With no topics or keywords you get the latest news from your sources; keyword matches rank above topic matches. Articles come from `newsbot.feeds.fetch_articles`.
