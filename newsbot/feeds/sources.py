"""News sources and their RSS feeds.

Notes on feed choices (checked Dec 2026):
- Reuters closed its public RSS (feeds.reuters.com) and AP stopped
  apnews.com/index.rss in 2024, so both go through Google News search feeds
  scoped to the publisher's domain. Article links are news.google.com
  redirects that open the publisher's page.
- VietnamNet's URL follows the site's /rss/<section>.rss pattern but could
  not be confirmed from the build environment. If it returns nothing, the
  fetcher logs a warning and skips it.
"""
from __future__ import annotations

from .models import Source


def _gnews(query: str) -> str:
    return (
        "https://news.google.com/rss/search?q="
        f"{query}&hl=en-US&gl=US&ceid=US:en"
    )


SOURCES: dict[str, Source] = {
    s.id: s
    for s in (
        Source(
            id="vnexpress",
            name="VnExpress",
            feeds=("https://vnexpress.net/rss/tin-moi-nhat.rss",),
            language="vi",
            region="vietnam",
            homepage="https://vnexpress.net",
        ),
        Source(
            id="tuoitre",
            name="Tuổi Trẻ",
            feeds=("https://tuoitre.vn/rss/tin-moi-nhat.rss",),
            language="vi",
            region="vietnam",
            homepage="https://tuoitre.vn",
        ),
        Source(
            id="vietnamnet",
            name="VietNamNet",
            feeds=("https://vietnamnet.vn/rss/tin-moi-nhat.rss",),
            language="vi",
            region="vietnam",
            homepage="https://vietnamnet.vn",
        ),
        Source(
            id="reuters",
            name="Reuters",
            feeds=(_gnews("when:24h+site:reuters.com/world"),),
            language="en",
            region="world",
            homepage="https://www.reuters.com",
            title_suffix=" - Reuters",
        ),
        Source(
            id="bbc",
            name="BBC News",
            feeds=("https://feeds.bbci.co.uk/news/world/rss.xml",),
            language="en",
            region="world",
            homepage="https://www.bbc.com/news",
        ),
        Source(
            id="ap",
            name="AP News",
            feeds=(_gnews("when:24h+site:apnews.com"),),
            language="en",
            region="world",
            homepage="https://apnews.com",
            title_suffix=" - AP News",
        ),
    )
}

VIETNAM_SOURCES = [s.id for s in SOURCES.values() if s.region == "vietnam"]
WORLD_SOURCES = [s.id for s in SOURCES.values() if s.region == "world"]
