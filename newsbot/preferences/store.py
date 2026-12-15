"""SQLite storage for subscriptions and preference items.

Uses the standard library sqlite3 module. Calls are short and local, so they
run inline; switch to aiosqlite if the bot ever serves many users.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from .topics import DEFAULT_KEYWORDS, DEFAULT_TOPICS

DEFAULT_DB_PATH = os.environ.get("DATABASE_PATH", "data/newsbot.db")
DEFAULT_TIMEZONE = os.environ.get("DIGEST_TIMEZONE", "Asia/Ho_Chi_Minh")
DEFAULT_DIGEST_TIME = "07:00"

KINDS = ("topic", "keyword", "source")
LANGUAGES = ("vi", "en", "both")
DELIVERIES = ("dm", "channel")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id        INTEGER PRIMARY KEY,
    enabled        INTEGER NOT NULL DEFAULT 0,
    language       TEXT    NOT NULL DEFAULT 'both',
    digest_time    TEXT    NOT NULL DEFAULT '07:00',
    timezone       TEXT    NOT NULL DEFAULT 'Asia/Ho_Chi_Minh',
    delivery       TEXT    NOT NULL DEFAULT 'dm',
    channel_id     INTEGER,
    guild_id       INTEGER,
    max_articles   INTEGER NOT NULL DEFAULT 10,
    vietnam_share  REAL    NOT NULL DEFAULT 0.5,
    last_sent_date TEXT,
    created_at     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS preference_items (
    user_id INTEGER NOT NULL,
    kind    TEXT    NOT NULL CHECK (kind IN ('topic', 'keyword', 'source')),
    value   TEXT    NOT NULL,
    PRIMARY KEY (user_id, kind, value)
);
"""


@dataclass
class Subscription:
    user_id: int
    enabled: bool = False
    language: str = "both"
    digest_time: str = DEFAULT_DIGEST_TIME
    timezone: str = DEFAULT_TIMEZONE
    delivery: str = "dm"
    channel_id: int | None = None
    guild_id: int | None = None
    max_articles: int = 10
    vietnam_share: float = 0.5  # fraction of the digest from Vietnamese news; the rest is world news
    last_sent_date: str | None = None
    topics: list[str] = field(default_factory=lambda: list(DEFAULT_TOPICS))
    keywords: list[str] = field(default_factory=lambda: list(DEFAULT_KEYWORDS))
    sources: list[str] = field(default_factory=list)


class PreferenceStore:
    def __init__(self, path: str | os.PathLike = DEFAULT_DB_PATH):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def _ensure_user(self, user_id: int) -> None:
        """Create the user's row on first use and give them the default topics."""
        cur = self._conn.execute("INSERT OR IGNORE INTO subscriptions (user_id) VALUES (?)", (user_id,))
        if cur.rowcount:
            self._conn.executemany(
                "INSERT OR IGNORE INTO preference_items (user_id, kind, value) VALUES (?, 'topic', ?)",
                [(user_id, t) for t in DEFAULT_TOPICS],
            )
            self._conn.executemany(
                "INSERT OR IGNORE INTO preference_items (user_id, kind, value) VALUES (?, 'keyword', ?)",
                [(user_id, k) for k in DEFAULT_KEYWORDS],
            )

    # --- subscriptions -------------------------------------------------
    def get(self, user_id: int) -> Subscription:
        """Return the user's settings, with defaults if they have none yet."""
        row = self._conn.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,)).fetchone()
        sub = Subscription(user_id=user_id)
        if row:
            sub.enabled = bool(row["enabled"])
            sub.language = row["language"]
            sub.digest_time = row["digest_time"]
            sub.timezone = row["timezone"]
            sub.delivery = row["delivery"]
            sub.channel_id = row["channel_id"]
            sub.guild_id = row["guild_id"]
            sub.max_articles = row["max_articles"]
            sub.vietnam_share = row["vietnam_share"]
            sub.last_sent_date = row["last_sent_date"]
        items = self._conn.execute(
            "SELECT kind, value FROM preference_items WHERE user_id = ? ORDER BY kind, value", (user_id,)
        ).fetchall()
        if row or items:
            sub.topics, sub.keywords = [], []
        for it in items:
            getattr(sub, it["kind"] + "s").append(it["value"])
        return sub

    def subscribe(
        self,
        user_id: int,
        *,
        digest_time: str,
        timezone: str,
        language: str,
        delivery: str,
        channel_id: int | None = None,
        guild_id: int | None = None,
        max_articles: int = 10,
    ) -> Subscription:
        if language not in LANGUAGES:
            raise ValueError(f"language must be one of {LANGUAGES}")
        if delivery not in DELIVERIES:
            raise ValueError(f"delivery must be one of {DELIVERIES}")
        if delivery == "channel" and channel_id is None:
            raise ValueError("channel delivery needs a channel_id")
        self._ensure_user(user_id)
        self._conn.execute(
            """
            INSERT INTO subscriptions
                (user_id, enabled, language, digest_time, timezone, delivery, channel_id, guild_id, max_articles)
            VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                enabled = 1, language = excluded.language, digest_time = excluded.digest_time,
                timezone = excluded.timezone, delivery = excluded.delivery, channel_id = excluded.channel_id,
                guild_id = excluded.guild_id, max_articles = excluded.max_articles,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, language, digest_time, timezone, delivery, channel_id, guild_id, max_articles),
        )
        self._conn.commit()
        return self.get(user_id)

    def unsubscribe(self, user_id: int) -> bool:
        cur = self._conn.execute(
            "UPDATE subscriptions SET enabled = 0, updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND enabled = 1",
            (user_id,),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def set_language(self, user_id: int, language: str) -> None:
        if language not in LANGUAGES:
            raise ValueError(f"language must be one of {LANGUAGES}")
        self._ensure_user(user_id)
        self._conn.execute(
            "UPDATE subscriptions SET language = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (language, user_id),
        )
        self._conn.commit()

    def set_vietnam_share(self, user_id: int, share: float) -> None:
        if not 0.0 <= share <= 1.0:
            raise ValueError("share must be between 0 and 1")
        self._ensure_user(user_id)
        self._conn.execute(
            "UPDATE subscriptions SET vietnam_share = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (share, user_id),
        )
        self._conn.commit()

    def active_subscriptions(self) -> list[Subscription]:
        ids = [r[0] for r in self._conn.execute("SELECT user_id FROM subscriptions WHERE enabled = 1")]
        return [self.get(i) for i in ids]

    def mark_sent(self, user_id: int, local_date: str) -> None:
        self._conn.execute("UPDATE subscriptions SET last_sent_date = ? WHERE user_id = ?", (local_date, user_id))
        self._conn.commit()

    # --- preference items ----------------------------------------------
    @staticmethod
    def _norm(kind: str, value: str) -> str:
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        value = value.strip()
        if not value:
            raise ValueError("value must not be empty")
        return value.lower()

    def add_item(self, user_id: int, kind: str, value: str) -> bool:
        value = self._norm(kind, value)
        self._ensure_user(user_id)
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO preference_items (user_id, kind, value) VALUES (?, ?, ?)", (user_id, kind, value)
        )
        self._conn.commit()
        return cur.rowcount > 0

    def remove_item(self, user_id: int, kind: str, value: str) -> bool:
        value = self._norm(kind, value)
        self._ensure_user(user_id)
        cur = self._conn.execute(
            "DELETE FROM preference_items WHERE user_id = ? AND kind = ? AND value = ?", (user_id, kind, value)
        )
        self._conn.commit()
        return cur.rowcount > 0

    def clear_items(self, user_id: int, kind: str | None = None) -> int:
        self._ensure_user(user_id)
        if kind is None:
            cur = self._conn.execute("DELETE FROM preference_items WHERE user_id = ?", (user_id,))
        else:
            self._norm(kind, "x")
            cur = self._conn.execute("DELETE FROM preference_items WHERE user_id = ? AND kind = ?", (user_id, kind))
        self._conn.commit()
        return cur.rowcount
