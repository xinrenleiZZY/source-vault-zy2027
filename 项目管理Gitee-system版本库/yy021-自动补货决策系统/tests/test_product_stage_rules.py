"""新老品判定规则测试（品名特例关键词 / 新品特例标签 / 老品特例标签 / 上架日期 / 兜底）"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.product_stage import (
    NEW_TAGS_DEFAULT,
    is_new_by_name_keywords,
    is_new_by_tags,
    is_new_product_basic,
)


class P:
    """最简产品替身（只带判定用到的字段）"""

    def __init__(self, name="普通产品", tags=None, list_date=None, stage=None):
        self.product_name = name
        self.tags = tags
        self.list_date = list_date
        self.product_stage = stage


def days_ago(n: int) -> date:
    return date.today() - timedelta(days=n)


def test_new_tags_default_is_26_27():
    assert NEW_TAGS_DEFAULT == "26年,27年"


def test_name_keyword_hits_only_when_configured():
    """品名特例关键词：配了就命中；清空后必须真的不命中（老品 ASIN 复用场景）"""
    p = P(name="Moon Boat 26版 花环 20 个")
    assert is_new_product_basic(p, "26版,27版", None, None) is True
    # 参数被清空 → 不回退历史默认词
    assert is_new_by_name_keywords(p.product_name, "") is False
    assert is_new_product_basic(p, "", None, None) is False
    assert is_new_product_basic(p, None, None, None) is False


def test_new_tag_makes_new_product():
    """listing 标签命中新品特例标签（26年/27年）→ 新品"""
    assert is_new_by_tags("26年", NEW_TAGS_DEFAULT) is True
    assert is_new_by_tags('["27年", "花环"]', NEW_TAGS_DEFAULT) is True
    # 上架超过一年，但标签命中仍然是新品
    old = P(tags="26年", list_date=days_ago(900))
    assert is_new_product_basic(old, None, "19年前,18年前", NEW_TAGS_DEFAULT) is True


def test_new_tag_is_exact_match():
    """标签精确匹配：「26年改进」不应被「26年」误判为新品"""
    assert is_new_by_tags("26年改进", NEW_TAGS_DEFAULT) is False
    assert is_new_by_tags("26年改进,27年改进", NEW_TAGS_DEFAULT) is False
    # 老品特例标签（客户已把 26年改进/27年改进 加进老品列表）仍然命中老品
    p = P(tags="26年改进", list_date=days_ago(10))
    assert is_new_product_basic(p, None, "19年前,18年前,26年改进,27年改进", NEW_TAGS_DEFAULT) is False


def test_new_tag_wins_over_old_tag():
    """同时命中新品与老品标签时，新品规则优先（前两条特例按顺序定论）"""
    p = P(tags="26年,19年前", list_date=days_ago(900))
    assert is_new_product_basic(p, None, "19年前", NEW_TAGS_DEFAULT) is True


def test_old_tag_beats_list_date():
    p = P(tags="19年前", list_date=days_ago(10))
    assert is_new_product_basic(p, None, "19年前", NEW_TAGS_DEFAULT) is False


def test_list_date_and_stage_fallback():
    assert is_new_product_basic(P(list_date=days_ago(100))) is True
    assert is_new_product_basic(P(list_date=days_ago(400))) is False
    # list_date 缺失时用 product_stage 兜底
    assert is_new_product_basic(P(stage="新品")) is True
    assert is_new_product_basic(P(stage="老品")) is False
    assert is_new_product_basic(P()) is False


def test_empty_rules_mean_no_special_hit():
    """三个特例参数全空 → 只看上架日期"""
    assert is_new_by_tags("26年", "") is False
    assert is_new_product_basic(P(tags="26年", list_date=days_ago(800)), None, "", "") is False


@pytest.mark.integration
def test_param_registered_on_settings_page():
    """「新品判定特例标签」要出现在自定义参数页（参数表已注册）"""
    with TestClient(app) as client:
        resp = client.get("/api/v1/config")
        assert resp.status_code == 200, resp.text
        items = resp.json()
        by_key = {i["key"]: i for i in items}
        assert "product_type_new_tags" in by_key, "新品判定特例标签未注册到参数表"
        assert "新品" in by_key["product_type_new_tags"]["description"]
        # 默认值就是需求里给的 26年,27年
        assert by_key["product_type_new_tags"]["default"] == "26年,27年"
        # 品名关键词参数说明里要写清「留空＝不生效」
        assert "留空" in by_key["new_product_name_keywords"]["description"]
