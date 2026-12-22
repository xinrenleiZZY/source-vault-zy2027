"""列表解析与严重度判定的单元测试（核心域，TS-1/TS-3）。"""

from __future__ import annotations

from app.columns import (
    normalize_columns,
    normalize_rows,
    outstanding_count,
    parse_number,
    severity,
    summarize,
)
from app.messages import regroup


def test_parse_number_extracts_value_from_fee_text() -> None:
    assert parse_number("$110.40 in fees") == 110.40
    assert parse_number("7.26%") == 7.26
    assert parse_number(" All defects resolved") is None


def test_outstanding_count_parses_and_defaults_to_zero() -> None:
    assert outstanding_count("6 Outstanding defects") == 6
    assert outstanding_count("1 Outstanding defect") == 1
    assert outstanding_count("No defects, great job!") == 0


def test_severity_thresholds() -> None:
    assert severity("1.28%", "6 Outstanding defects", warn=0.5, high=1.0) == "high"
    assert severity("0.24%", "2 Outstanding defects", warn=0.5, high=1.0) == "warn"
    assert severity("0.00%", "No defects, great job!", warn=0.5, high=1.0) == "good"
    assert severity("", "", warn=0.5, high=1.0) == "unknown"


def test_severity_upgrades_good_to_warn_when_outstanding_present() -> None:
    # 缺陷率很低但仍有未决缺陷 → 升档到关注
    assert severity("0.10%", "3 Outstanding defects", warn=0.5, high=1.0) == "warn"


def test_normalize_rows_supports_matrix_and_dict() -> None:
    cols = normalize_columns(None)
    matrix = normalize_rows([["店铺A", "运营A", "指标1", "1.28%", "APR 1%", "6 Outstanding defects", "$10.00 in fees"]], cols)
    assert matrix[0]["account"] == "店铺A"
    assert matrix[0]["severity"] == "high"
    assert matrix[0]["fee_amount"] == 10.0

    dict_rows = normalize_rows([{"店铺": "店铺B", "运营": "运营B", "缺陷率": "0.10%"}], cols)
    assert dict_rows[0]["account"] == "店铺B"
    assert dict_rows[0]["operator"] == "运营B"
    # 0.10% 低于关注阈值 0.5%，且没有未决缺陷状态 → 判定为正常
    assert dict_rows[0]["severity"] == "good"


def test_normalize_rows_skips_empty_rows() -> None:
    cols = normalize_columns(None)
    items = normalize_rows([["", "", "", "", "", "", ""], None], cols)
    assert items == []


def test_summarize_totals_match_inputs() -> None:
    cols = normalize_columns(None)
    items = normalize_rows(
        [
            ["店铺A", "运营A", "指标1", "1.28%", "APR 6.83%", "6 Outstanding defects", "$110.40 in fees"],
            ["店铺A", "运营A", "指标2", "0.24%", "APR 25.00%", "2 Outstanding defects", "$32.38 in fees"],
            ["店铺B", "运营B", "指标3", "7.26%", "APR 23.57%", " All defects resolved", "$0.00 in fees"],
        ],
        cols,
    )
    result = summarize(items, regroup(items))
    assert result["row_count"] == 3
    assert result["account_count"] == 2
    assert result["fee_total"] == 142.78
    assert result["outstanding_total"] == 8
    assert result["severity"]["high"] == 2
