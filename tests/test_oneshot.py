import json
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("discord")

from newsbot import oneshot
from newsbot.feeds import Article, SeenStore
from newsbot.preferences.store import Subscription

NOW = datetime(2026, 12, 15, 0, 5, tzinfo=timezone.utc)  # 07:05 in Vietnam


def art(title, region="world", url=None, **kw):
    return Article(
        title=title,
        url=url or f"https://example.com/{abs(hash(title))}",
        source_id="vnexpress" if region == "vietnam" else "bbc",
        source_name="VnExpress" if region == "vietnam" else "BBC News",
        published=NOW - timedelta(hours=2),
        summary=kw.pop("summary", "Summary text."),
        language="vi" if region == "vietnam" else "en",
        region=region,
        **kw,
    )


ARTICLES = [
    art("Nvidia unveils new AI chip", topic="tech"),
    art("Interest rate decision due", topic="finance"),
    art("Giá vàng tăng mạnh", region="vietnam", topic="finance"),
    art("Thị trường lao động khởi sắc, tuyển dụng tăng", region="vietnam", topic="jobs"),
]


def fake_fetch(articles):
    calls = []

    async def fetch(source_ids=None, **kw):
        calls.append(kw)
        return list(articles)

    fetch.calls = calls
    return fetch


async def test_build_digest_uses_defaults_and_skips_seen(tmp_path):
    seen = SeenStore(tmp_path / "seen.json")
    sub = Subscription(user_id=1, enabled=True)
    fetch = fake_fetch(ARTICLES)

    embeds, picked = await oneshot.build_digest(sub, seen, fetch=fetch, now=NOW)
    assert fetch.calls[0]["since"] == NOW - timedelta(hours=24)
    assert {a.title for a in picked} == {a.title for a in ARTICLES}
    assert embeds[0]["title"] == "Your news digest · 2026-12-15"
    field = embeds[0]["fields"][0]
    assert "Source: **" in field["value"] and "[Read more](https://example.com/" in field["value"]
    assert "2 Vietnam · 2 world" in embeds[-1]["footer"]["text"]

    seen.mark_seen(picked[:2])
    _, again = await oneshot.build_digest(sub, SeenStore(tmp_path / "seen.json"), fetch=fetch, now=NOW)
    assert {a.title for a in again} == {a.title for a in picked[2:]}


class FakeResp:
    def __init__(self, status, body):
        self.status, self._body = status, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def text(self):
        return json.dumps(self._body)

    async def json(self, content_type=None):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def request(self, method, url, headers=None, data=None):
        self.calls.append((method, url, headers, json.loads(data)))
        return FakeResp(*self.responses.pop(0))


async def test_send_dm_opens_channel_and_posts(monkeypatch):
    monkeypatch.setattr(oneshot.asyncio, "sleep", _no_sleep)
    s = FakeSession([(200, {"id": "99"}), (429, {"retry_after": 0.1}), (200, {"id": "m1"})])
    await oneshot.send_dm(s, "tok", 123, [{"title": "x"}])
    (m1, u1, h1, b1), _, (m3, u3, _, b3) = s.calls
    assert (m1, u1, b1) == ("POST", oneshot.API + "/users/@me/channels", {"recipient_id": "123"})
    assert h1["Authorization"] == "Bot tok"
    assert (m3, u3, b3) == ("POST", oneshot.API + "/channels/99/messages", {"embeds": [{"title": "x"}]})


async def test_send_dm_reports_discord_errors():
    s = FakeSession([(403, {"message": "Cannot send messages to this user", "code": 50007})])
    with pytest.raises(oneshot.DiscordError, match="50007"):
        await oneshot.send_dm(s, "tok", 123, [{"title": "x"}])


async def _no_sleep(_):
    return None


async def test_run_marks_seen_only_after_send(tmp_path, monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "tok")
    monkeypatch.setenv("DISCORD_USER_ID", "123")
    monkeypatch.setenv("SEEN_PATH", str(tmp_path / "seen.json"))
    monkeypatch.setattr(oneshot.feeds, "fetch_articles", fake_fetch(ARTICLES))
    monkeypatch.setattr(oneshot.build_digest, "__kwdefaults__",
                        {**oneshot.build_digest.__kwdefaults__, "fetch": fake_fetch(ARTICLES), "now": NOW})

    async def boom(*a, **kw):
        raise oneshot.DiscordError("nope")

    monkeypatch.setattr(oneshot, "send_dm", boom)
    with pytest.raises(oneshot.DiscordError):
        await oneshot.run()
    assert not (tmp_path / "seen.json").exists()

    sent = []

    async def ok(session, token, user_id, embeds):
        sent.append((token, user_id, embeds))

    monkeypatch.setattr(oneshot, "send_dm", ok)
    assert await oneshot.run() == 0
    assert sent[0][:2] == ("tok", 123)
    assert len(json.loads((tmp_path / "seen.json").read_text())) == 2 * len(ARTICLES)


async def test_dry_run_needs_no_secrets(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    monkeypatch.delenv("DISCORD_USER_ID", raising=False)
    monkeypatch.setenv("SEEN_PATH", str(tmp_path / "seen.json"))
    monkeypatch.setattr(oneshot.build_digest, "__kwdefaults__",
                        {**oneshot.build_digest.__kwdefaults__, "fetch": fake_fetch(ARTICLES), "now": NOW})
    assert await oneshot.run(dry_run=True) == 0
    out = capsys.readouterr().out
    assert "# Your news digest" in out and "Giá vàng tăng mạnh" in out
    assert not (tmp_path / "seen.json").exists()


def test_missing_user_id_is_a_config_error(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "tok")
    monkeypatch.setenv("DISCORD_USER_ID", "")
    with pytest.raises(SystemExit, match="DISCORD_USER_ID"):
        oneshot.main([])


def test_batch_embeds_respects_count_and_size():
    big = {"title": "t", "fields": [{"name": "n", "value": "x" * 4000}]}
    small = {"title": "s"}
    assert [len(b) for b in oneshot.batch_embeds([big, big, small])] == [1, 2]
    assert [len(b) for b in oneshot.batch_embeds([small] * 12)] == [10, 2]


async def test_no_articles_at_all_fails(tmp_path):
    with pytest.raises(oneshot.NoNewsError):
        await oneshot.build_digest(Subscription(user_id=1), SeenStore(), fetch=fake_fetch([]), now=NOW)


async def test_everything_already_sent_gives_short_note():
    seen = SeenStore()
    seen.mark_seen(ARTICLES)
    embeds, picked = await oneshot.build_digest(Subscription(user_id=1), seen, fetch=fake_fetch(ARTICLES), now=NOW)
    assert picked == [] and embeds[0]["description"].startswith("No new articles")
