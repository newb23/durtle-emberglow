from durtle_emberglow.store import Store


def test_snapshots_roundtrip_and_overwrite(tmp_path):
    store = Store(str(tmp_path / "t.db"))
    store.set_snapshot("summary", {"reviews_available": 3})
    assert store.get_snapshot("summary") == {"reviews_available": 3}

    store.set_snapshot("summary", {"reviews_available": 5})
    assert store.get_snapshot("summary") == {"reviews_available": 5}
    assert store.snapshot_updated_at("summary") is not None
    store.close()


def test_meta_roundtrip(tmp_path):
    store = Store(str(tmp_path / "t.db"))
    assert store.get_meta("k") is None
    store.set_meta("k", "v")
    assert store.get_meta("k") == "v"
    store.close()
