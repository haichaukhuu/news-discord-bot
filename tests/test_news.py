from newsbot.bot import build_embed
from newsbot.config import Feed
from newsbot.news import merge, parse_feed

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>T</title>
<item><title>Older story</title><link>https://ex.com/1</link>
<pubDate>Mon, 14 Dec 2026 08:00:00 GMT</pubDate><description>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</description></item>
<item><title>Newer story</title><link>https://ex.com/2</link>
<pubDate>Tue, 15 Dec 2026 08:00:00 GMT</pubDate></item>
<item><title>No link</title></item>
</channel></rss>"""

FEED = Feed(name="Ex", url="https://ex.com/rss", region="world")


def test_parse_feed():
    arts = parse_feed(RSS, FEED)
    assert [a.title for a in arts] == ["Older story", "Newer story"]
    assert arts[0].summary == "Hello world"
    assert arts[0].source == "Ex"


def test_merge_sorts_dedupes_and_limits():
    arts = parse_feed(RSS, FEED)
    merged = merge([arts, arts], count=5)
    assert [a.title for a in merged] == ["Newer story", "Older story"]
    assert len(merge([arts], count=1)) == 1


def test_build_embed():
    embed = build_embed(parse_feed(RSS, FEED), "world")
    assert len(embed.fields) == 2
    assert "https://ex.com/1" in embed.fields[0].value
