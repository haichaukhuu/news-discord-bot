import pytest

from newsbot.preferences.store import PreferenceStore
from newsbot.preferences.topics import DEFAULT_TOPICS


@pytest.fixture
def store():
    s = PreferenceStore(":memory:")
    yield s
    s.close()


def test_defaults_for_new_user(store):
    sub = store.get(1)
    assert not sub.enabled and sub.language == "both" and sub.vietnam_share == 0.5
    assert sub.topics == DEFAULT_TOPICS and sub.digest_time == "07:00"


def test_first_change_keeps_default_topics(store):
    store.add_item(1, "topic", "sports")
    assert set(store.get(1).topics) == set(DEFAULT_TOPICS) | {"sports"}
    store.clear_items(1)
    assert store.get(1).topics == []  # cleared stays cleared


def test_vietnam_share(store):
    store.set_vietnam_share(1, 0.7)
    assert store.get(1).vietnam_share == 0.7
    with pytest.raises(ValueError):
        store.set_vietnam_share(1, 1.5)


def test_subscribe_update_and_unsubscribe(store):
    store.subscribe(1, digest_time="07:30", timezone="Asia/Ho_Chi_Minh", language="vi", delivery="dm")
    store.subscribe(1, digest_time="08:00", timezone="UTC", language="en", delivery="channel", channel_id=5, guild_id=9)
    sub = store.get(1)
    assert (sub.enabled, sub.digest_time, sub.language, sub.delivery, sub.channel_id) == (True, "08:00", "en", "channel", 5)
    assert [s.user_id for s in store.active_subscriptions()] == [1]
    assert store.unsubscribe(1)
    assert store.active_subscriptions() == []
    assert not store.unsubscribe(1)


def test_channel_delivery_requires_channel(store):
    with pytest.raises(ValueError):
        store.subscribe(1, digest_time="07:00", timezone="UTC", language="both", delivery="channel")


def test_items_add_remove_clear(store):
    store.clear_items(1)
    assert store.add_item(1, "topic", "Technology")
    assert not store.add_item(1, "topic", "technology")
    store.add_item(1, "keyword", "VinFast")
    store.add_item(1, "source", "vnexpress")
    sub = store.get(1)
    assert sub.topics == ["technology"] and sub.keywords == ["vinfast"] and sub.sources == ["vnexpress"]
    assert store.remove_item(1, "keyword", "vinfast")
    assert store.clear_items(1, "topic") == 1
    assert store.clear_items(1) == 1
    assert store.get(1).sources == []


def test_persists_to_file(tmp_path):
    path = tmp_path / "sub" / "prefs.db"
    s = PreferenceStore(path)
    s.add_item(7, "topic", "sports")
    s.close()
    assert "sports" in PreferenceStore(path).get(7).topics
