"""比价表不能把名单占位行当成真实商家。"""

import sqlite3

import pytest

from app import config, repo


@pytest.fixture()
def im_db(tmp_path, monkeypatch):
    path = tmp_path / "im.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE campaigns (id INTEGER PRIMARY KEY, name TEXT, image_file TEXT);
        CREATE TABLE offer_prices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            offer_id TEXT, page_price_num REAL, shop_name TEXT
        );
        CREATE TABLE supplier_quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER, conv_key TEXT, supplier_wangwang TEXT,
            status TEXT, quote_source TEXT, offer_id TEXT,
            page_price TEXT, unit_price TEXT, unit_price_final REAL,
            raw_text TEXT, remark TEXT, updated_at INTEGER,
            not_doing_reason TEXT, handoff_contact TEXT
        );
        INSERT INTO campaigns (id, name) VALUES (7, '定制鼠标垫2');
        INSERT INTO supplier_quotes
            (campaign_id, conv_key, supplier_wangwang, status, quote_source,
             raw_text, updated_at)
        VALUES
            (7, 'conv-real', '真实商家', 'asking', 'none', '单价 1.20 元', 1),
            (7, 'conv-dropped', '真实不做商家', 'dropped', 'none',
             '这款做不了', 2),
            (7, 'conv-audit', '补分析商家', 'dropped', 'audit',
             '', 3),
            (7, 'conv-blocked', '黑名单占位', 'dropped', 'blocked',
             '', 4);
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(config, "IM_DB", path)
    return path


def test_compare_always_excludes_blocked_placeholders(im_db):
    rows = repo.compare(campaign_id=7, include_dropped=True)
    assert {r["conv_key"] for r in rows} == {
        "conv-real", "conv-dropped", "conv-audit",
    }
    assert all(r["quote_source"] != "blocked" for r in rows)


def test_compare_still_can_hide_real_dropped_rows(im_db):
    rows = repo.compare(campaign_id=7, include_dropped=False)
    assert [r["conv_key"] for r in rows] == ["conv-real"]


def test_supplier_quote_without_page_price_is_still_marked_quoted(im_db):
    conn = sqlite3.connect(im_db)
    conn.execute(
        """
        INSERT INTO supplier_quotes
            (campaign_id, conv_key, supplier_wangwang, status, quote_source,
             offer_id, raw_text, unit_price, unit_price_final, updated_at)
        VALUES (7, 'conv-quoted', '已报价商家', 'asking', 'chat_text',
                '', '300套，2.25元/套含运', '2.25元/套', 2.25, 5)
        """
    )
    conn.commit()
    conn.close()

    rows = repo.compare(campaign_id=7, include_dropped=True)
    row = next(item for item in rows if item["conv_key"] == "conv-quoted")

    assert row["unit_price_final"] == 2.25
    assert row["page_price_num"] is None
    assert row["verdict"] == "已报价"


def test_compare_pagination_and_summary_use_full_filtered_scope(im_db):
    first = repo.compare(campaign_id=7, include_dropped=True, limit=1, offset=0)
    second = repo.compare(campaign_id=7, include_dropped=True, limit=1, offset=1)

    assert len(first) == 1
    assert len(second) == 1
    assert first[0]["id"] != second[0]["id"]

    summary = repo.compare_summary(campaign_id=7, include_dropped=True)
    assert summary["total"] == 3
    assert summary["quoted"] == 1
    assert summary["not_matching"] == 2
    assert summary["priced"] == 0

    visible_summary = repo.compare_summary(campaign_id=7, include_dropped=False)
    assert visible_summary["total"] == 1
