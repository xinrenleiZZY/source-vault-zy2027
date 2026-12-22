"""多源合并口径单测（ERP 候选选行 + 负责人主负责人）

对应实现：
  - scripts/merge_product_sources.py 的 erp_status_rank / erp_candidate_rank / best_erp
  - app/services/operator_sync.py 的 primary_operator_name

口径来源（2026-10-16 用户确认）：
  1. 同一 ASIN 命中多条 ERP 记录时**在售优先**——B08CZKQQVK 的根因是停售的历史
     MSKU（「雪花片灯串80灯」）靠 MSKU 精确匹配压过了在售的 100灯 记录；
  2. 负责人取 listing 负责人的**主负责人（第一段）**：
     「赵玉筠1.3%,运营A班-赵玉筠,陈庆莹」→「赵玉筠」。
"""

from app.services.operator_sync import primary_operator_columns, primary_operator_name
from scripts.backfill_primary_operators import operator_needs_update
from scripts.merge_product_sources import best_erp, erp_candidate_rank, erp_status_rank


def _cand(prio: int, name: str, status=1, matched=1) -> tuple:
    """构造候选 (prio, rec)，status=1 在售 / 0 停售"""
    return (prio, {
        "product_name": name,
        "status": status,
        "status_text": "在售" if status == 1 else "停售",
        "is_matched_listing": matched,
    })


class TestErpStatusRank:
    def test_active(self):
        assert erp_status_rank({"status": 1, "status_text": "在售"}) == 0

    def test_inactive(self):
        assert erp_status_rank({"status": 0, "status_text": "停售"}) == 1
        assert erp_status_rank({"status": 99, "status_text": ""}) == 1

    def test_status_text_fallback(self):
        """没有 status 数字时按 status_text 判定"""
        assert erp_status_rank({"status_text": "在售"}) == 0
        assert erp_status_rank({"status_text": "已删除"}) == 1


class TestBestErp:
    def test_active_beats_retired_higher_priority(self):
        """复刻 B08CZKQQVK：停售 80灯（MSKU 精确=层级1）vs 在售 100灯（local_sku=层级2）"""
        retired = _cand(1, "Geefuun-GE雪花片灯串80灯", status=0)
        active = _cand(2, "22版-Geefuun-GE雪花片灯串-100灯-冷白色-亚拼希", status=1)
        assert best_erp([retired, active])["product_name"].startswith("22版-")
        # 反过来：在售的层级更低也照样赢
        assert best_erp([active, retired])["product_name"].startswith("22版-")

    def test_main_product_preferred(self):
        """子- 变体即使在各维度都更强，也排在主品之后"""
        main_inactive = _cand(2, "雪花片灯串100灯", status=0, matched=1)
        sub_active = _cand(1, "子-雪花片灯串100灯-冷白色", status=1, matched=1)
        assert best_erp([main_inactive, sub_active])["product_name"] == "雪花片灯串100灯"

    def test_matched_listing_then_priority(self):
        """同为在售主品时：先比 is_matched_listing，再比 SKU 匹配层级"""
        unmatched = _cand(1, "A品", status=1, matched=0)
        matched = _cand(2, "B品", status=1, matched=1)
        assert best_erp([unmatched, matched])["product_name"] == "B品"
        exact = _cand(1, "C品", status=1, matched=1)
        loose = _cand(3, "D品", status=1, matched=1)
        assert best_erp([loose, exact])["product_name"] == "C品"

    def test_rank_order(self):
        """排序键顺序：主品 → 在售 → 已挂 listing → 匹配层级"""
        assert erp_candidate_rank(_cand(2, "在售主品", status=1)) < \
            erp_candidate_rank(_cand(1, "停售主品", status=0))
        assert erp_candidate_rank(_cand(1, "停售主品", status=0)) < \
            erp_candidate_rank(_cand(1, "子-在售变体", status=1))

    def test_empty(self):
        assert best_erp([]) is None


class TestPrimaryOperatorName:
    def test_b08czkqqvk_case(self):
        """用户确认口径：listing 负责人三段 → 只留主负责人"""
        assert primary_operator_name("赵玉筠1.3%,运营A班-赵玉筠,陈庆莹") == "赵玉筠"

    def test_clean_single(self):
        assert primary_operator_name("陆枫1.8%") == "陆枫"
        assert primary_operator_name("运营-赵玉筠3") == "赵玉筠"

    def test_empty(self):
        assert primary_operator_name(None) == ""
        assert primary_operator_name("") == ""
        assert primary_operator_name(",陈庆莹") == ""

    def test_columns_are_written_together(self):
        """导入必须同时维护列表展示列与历史兼容列。"""
        assert primary_operator_columns("赵玉筠1.3%,运营A班-赵玉筠,陈庆莹") == {
            "operator": "赵玉筠",
            "primary_operator": "赵玉筠",
        }

    def test_backfill_detects_blank_primary_operator(self):
        """operator 已正确但 primary_operator 为空时仍须进入回填。"""
        assert operator_needs_update("赵玉筠", None, "赵玉筠")
        assert operator_needs_update("赵玉筠", "", "赵玉筠")
        assert not operator_needs_update("赵玉筠", "赵玉筠", "赵玉筠")
