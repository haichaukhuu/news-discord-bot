from datetime import datetime, timezone
from pathlib import Path

import pytest

from newsbot import feeds
from newsbot.feeds import SOURCES, Article, SeenStore, canonical_url, dedupe
from newsbot.feeds import fetcher

FIX = Path(__file__).parent / "fixtures"


def _art(title, url, src="bbc", ts=None):
    return Article(title, url, src, src, ts)


def test_sources_cover_requested_outlets():
    assert set(SOURCES) == {"vnexpress", "tuoitre", "vietnamnet", "reuters", "bbc", "ap"}


def test_parse_vnexpress_cleans_html_and_dates():
    arts = fetcher.parse_feed(SOURCES["vnexpress"], (FIX / "vnexpress.xml").read_bytes())
    assert len(arts) == 2
    a = arts[0]
    assert a.title == "Hà Nội mưa lớn, nhiều tuyến phố ngập"
    assert a.summary == "Mưa lớn kéo dài & nhiều nơi ngập sâu."
    assert a.published == datetime(2026, 12, 15, 3, 0, tzinfo=timezone.utc)
    assert a.language == "vi" and a.region == "vietnam"


def test_parse_gnews_strips_suffix_and_echo_summary():
    a = fetcher.parse_feed(SOURCES["reuters"], (FIX / "gnews_reuters.xml").read_bytes())[0]
    assert a.title == "Leaders meet at summit"
    assert a.summary == ""


def test_canonical_url():
    assert canonical_url("http://www.bbc.co.uk/news/x/?utm_source=a&id=2#top") == \
        "https://bbc.co.uk/news/x?id=2"


def test_dedupe_by_url_and_title():
    arts = [
        _art("Story A", "https://x.com/a?utm_source=1"),
        _art("Different title", "https://www.x.com/a/"),
        _art("STORY A!", "https://y.com/other"),
        _art("Hà Nội", "https://z.com/1"),
        _art("ha noi", "https://z.com/2"),
        _art("Story B", "https://x.com/b"),
    ]
    assert [a.title for a in dedupe(arts)] == ["Story A", "Hà Nội", "Story B"]


def test_seen_store_persists(tmp_path):
    p = tmp_path / "seen.json"
    a, b = _art("A", "https://x.com/a"), _art("B", "https://x.com/b")
    s = SeenStore(p)
    s.mark_seen([a])
    s2 = SeenStore(p)
    assert s2.filter_new([a, b]) == [b]


class FakeResp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    def raise_for_status(self):
        if self.status >= 400:
            import aiohttp
            raise aiohttp.ClientError(f"HTTP {self.status}")
    async def read(self): return self.body


class FakeSession:
    def __init__(self, routes): self.routes, self.calls = routes, []
    def get(self, url, **kw):
        self.calls.append(url)
        return FakeResp(*self.routes.get(url, (b"", 500)))


@pytest.fixture(autouse=True)
def _clear():
    feeds.clear_cache()


def _routes():
    return {
        SOURCES["vnexpress"].feeds[0]: ((FIX / "vnexpress.xml").read_bytes(),),
        SOURCES["reuters"].feeds[0]: ((FIX / "gnews_reuters.xml").read_bytes(),),
        SOURCES["bbc"].feeds[0]: ((FIX / "bbc.xml").read_bytes(),),
    }


async def test_fetch_merges_sorts_dedupes_and_survives_failures():
    s = FakeSession(_routes())
    arts = await feeds.fetch_articles(session=s)  # tuoitre/vietnamnet/ap -> 500
    titles = [a.title for a in arts]
    # BBC duplicate of the Reuters story is dropped (Reuters is newer).
    assert titles == ["Leaders meet at summit", "Hà Nội mưa lớn, nhiều tuyến phố ngập",
                      "Giá vàng tăng mạnh", "No date story"]
    assert arts[0].source_id == "reuters"


async def test_fetch_filters_limit_since_and_caches():
    s = FakeSession(_routes())
    since = datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc)
    arts = await feeds.fetch_articles(["vnexpress", "bbc"], since=since, limit=5, session=s)
    assert {a.title for a in arts} == {"Hà Nội mưa lớn, nhiều tuyến phố ngập", "Leaders meet at summit"}
    assert len(await feeds.fetch_articles(["vnexpress", "bbc"], limit=1, session=s)) == 1
    await feeds.fetch_articles(["vnexpress"], session=s)
    assert s.calls.count(SOURCES["vnexpress"].feeds[0]) == 1


async def test_unknown_source():
    with pytest.raises(ValueError):
        await feeds.fetch_articles(["cnn"])


def test_embed_groups_by_region():
    pytest.importorskip("discord")
    from newsbot.feeds.embed import build_news_embed
    arts = fetcher.parse_feed(SOURCES["vnexpress"], (FIX / "vnexpress.xml").read_bytes())
    arts += fetcher.parse_feed(SOURCES["bbc"], (FIX / "bbc.xml").read_bytes())
    e = build_news_embed(arts)
    assert [f.name for f in e.fields] == ["🇻🇳 Vietnam", "🌍 World"]
    assert all(len(f.value) <= 1024 for f in e.fields)


def test_repo_config_matches_builtin_sources(monkeypatch):
    from newsbot.bot import sources_from_config
    from newsbot.config import load_config
    from newsbot.feeds import sources as src_mod

    cfg = load_config("config.toml", require_token=False)
    built = {s.id: s for s in sources_from_config(cfg.feeds)}
    assert set(built) == set(src_mod.SOURCES)
    for sid, s in built.items():
        assert s.feeds == src_mod.SOURCES[sid].feeds
        assert (s.region, s.language) == (src_mod.SOURCES[sid].region, src_mod.SOURCES[sid].language)


def test_set_sources_merges_and_reindexes():
    from newsbot.feeds import sources as src_mod

    saved = dict(src_mod.SOURCES)
    try:
        a = feeds.Source("x", "X", ("https://a",), "en", "world")
        b = feeds.Source("x", "X", ("https://b",), "en", "world")
        c = feeds.Source("y", "Y", ("https://c",), "vi", "vietnam")
        feeds.set_sources([a, b, c])
        assert SOURCES["x"].feeds == ("https://a", "https://b")
        assert feeds.VIETNAM_SOURCES == ["y"] and feeds.WORLD_SOURCES == ["x"]
    finally:
        feeds.set_sources(saved.values())
