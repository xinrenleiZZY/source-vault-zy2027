"""Image and phrase creator attribution."""

from app import config, store


def test_library_creator_is_recorded_once(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    store.record_library_creators(
        "phrase", ["phrase-a", "phrase-b"], "creator", "Creator User"
    )
    store.record_library_creators(
        "phrase", ["phrase-a"], "editor", "Editor User"
    )

    creators = store.get_library_creators("phrase")
    assert creators["phrase-a"] == {
        "created_by": "creator",
        "created_by_name": "Creator User",
    }
    assert creators["phrase-b"]["created_by"] == "creator"

    store.remove_library_creator("phrase", "phrase-a")
    assert "phrase-a" not in store.get_library_creators("phrase")
