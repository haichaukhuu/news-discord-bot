from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pytest

from newsbot.digest.builder import build_embeds, format_item_body, select_articles
from newsbot.digest.schedule import is_due, parse_time, validate_timezone
from newsbot.preferences.store import Subscription

NOW = datetime(2026, 12, 15, 1, 0, tzinfo=timezone.utc)  # 08:00 in Ho Chi Minh City


@dataclass(frozen=True)
class A:
    title: str
    url: str = "https://example.com"
    source_id: str = "vnexpress"
    source_name: str = "VnExpress"
    published: datetime | None = NOW - timedelta(hours=1)
    summary: str = ""
    language: str = "vi"
    region: str = "vietnam"
    tags: tuple = field(default_factory=tuple)


@pytest.mark.parametrize("raw,out", [("7:30", "07:30"), ("07h30", "07:30"), ("23.05", "23:05")])
def test_parse_time(raw, out):
    assert parse_time(raw) == out


@pytest.mark.parametrize("raw", ["24:00", "7", "seven"])
def test_parse_time_rejects(raw):
    with pytest.raises(ValueError):
        parse_time(raw)


def test_validate_timezone():
    assert validate_timezone("Asia/Ho_Chi_Minh")
    with pytest.raises(ValueError):
        validate_timezone("Mars/Base")


def test_is_due_window_and_once_per_day():
    tz = "Asia/Ho_Chi_Minh"
    assert is_due(NOW, "08:00", tz, None)
    assert is_due(NOW, "07:00", tz, None)  # catch-up within 2h
    assert not is_due(NOW, "05:00", tz, None)  # too late, skip today
    assert not is_due(NOW, "09:00", tz, None)  # not yet
    assert not is_due(NOW, "08:00", tz, "2026-12-15")  # already sent


def test_select_filters_language_source_and_age():
    sub = Subscription(user_id=1, language="en", sources=["bbc"], topics=[], keywords=[])
    arts = [
        A("Old", source_id="bbc", language="en", published=NOW - timedelta(days=2)),
        A("Vi", source_id="bbc", language="vi"),
        A("Other source", source_id="reuters", language="en"),
        A("Keep", source_id="bbc", language="en"),
    ]
    assert [a.title for a in select_articles(arts, sub, now=NOW)] == ["Keep"]


def test_select_matches_topics_keywords_and_ranks():
    sub = Subscription(user_id=1, topics=["ai"], keywords=["vinfast"], max_articles=5)
    arts = [
        A("Giá xăng hôm nay"),
        A("Startup trí tuệ nhân tạo gọi vốn", published=NOW - timedelta(minutes=5)),
        A("VinFast mở nhà máy", published=NOW - timedelta(hours=3)),
        A("He said nothing"),  # 'ai' inside 'said' must not match
        A("Tagged", tags=("AI",)),
    ]
    titles = [a.title for a in select_articles(arts, sub, now=NOW)]
    assert titles[0] == "VinFast mở nhà máy"
    assert set(titles) == {"VinFast mở nhà máy", "Startup trí tuệ nhân tạo gọi vốn", "Tagged"}


def test_no_preferences_means_latest_news():
    sub = Subscription(user_id=1, max_articles=2, topics=[], keywords=[])
    arts = [A(f"n{i}", published=NOW - timedelta(minutes=i)) for i in range(5)]
    assert [a.title for a in select_articles(arts, sub, now=NOW)] == ["n0", "n1"]


def test_build_embeds():
    sub = Subscription(user_id=1, topics=["vietnam"])
    [e] = build_embeds([A("Hello", summary="x" * 500)], sub, title_date="2026-12-15")
    assert e.fields[0].name == "Hello" and len(e.fields[0].value) < 400
    [empty] = build_embeds([], sub, title_date="2026-12-15")
    assert "No new articles" in empty.description


def test_general_topic_fills_after_specific_matches():
    sub = Subscription(user_id=1, topics=["finance", "general"], max_articles=3, vietnam_share=1.0)
    arts = [A("Weather today", published=NOW), A("Chứng khoán tăng điểm", published=NOW - timedelta(hours=2))]
    assert [a.title for a in select_articles(arts, sub, now=NOW)] == ["Chứng khoán tăng điểm", "Weather today"]


def test_default_preferences_balance_vietnam_and_world():
    sub = Subscription(user_id=1, max_articles=4)  # owner's defaults: their topics + general, 50/50
    vn = [A(f"vn{i}", published=NOW - timedelta(minutes=i)) for i in range(5)]
    world = [A(f"w{i}", region="world", language="en", source_id="bbc", published=NOW - timedelta(minutes=10 + i)) for i in range(5)]
    picked = select_articles(vn + world, sub, now=NOW)
    assert sorted(a.title for a in picked) == ["vn0", "vn1", "w0", "w1"]


def test_balance_fills_from_other_side_when_short():
    sub = Subscription(user_id=1, max_articles=4, topics=[], keywords=[])
    arts = [A("vn0")] + [A(f"w{i}", region="world", published=NOW - timedelta(minutes=i)) for i in range(5)]
    picked = select_articles(arts, sub, now=NOW)
    assert len(picked) == 4 and sum(a.region == "vietnam" for a in picked) == 1


def test_item_format_headline_summary_source_link():
    body = format_item_body(A("Headline", summary="Short summary.", source_name="Tuổi Trẻ", url="https://t.vn/a"))
    summary_line, ref = body.split("\n")
    assert summary_line == "Short summary."
    assert "Source: **Tuổi Trẻ**" in ref and ref.endswith("[Read more](https://t.vn/a)")


def test_long_digest_splits_embeds():
    sub = Subscription(user_id=1)
    embeds = build_embeds([A(f"t{i}" * 50, summary="s" * 400) for i in range(25)], sub, title_date="d")
    assert len(embeds) > 1 and sum(len(e.fields) for e in embeds) == 25
    assert all(len(e) <= 6000 for e in embeds)


def test_feed_topic_field_matches():
    @dataclass(frozen=True)
    class T(A):
        topic: str = "tech"
    sub = Subscription(user_id=1, topics=["technology"], vietnam_share=1.0)
    assert [a.title for a in select_articles([T("Plain headline"), A("Other")], sub, now=NOW)] == ["Plain headline"]


def test_trending_off_topic_stories_are_capped():
    sub = Subscription(user_id=1, topics=["finance"], keywords=[], max_articles=10, vietnam_share=1.0)
    on = [A(f"Chứng khoán phiên {i}") for i in range(2)]
    hot = [A(f"Celebrity wedding story {i}", source_id=s) for i in range(4) for s in ("vnexpress", "tuoitre")]
    cold = [A("Lonely local story")]
    titles = [a.title for a in select_articles(on + hot + cold, sub, now=NOW)]
    assert all(t in titles for t in ("Chứng khoán phiên 0", "Chứng khoán phiên 1"))
    assert "Lonely local story" not in titles
    assert sum("Celebrity" in t for t in titles) == 2


def test_trending_topic_from_feeds_counts():
    @dataclass(frozen=True)
    class T(A):
        topic: str = "trending"
    sub = Subscription(user_id=1, topics=["finance"], keywords=[], vietnam_share=1.0)
    assert [a.title for a in select_articles([T("Big story"), A("Nothing")], sub, now=NOW)] == ["Big story"]
