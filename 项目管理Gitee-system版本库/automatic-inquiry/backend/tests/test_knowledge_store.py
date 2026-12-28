"""PostgreSQL 知识库集成测试。

默认跳过；需要显式提供独立测试库：
    AIS_KB_TEST_DSN=... python -m pytest tests/test_knowledge_store.py -q
"""

import json
import os
import shutil

import pytest

from app import config, knowledge_store


pytestmark = pytest.mark.skipif(
    not os.getenv("AIS_KB_TEST_DSN"),
    reason="set AIS_KB_TEST_DSN to an isolated PostgreSQL test database",
)


@pytest.fixture()
def kb_env(tmp_path, monkeypatch):
    dsn = os.environ["AIS_KB_TEST_DSN"]
    monkeypatch.setattr(config, "KB_DATABASE_URL", dsn)
    source_kb = config.PROJECT_ROOT / "tools" / "qianniu" / "knowledge" / "1688-inquiry-kb.json"
    source_sop = config.PROJECT_ROOT / "tools" / "qianniu" / "sop-requirements.json"
    runtime_kb = tmp_path / "1688-inquiry-kb.json"
    runtime_sop = tmp_path / "sop-requirements.json"
    shutil.copyfile(source_kb, runtime_kb)
    shutil.copyfile(source_sop, runtime_sop)
    monkeypatch.setattr(config, "KB_RUNTIME_FILE", runtime_kb)
    monkeypatch.setattr(config, "SOP_RUNTIME_FILE", runtime_sop)
    with knowledge_store.connect() as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.commit()
    knowledge_store.init_db()
    return runtime_kb, runtime_sop


def test_crud_publish_and_rollback(kb_env):
    runtime_kb, runtime_sop = kb_env
    state = knowledge_store.get_state()
    assert state["draft_revision"] == 1
    assert len(knowledge_store.list_rules()) == 26

    created = knowledge_store.save_rule({
        "id": "FAQ_TEST_INTEGRATION",
        "kind": "faq",
        "intent": "integration",
        "match_any": ["集成测试触发词"],
        "action": "auto_reply",
        "risk_level": "low",
        "required_slots": ["quantity"],
        "template": "测试数量是{quantity}",
        "max_auto_replies": 1,
        "priority": 5,
    }, actor="pytest", create=True)
    assert created["id"] == "FAQ_TEST_INTEGRATION"

    updated = knowledge_store.save_rule({
        **created,
        "template": "已修改，数量是{quantity}",
    }, actor="pytest", create=False)
    assert "已修改" in updated["template"]

    archived = knowledge_store.set_rule_archived(
        "FAQ_TEST_INTEGRATION", archived=True, actor="pytest", reason="test",
    )
    assert archived["archived"] is True
    restored = knowledge_store.set_rule_archived(
        "FAQ_TEST_INTEGRATION", archived=False, actor="pytest", reason="test",
    )
    assert restored["archived"] is False

    req = knowledge_store.create_publish_request(
        safe_scope="job", actor="pytest", note="integration publish",
    )
    assert req["status"] == "pending"
    applied = knowledge_store.apply_publish_request(req["id"], actor="pytest")
    assert applied["revision"]["revision_no"] == 1
    published = json.loads(runtime_kb.read_text(encoding="utf-8"))
    sop = json.loads(runtime_sop.read_text(encoding="utf-8"))
    assert published["_meta"]["revision_no"] == 1
    assert sop["_meta"]["revision_no"] == 1
    assert any(r["id"] == "FAQ_TEST_INTEGRATION" for r in published["faq_rules"])
    assert {
        "RED_ORDER_AUTHENTICITY",
        "RED_COMPETITOR_QUOTES",
        "RED_CONTACT_EXCHANGE",
        "RED_PAYMENT",
        "RED_SCOPE_REVIEW",
        "RED_DESTINATION_PRIVACY",
    }.issubset({r["id"] for r in published["redlines"]})
    assert {
        "R5", "R9", "R10", "R11", "R12", "R13", "R14",
    }.issubset({r["id"] for r in sop["judgment_rules"]})
    assert "当前任务、当前产品" in sop["evidence_rule"]["text"]

    first_revision = applied["revision"]["id"]
    rollback_req = knowledge_store.create_rollback_request(
        first_revision, safe_scope="flow", actor="pytest", note="rollback integration",
    )
    rolled = knowledge_store.apply_publish_request(rollback_req["id"], actor="pytest")
    assert rolled["revision"]["revision_no"] == 2
    assert knowledge_store.get_state()["active_version"] == rolled["revision"]["version"]
    assert knowledge_store.get_state()["has_unpublished_changes"] is True

    knowledge_store.set_rule_archived(
        "FAQ_TEST_INTEGRATION", archived=True, actor="pytest", reason="cleanup",
    )
    deleted = knowledge_store.delete_rule_draft(
        "FAQ_TEST_INTEGRATION", actor="pytest", reason="cleanup",
    )
    assert deleted["deleted"] is True


def test_rule_validation_rejects_bad_template(kb_env):
    with pytest.raises(knowledge_store.KnowledgeError, match="模板槽位"):
        knowledge_store.save_rule({
            "id": "FAQ_BAD_TEMPLATE",
            "kind": "faq",
            "match_any": ["bad"],
            "action": "auto_reply",
            "required_slots": [],
            "template": "数量 {quantity}",
        }, actor="pytest", create=True)
