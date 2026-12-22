"""客户台账应在聊天消息落库前保留已发生的任务联系事实。"""

import sqlite3

from app import config, repo


def _prepare_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE conversations (
          conv_key TEXT, name TEXT, peer TEXT, is_self INTEGER, site TEXT,
          first_seen INTEGER, last_seen INTEGER, last_desc TEXT, ui_time TEXT,
          unread TEXT, account_id TEXT
        );
        CREATE TABLE messages (
          id INTEGER, account_id TEXT, conv_key TEXT, direction TEXT, sender TEXT,
          msg_epoch INTEGER, captured_at INTEGER, text TEXT, image_url TEXT
        );
        CREATE TABLE phrase_sends (
          id INTEGER, epoch INTEGER, phrase_id TEXT, phrase_text TEXT,
          image_path TEXT, conv_key TEXT, conv_name TEXT, image_status TEXT,
          text_status TEXT, detail TEXT, offer_id TEXT, campaign_id INTEGER,
          account_id TEXT
        );
        CREATE TABLE image_contacts (
          id INTEGER, account_id TEXT, offer_id TEXT, image_id TEXT
        );
        CREATE TABLE supplier_quotes (
          id INTEGER, account_id TEXT, conv_key TEXT, campaign_id INTEGER,
          offer_id TEXT, supplier_wangwang TEXT, quote_source TEXT, status TEXT,
          raw_text TEXT, remark TEXT, handoff_contact TEXT, not_doing_reason TEXT,
          unit_price_final REAL, updated_at INTEGER
        );
        CREATE TABLE task_contacts (
          id INTEGER, account_id TEXT, campaign_id INTEGER, conv_key TEXT,
          shop_name TEXT, seller_nick TEXT, state TEXT, decision TEXT,
          updated_at INTEGER, last_sent_at INTEGER, last_inbound_at INTEGER,
          created_at INTEGER, terminal_reason TEXT
        );
        CREATE TABLE auto_replies (
          id INTEGER, account_id TEXT, conv_key TEXT, campaign_id INTEGER
        );
        CREATE TABLE campaigns (
          id INTEGER, account_id TEXT, phrase_text TEXT
        );
        """
    )
    key = "3159769358.1-3681435523.1#11152@cntaobao"
    conn.execute(
        "INSERT INTO task_contacts VALUES (1,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("no1", 15, key, "gzbmh2018", "", "dropped", "drop",
         1795420265799, 1795419856525, 1795420265797, 1795419847131,
         "对方明确不做此款"),
    )
    conn.execute(
        "INSERT INTO supplier_quotes VALUES "
        "(1,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("no1", key, 15, "852611393316", "gzbmh2018:龙", "none", "dropped",
         "[2026-11-23 04:49:59] 您这个规格是多大的？\n（含图片）",
         "", "", "", None, 1795420265797),
    )
    conn.execute(
        "INSERT INTO phrase_sends VALUES "
        "(1,?,?,?,?,?,?,?,?,?,?,?,?)",
        (1795419856525, "毛毡圆片", "请报价", "", key, "gzbmh2018",
         "sent", "failed", "text:false,image:true", "852611393316", 15, "no1"),
    )
    conn.commit()
    conn.close()


def test_activity_only_customer_is_filterable_and_chat_is_openable(
    tmp_path, monkeypatch
):
    path = tmp_path / "im.db"
    _prepare_db(path)
    monkeypatch.setattr(config, "IM_DB", path)
    monkeypatch.setattr(config, "DATABASE_URL", "")

    rows = repo.customers(limit=500, campaign_id=15, account_id="no1")

    assert len(rows) == 1
    assert rows[0]["name"] == "gzbmh2018"
    assert rows[0]["msg_count"] == 0
    assert rows[0]["last_text"] == "（含图片）"

    data = repo.chat(
        rows[0]["conv_key"], limit=500, campaign_id=15, account_id="no1"
    )

    assert data is not None
    assert data["messages"] == []
    assert len(data["quotes"]) == 1
    assert len(data["phrase_sends"]) == 1
