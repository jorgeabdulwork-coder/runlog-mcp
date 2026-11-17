from runlog.store import InMemoryRunStore, create_store


def test_in_memory_store_filters_by_user():
    store = InMemoryRunStore()
    store.add({"id": "1", "userId": "jorge"})
    store.add({"id": "2", "userId": "someone-else"})
    assert [run["id"] for run in store.list_for_user("jorge")] == ["1"]


def test_create_store_defaults_to_memory(monkeypatch):
    monkeypatch.delenv("RUNLOG_STORE", raising=False)
    assert isinstance(create_store(), InMemoryRunStore)