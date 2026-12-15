"""Build today's digest, DM it to one user through Discord's REST API, then exit.

Made for a scheduled job such as GitHub Actions: no gateway connection and no
always-on process. Run with ``python -m newsbot.oneshot`` (``--dry-run`` prints
the digest instead of sending it).

Environment:
  DISCORD_TOKEN    bot token (not needed with --dry-run)
  DISCORD_USER_ID  the user who gets the DM (not needed with --dry-run)
  SEEN_PATH        JSON file of articles already sent (default data/seen.json),
                   so a story is never sent twice across runs
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

import aiohttp

from . import feeds
from .config import ConfigError, load_config
from .digest.builder import LOOKBACK, build_embeds, select_articles
from .digest.schedule import local_date
from .feeds.dedupe import SeenStore
from .preferences.store import Subscription

log = logging.getLogger("newsbot.oneshot")

API = "https://discord.com/api/v10"
DEFAULT_SEEN_PATH = "data/seen.json"

FetchFn = Callable[..., Awaitable[list[Any]]]


class DiscordError(RuntimeError):
    pass


class NoNewsError(RuntimeError):
    """No feed returned anything: most likely a network problem, so fail the job."""


async def build_digest(
    sub: Subscription,
    seen: SeenStore,
    *,
    fetch: FetchFn = feeds.fetch_articles,
    now: datetime | None = None,
    timeout: float = 15.0,
) -> tuple[list[dict], list[Any]]:
    """Return (embeds as Discord JSON, the articles picked). Already-sent articles are skipped."""
    now = now or datetime.now(timezone.utc)
    articles = await fetch(sub.sources or None, since=now - LOOKBACK, timeout=timeout)
    if not articles:
        raise NoNewsError("Every news feed failed or was empty; nothing was sent.")
    fresh = seen.filter_new(articles)
    log.info("Fetched %d articles, %d not sent before", len(articles), len(fresh))
    picked = select_articles(fresh, sub, now=now)
    embeds = build_embeds(picked, sub, title_date=local_date(now, sub.timezone))
    if not picked:
        embeds[0].description = "No new articles on your topics since the last digest."
    return [e.to_dict() for e in embeds], picked


async def _request(session: aiohttp.ClientSession, method: str, path: str, token: str, payload: dict) -> dict:
    headers = {
        "Authorization": f"Bot {token}",
        "Content-Type": "application/json",
        "User-Agent": "DiscordBot (https://github.com/haichaukhuu/news-discord-bot, 1.0)",
    }
    for attempt in range(3):
        async with session.request(method, API + path, headers=headers, data=json.dumps(payload)) as resp:
            if resp.status == 429 and attempt < 2:
                body = await resp.json(content_type=None)
                await asyncio.sleep(float(body.get("retry_after", 1)))
                continue
            text = await resp.text()
            if resp.status >= 400:
                raise DiscordError(f"{method} {path} failed with HTTP {resp.status}: {text[:500]}")
            return json.loads(text) if text else {}
    raise DiscordError(f"{method} {path} kept hitting the rate limit")


def _embed_size(e: dict) -> int:
    size = len(e.get("title", "")) + len(e.get("description", "")) + len(e.get("footer", {}).get("text", ""))
    return size + sum(len(f["name"]) + len(f["value"]) for f in e.get("fields", []))


def batch_embeds(embeds: list[dict], max_count: int = 10, max_chars: int = 6000) -> list[list[dict]]:
    """Split embeds into messages: Discord allows 10 embeds and 6000 characters per message."""
    batches: list[list[dict]] = [[]]
    size = 0
    for e in embeds:
        n = _embed_size(e)
        if batches[-1] and (len(batches[-1]) == max_count or size + n > max_chars):
            batches.append([])
            size = 0
        batches[-1].append(e)
        size += n
    return batches


async def send_dm(session: aiohttp.ClientSession, token: str, user_id: int, embeds: list[dict]) -> None:
    """Open (or reuse) the DM channel with ``user_id`` and post the embeds."""
    channel = await _request(session, "POST", "/users/@me/channels", token, {"recipient_id": str(user_id)})
    for batch in batch_embeds(embeds):
        await _request(session, "POST", f"/channels/{channel['id']}/messages", token, {"embeds": batch})


def describe(embeds: list[dict]) -> str:
    lines = []
    for e in embeds:
        if e.get("title"):
            lines.append(f"# {e['title']}")
        if e.get("description"):
            lines.append(e["description"])
        for f in e.get("fields", []):
            lines += [f"\n## {f['name']}", f["value"]]
        if e.get("footer"):
            lines.append(f"\n-- {e['footer']['text']}")
    return "\n".join(lines)


async def run(dry_run: bool = False) -> int:
    config = load_config(require_token=not dry_run)
    feeds.set_sources(feeds.sources_from_feeds(config.feeds))

    user_raw = os.environ.get("DISCORD_USER_ID", "").strip()
    if not dry_run and not user_raw.isdigit():
        raise ConfigError("DISCORD_USER_ID must be set to your numeric Discord user ID.")
    sub = Subscription(user_id=int(user_raw) if user_raw.isdigit() else 0, enabled=True)

    seen = SeenStore(os.environ.get("SEEN_PATH") or DEFAULT_SEEN_PATH)
    embeds, picked = await build_digest(sub, seen, timeout=config.fetch_timeout)

    if dry_run:
        print(describe(embeds))
        return 0
    async with aiohttp.ClientSession() as session:
        await send_dm(session, config.token, sub.user_id, embeds)
    seen.mark_seen(picked)  # only after Discord accepted the message
    log.info("Sent a digest of %d articles", len(picked))
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Send today's news digest by Discord DM, then exit.")
    parser.add_argument("--dry-run", action="store_true", help="print the digest instead of sending it")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        sys.exit(asyncio.run(run(dry_run=args.dry_run)))
    except (ConfigError, DiscordError, NoNewsError) as exc:
        sys.exit(f"Error: {exc}")


if __name__ == "__main__":
    main()
