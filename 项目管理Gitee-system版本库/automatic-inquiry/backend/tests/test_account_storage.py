import sqlite3

from app import account_storage, accounts, config


def test_account_databases_are_physically_isolated(tmp_path, monkeypatch):
    legacy = tmp_path / "legacy.db"
    with sqlite3.connect(str(legacy)) as conn:
        conn.execute(
            "CREATE TABLE campaigns(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT)"
        )
        conn.execute("INSERT INTO campaigns(name) VALUES('legacy')")
        conn.commit()

    monkeypatch.setattr(config, "IM_DB", legacy)
    monkeypatch.setattr(config, "ACCOUNT_DATA_DIR", tmp_path / "accounts")
    monkeypatch.setattr(config, "ACCOUNT_DB_NAMESPACE", 1_000_000)
    index = {"value": 1}

    def make_account(account_id, name):
        number = int(account_id.removeprefix("no"))
        return accounts.BrowserAccount(
            id=account_id,
            name=name,
            username=f"account-{number}",
            password="secret",
            profile_dir=tmp_path / f"profile-{number}",
            cdp_base=f"http://127.0.0.1:{6900 + number}",
        )

    items = [make_account("no1", "账户 NO1"), make_account("no2", "账户 NO2")]
    monkeypatch.setattr(accounts, "list_accounts", lambda: items)
    monkeypatch.setattr(accounts, "default_account_id", lambda: "no1")

    result = account_storage.ensure_account_databases(legacy)

    assert result["no1"]["created"] is True
    assert result["no2"]["created"] is True
    assert items[0].im_db != items[1].im_db
    assert items[0].event_log != items[1].event_log
    with sqlite3.connect(str(items[0].im_db)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0] == 1
    with sqlite3.connect(str(items[1].im_db)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0] == 0
        seq = conn.execute(
            "SELECT seq FROM sqlite_sequence WHERE name='campaigns'"
        ).fetchone()
        assert seq[0] == 1_000_000
