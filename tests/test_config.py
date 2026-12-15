import pytest

from newsbot.config import ConfigError, load_config

GOOD = """
[news]
default_count = 3
default_region = "vietnam"

[[feeds]]
name = "A"
url = "https://example.com/a.rss"
region = "vietnam"
"""


def write(tmp_path, text):
    p = tmp_path / "config.toml"
    p.write_text(text, encoding="utf-8")
    return p


def test_loads_config_and_token(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DISCORD_TOKEN", "abc")
    monkeypatch.setenv("DISCORD_GUILD_ID", "123")
    cfg = load_config(write(tmp_path, GOOD))
    assert cfg.token == "abc"
    assert cfg.guild_id == 123
    assert cfg.default_count == 3
    assert cfg.feeds[0].region == "vietnam"


def test_missing_token(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_config(write(tmp_path, GOOD))


def test_bad_region(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bad = GOOD.replace('region = "vietnam"\n', 'region = "mars"\n')
    with pytest.raises(ConfigError, match="region"):
        load_config(write(tmp_path, bad), require_token=False)


def test_repo_config_is_valid(monkeypatch):
    cfg = load_config("config.toml", require_token=False)
    assert {f.region for f in cfg.feeds} == {"vietnam", "world"}


def test_feed_id_and_language_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = load_config(write(tmp_path, GOOD.replace('name = "A"', 'name = "Tuổi Trẻ"')), require_token=False)
    assert cfg.feeds[0].id == "tuoitre"
    assert cfg.feeds[0].language == "vi"
