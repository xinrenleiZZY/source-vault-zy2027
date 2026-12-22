"""成本表包装规格按品名匹配。"""

from types import SimpleNamespace

from app.services.product_spec_sync import (
    build_name_spec_index,
    build_name_spec_sources,
    choose_spec,
    normalize_product_name,
)


def test_normalize_product_name_ignores_case_space_and_punctuation():
    assert normalize_product_name(" Moon Boat-EA 万圣节套装 25版 ") == "moonboatea万圣节套装25版"
    assert normalize_product_name("ＭＯＯＮ　ＢＯＡＴ") == "moonboat"


def test_name_index_matches_unique_dimensions_and_weight():
    rows = [
        SimpleNamespace(
            product_name="示例产品-A",
            cg_package_length=30,
            cg_package_width=20,
            cg_package_height=5,
            cg_product_gross_weight=250,
            cg_box_pcs=10,
            cg_box_weight=0,
        ),
        SimpleNamespace(
            product_name="示例产品 A",
            cg_package_length=30,
            cg_package_width=20,
            cg_package_height=5,
            cg_product_gross_weight=250,
            cg_box_pcs=10,
            cg_box_weight=0,
        ),
    ]
    dimensions, weights = build_name_spec_index(rows)
    dims, weight, ambiguous = choose_spec("示例产品A", dimensions, weights)
    assert dims == (30.0, 20.0, 5.0)
    assert weight == 0.25
    assert ambiguous is False


def test_same_name_with_different_dimensions_is_rejected():
    rows = [
        SimpleNamespace(
            product_name="同名产品",
            cg_package_length=30,
            cg_package_width=20,
            cg_package_height=5,
            cg_product_gross_weight=0,
            cg_box_pcs=0,
            cg_box_weight=0,
        ),
        SimpleNamespace(
            product_name="同名产品",
            cg_package_length=40,
            cg_package_width=30,
            cg_package_height=6,
            cg_product_gross_weight=0,
            cg_box_pcs=0,
            cg_box_weight=0,
        ),
    ]
    dimensions, weights = build_name_spec_index(rows)
    dims, weight, ambiguous = choose_spec("同名产品", dimensions, weights)
    assert dims is None
    assert weight is None
    assert ambiguous is True


def test_name_index_keeps_direct_and_box_weight_as_separate_sources():
    rows = [
        SimpleNamespace(
            product_name="Moon Boat-EA七彩扇花组合套装主体-扇花+说明书+螺旋旗帜配件23版",
            cg_package_length=30,
            cg_package_width=24.5,
            cg_package_height=1.5,
            cg_product_gross_weight=435,
            cg_box_pcs=48,
            cg_box_weight=21.6,
        )
    ]

    dimensions, direct_weights, box_weights = build_name_spec_sources(rows)
    name = normalize_product_name(rows[0].product_name)

    assert dimensions[name] == {(30.0, 24.5, 1.5)}
    assert direct_weights[name] == {0.435}
    assert box_weights[name] == {0.45}
