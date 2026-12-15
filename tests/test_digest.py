from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pytest

from newsbot.digest.builder import build_embeds, select_articles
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
    sub = Subscription(user_id=1, language="en", sources=["bbc"])
    arts = [
        A("Old", source_id="bbc", language="en", published=NOW - timedelta(days=2)),
        A("Vi", source_id="bbc", language="vi"),
        A("Other source", source_id="reuters", language="en"),
        A("Keep", source_id="bbc", language="en"),
    ]
    assert [a.title for a in select_articles(arts, sub, now=NOW)] == ["Keep"]


def test_select_matches_topics_keywords_and_ranks():
    sub = Subscription(user_id=1, topics=["technology"], keywords=["vinfast"], max_articles=5)
    arts = [
        A("Giá vàng hôm nay"),
        A("Startup công nghệ gọi vốn", published=NOW - timedelta(minutes=5)),
        A("VinFast mở nhà máy", published=NOW - timedelta(hours=3)),
        A("He said nothing"),  # 'ai' inside 'said' must not match technology
        A("Tagged", tags=("Technology",)),
    ]
    titles = [a.title for a in select_articles(arts, sub, now=NOW)]
    assert titles[0] == "VinFast mở nhà máy"
    assert set(titles) == {"VinFast mở nhà máy", "Startup công nghệ gọi vốn", "Tagged"}


def test_no_preferences_means_latest_news():
    sub = Subscription(user_id=1, max_articles=2)
    arts = [A(f"n{i}", published=NOW - timedelta(minutes=i)) for i in range(5)]
    assert [a.title for a in select_articles(arts, sub, now=NOW)] == ["n0", "n1"]


def test_build_embeds():
    sub = Subscription(user_id=1, topics=["vietnam"])
    [e] = build_embeds([A("Hello", summary="x" * 500)], sub, title_date="2026-12-15")
    assert e.fields[0].name == "Hello" and len(e.fields[0].value) < 300
    [empty] = build_embeds([], sub, title_date="2026-12-15")
    assert "No new articles" in empty.description
