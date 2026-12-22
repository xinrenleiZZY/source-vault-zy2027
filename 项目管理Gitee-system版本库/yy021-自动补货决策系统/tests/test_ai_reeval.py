"""AI 落库后异步复评：纯函数单测（结论整理 / score_detail 合并）"""

import json

from app.services.ai_eval import (
    LIVE_KEY,
    build_live_hint,
    evaluation_live_matches,
    merge_live_context,
)
from app.services.ai_reeval import (
    APPLY_KEY,
    REEVAL_KEY,
    build_reeval_entry,
    merge_detail_json,
)


class TestLiveContext:
    """方案A：初评也要用当次数据 —— 实时结论注入 + 优先级说明"""

    def test_merge_adds_live_block(self):
        snapshot = {"最新计算": {"日期": "2026-10-12"}, "节日": "冬季类"}
        merged = merge_live_context(snapshot, {"能否采购": True, "建议数量": 36})
        assert merged[LIVE_KEY]["能否采购"] is True
        assert merged["最新计算"]["日期"] == "2026-10-12"      # 历史字段保留
        assert LIVE_KEY not in snapshot                         # 不改原对象

    def test_merge_noop_without_live(self):
        snapshot = {"a": 1}
        assert merge_live_context(snapshot, None) is snapshot

    def test_live_hint_mentions_precedence(self):
        hint = build_live_hint({"能否采购": True})
        assert LIVE_KEY in hint
        assert "一律以" in hint and "无法赶上采购窗口" in hint     # 明确禁止复述上一版口径
        assert build_live_hint(None) == ""

    def test_cached_evaluation_matches_only_same_live_input(self):
        live = {"数据版本": 446, "可用库存": 1586, "建议数量": 750}
        snapshot = {
            "system": "prompt",
            "user": json.dumps(merge_live_context({}, live), ensure_ascii=False),
        }

        assert evaluation_live_matches(
            json.dumps(snapshot, ensure_ascii=False), live
        ) is True
        assert evaluation_live_matches(
            json.dumps(snapshot, ensure_ascii=False),
            {**live, "数据版本": 447},
        ) is False
        assert evaluation_live_matches(None, live) is False


class TestBuildEntry:
    def test_consistent_when_ai_agrees(self):
        entry = build_reeval_entry({"conclusion": "建议采购", "suggested_qty": 36, "reason": "ok"},
                                   "立即采购", 36)
        assert entry["conclusion"] == "建议采购"
        assert entry["suggested_qty"] == 36
        assert entry["与最终等级一致"] is True        # 建议采购 ≈ 立即采购
        assert entry["已按复评覆盖"] is False
        assert "当次结果" in entry["基于"]

    def test_inconsistent_when_ai_disagrees(self):
        entry = build_reeval_entry({"conclusion": "观察", "suggested_qty": 0, "reason": "x"},
                                   "立即采购", 36)
        assert entry["与最终等级一致"] is False
        assert entry["conclusion"] == "观察"

    def test_missing_conclusion_marks_not_matched(self):
        entry = build_reeval_entry({"status": "fallback", "error": "timeout"}, "观察", 0)
        assert entry["conclusion"] is None
        assert entry["与最终等级一致"] is False
        assert "timeout" in entry["reason"]

    def test_applied_flag(self):
        entry = build_reeval_entry({"conclusion": "终止"}, "立即采购", 12, applied=True)
        assert entry["已按复评覆盖"] is True


class TestMergeDetail:
    def test_keeps_existing_keys(self):
        raw = json.dumps({"level": "观察", "reason": "旧"}, ensure_ascii=False)
        merged = json.loads(merge_detail_json(raw, {REEVAL_KEY: {"conclusion": "观察"}}))
        assert merged["level"] == "观察" and merged["reason"] == "旧"
        assert merged[REEVAL_KEY]["conclusion"] == "观察"

    def test_handles_empty_and_broken(self):
        merged = json.loads(merge_detail_json(None, {REEVAL_KEY: {"conclusion": "采购"}}))
        assert merged[REEVAL_KEY]["conclusion"] == "采购"
        merged = json.loads(merge_detail_json("{不是JSON", {APPLY_KEY: {"detail": "x"}}))
        assert merged[APPLY_KEY]["detail"] == "x"
