"""Load settings from config.toml and the environment."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REGIONS = ("vietnam", "world")


class ConfigError(Exception):
    """Raised when the config file or environment is invalid."""


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    region: str


@dataclass(frozen=True)
class Config:
    token: str
    guild_id: int | None
    default_count: int = 5
    default_region: str = "all"
    fetch_timeout: float = 10.0
    feeds: tuple[Feed, ...] = field(default_factory=tuple)


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines, without overriding real env vars."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path: str | Path | None = None, *, require_token: bool = True) -> Config:
    _load_dotenv(Path(".env"))
    path = Path(path or os.environ.get("NEWSBOT_CONFIG") or "config.toml")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc

    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if require_token and not token:
        raise ConfigError("DISCORD_TOKEN is not set (see .env.example).")

    guild_raw = os.environ.get("DISCORD_GUILD_ID", "").strip()
    try:
        guild_id = int(guild_raw) if guild_raw else None
    except ValueError as exc:
        raise ConfigError("DISCORD_GUILD_ID must be a number.") from exc

    news = data.get("news", {})
    default_count = int(news.get("default_count", 5))
    if not 1 <= default_count <= 10:
        raise ConfigError("news.default_count must be between 1 and 10.")
    default_region = news.get("default_region", "all")
    if default_region not in (*REGIONS, "all"):
        raise ConfigError("news.default_region must be vietnam, world or all.")

    feeds = []
    for i, raw in enumerate(data.get("feeds", [])):
        try:
            feed = Feed(name=raw["name"], url=raw["url"], region=raw["region"])
        except KeyError as exc:
            raise ConfigError(f"feeds[{i}] is missing {exc.args[0]!r}.") from exc
        if feed.region not in REGIONS:
            raise ConfigError(f"feeds[{i}] ({feed.name}): region must be vietnam or world.")
        feeds.append(feed)
    if not feeds:
        raise ConfigError("No [[feeds]] configured.")

    return Config(
        token=token,
        guild_id=guild_id,
        default_count=default_count,
        default_region=default_region,
        fetch_timeout=float(news.get("fetch_timeout", 10)),
        feeds=tuple(feeds),
    )
