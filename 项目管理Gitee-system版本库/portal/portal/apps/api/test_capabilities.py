"""能力清单（帮助）离线测试。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services import capabilities as caps  # noqa: E402


def test_catalog_categories_and_examples():
    keys = [c["key"] for c in caps.CATEGORIES]
    assert keys == [
        "decision", "product", "profit", "quality", "basic",
        "monitor", "portal", "lingxing", "general",
    ]
    for c in caps.CATEGORIES:
        assert c["name"] and c["items"]
        for it in c["items"]:
            assert it["name"] and it["desc"] and it["examples"], it


def test_build_catalog_filters():
    assert len(caps.build_catalog()) == len(caps.CATEGORIES)
    only = caps.build_catalog("decision")
    assert len(only) == 1 and only[0]["name"] == "运营决策"
    # 中文分类名也能过滤
    assert caps.build_catalog("成本与利润")[0]["key"] == "profit"


def test_find_category_from_help_phrase():
    assert caps.find_category("运营决策类帮助") == "decision"
    assert caps.find_category("成本与利润相关帮助") == "profit"
    assert caps.find_category("帮助") is None


def test_match_help():
    assert caps.match_help("帮助")
    assert caps.match_help("运营决策类帮助")
    assert caps.match_help("你会什么")
    assert caps.match_help("数据源状态")
    # 业务问题不能被误判成帮助
    assert not caps.match_help("今天采购日报")
    assert not caps.match_help("帮我写一封请假邮件")
    assert not caps.match_help("B076CD95WM 现在要不要补货")


if __name__ == "__main__":
    import traceback

    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except Exception:
            failed += 1
            print(f"[FAIL] {fn.__name__}")
            traceback.print_exc()
    print(f"\n{len(fns) - failed}/{len(fns)} 通过")
    sys.exit(1 if failed else 0)
