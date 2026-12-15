# NewsBot

A Discord bot that posts the latest news from Vietnam and around the world.

## Commands

- `/news [region] [count] [topic]`: latest headlines as headline, short summary, then a link naming the source. `region` is Vietnam, World or Vietnam + World (alternates the two, 50/50); `count` is 1 to 10; `topic` is General, Tech, AI, Business, Finance, Economy, Job market, Education or Trending.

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

## Free daily digest with GitHub Actions (no server)

`.github/workflows/daily-digest.yml` runs every day at 10:15 Paris time (16:15 in Vietnam in winter, 15:15 in summer), builds a digest with the default preferences (tech, AI, finance, business, economy, job market, education and general news, up to 2 trending stories, 50/50 Vietnam and world, Vietnamese and English), DMs it to you, and exits. Nothing has to stay online, and `/news`, `/topics` and `/subscribe` are not available in this mode (they need `python -m newsbot` running).

1. Create the bot at https://discord.com/developers/applications and copy its token (Bot > Reset Token).
2. Make sure the bot can DM you: a bot can only DM people it shares a server with. Invite it to a server you are in (OAuth2 > URL Generator, scope `bot`; a private server with just you is fine), and keep "Direct Messages" allowed for that server (server name > Privacy Settings). If the run fails with error `50007`, this step is the cause.
3. Get your user ID: in Discord turn on Settings > Advanced > Developer Mode, then right-click your name > Copy User ID.
4. In GitHub open the repo's Settings > Secrets and variables > Actions and add two repository secrets: `DISCORD_TOKEN` (the bot token) and `DISCORD_USER_ID` (your user ID).
5. Test it: Actions > Daily news digest > Run workflow. Tick "Only print the digest" to see it in the log without a DM, or leave it unticked to get the DM now.

How repeats are avoided: after each successful send, the links and headlines sent go into `data/seen.json`, which is kept between runs in the GitHub Actions cache (each run restores the newest copy and saves a new one). A story is never sent twice, even if it is still in the feeds the next day. If the cache is ever lost (GitHub drops caches unused for 7 days), the worst case is one digest that repeats a few stories from the day before.

Good to know:

- To change the time, edit the two `cron` lines and the matching times in the `when` job in the workflow. GitHub cron is in UTC, so there is one line for Paris summer time (UTC+2) and one for winter time (UTC+1); the job checks which applies today and the other run stops after a few seconds.
- GitHub can start scheduled runs 5 to 30 minutes late when it is busy.
- GitHub pauses scheduled workflows in a public repo after 60 days without commits. It emails you first; re-enable from the Actions tab.
- If every news site is unreachable, the run fails and nothing is sent, so GitHub emails you instead of you getting an empty DM.
- Locally: `DISCORD_TOKEN=... DISCORD_USER_ID=... python -m newsbot.oneshot` sends one digest; add `--dry-run` to only print it (no secrets needed).

## Configuration

`config.toml` holds the news sources and defaults. Out of the box, in Vietnamese and English:

- Vietnam: VnExpress, Tuổi Trẻ, VietNamNet (general, business, tech, education), Google News searches for Vietnamese finance, economy, jobs and AI news, Google News Vietnam top stories for trending news, and Reddit r/VietNam.
- World: Reuters, BBC News and AP News (general, business, tech; Reuters markets for finance), Google News searches for AI, the job market and education, Google News top stories for trending news, Hacker News, and Reddit r/Economics, r/artificial and r/worldnews.

Every headline names its source; for Google News searches that is the real publisher, e.g. "CafeF (via Google News)". Reuters and AP no longer publish RSS, so they come through Google News search feeds limited to their sites (AP sections use AP's Flipboard feeds). The same story from several feeds (same link or same headline) is shown once, and each feed is cached for 5 minutes. A `[[feeds]]` block takes `id`, `name`, `url`, `region`, and optionally `language`, `topic`, `kind`, `aggregator` and `title_suffix` (see the comments in the file).

The fetching code lives in `newsbot/feeds/` (`fetch_articles`, `SOURCES`, `SeenStore` for remembering what was already sent). The token always comes from the `DISCORD_TOKEN` environment variable (or `.env`), never the config file.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Requires Python 3.11+.

## Preferences and daily digest

| Command | What it does |
|---|---|
| `/subscribe [time] [deliver_to] [channel] [language] [timezone] [max_articles]` | Turn on a daily digest by DM or in a channel. Defaults: 07:00 Vietnam time, DM, both languages, 10 articles. |
| `/unsubscribe` | Turn the digest off (keeps your topics). |
| `/topics show` | Show your preferences. |
| `/topics add kind:<topic\|keyword\|source> value:<...>` | Follow a built-in topic (technology, ai, finance, business, economy, jobs, general, vietnam, world, politics, science, health, sports, entertainment, education), any keyword in Vietnamese or English, or a news source. |
| `/topics remove` / `/topics clear` | Unfollow one item, or everything. |
| `/topics language` | Vietnamese, English, or both. |
| `/topics balance vietnam_percent:<0-100>` | Share of Vietnam vs world news (default 50/50). |
| `/digest` | Preview your digest right now. |

Preferences are stored in SQLite at `DATABASE_PATH` (default `data/newsbot.db`). A digest is sent once a day at your time; if the bot is offline then, it catches up within 2 hours, otherwise skips that day. New users start with the topics technology, AI, finance, business, economics, job market, education and general news, plus a starter keyword list (see `DEFAULT_KEYWORDS` in `newsbot/preferences/topics.py`). Up to 2 popular stories outside your topics can appear too: ones covered by several sources, social posts, or feed items tagged trending. Keyword matches rank first, then topic matches; "general news" fills the rest. With every topic and keyword cleared you get the latest news. Each item shows the headline, a summary, then the named source with a link. Articles come from `newsbot.feeds.fetch_articles`.
