"""Read-only audit for duplicate, near-synonym and naming issues."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations
from typing import Any, Iterable

from ..utils.sheet_cells import cell_text, fill_merges, is_blank_level
from ..utils.text_normalize import norm_key, normalize, strip_words
from .naming import check_naming
from .ruleset import Ruleset, apply_aliases
from .taxonomy_index import _header_positions

__all__ = ["AuditFinding", "AuditReport", "audit_taxonomy"]

_QTY_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:件套|个装|pcs?|packs?|套|件|个|条|张|卷|片|只|对|包|颗|支|款)",
    re.I,
)
_VERSION_RE = re.compile(r"\d+\s*(?:版|代)", re.I)


@dataclass(frozen=True)
class CategoryRow:
    row_no: int
    level1: str
    level2: str = ""
    level3: str = ""

    def label(self) -> str:
        return " > ".join(part for part in (self.level1, self.level2, self.level3) if part)


@dataclass(frozen=True)
class AuditFinding:
    row_no: int
    level: str
    category: str
    issue_type: str
    severity: str
    detail: str
    reference_rows: str = ""
    suggestion: str = ""


@dataclass(frozen=True)
class AuditReport:
    category_rows: int
    findings: tuple[AuditFinding, ...]

    @property
    def duplicate_count(self) -> int:
        return sum(item.issue_type == "精确重复" for item in self.findings)

    @property
    def synonym_count(self) -> int:
        return sum("近义" in item.issue_type for item in self.findings)

    @property
    def naming_count(self) -> int:
        return sum(item.issue_type == "命名规范" for item in self.findings)


def _category_rows(clients: Any) -> tuple[CategoryRow, ...]:
    document = clients.reader.read(clients.table_url)
    table = document.tables[0]
    grid = [list(row) for row in table.values]
    fill_merges(grid, (table.metadata or {}).get("merges") or [])
    cols = _header_positions(grid)
    rows: list[CategoryRow] = []
    for index in range(2, len(grid)):
        row = grid[index]
        level1_raw = row[cols["level1"]]
        if is_blank_level(level1_raw):
            continue
        level1 = cell_text(level1_raw)
        rows.append(
            CategoryRow(
                row_no=index + 1,
                level1=level1,
                level2=(
                    ""
                    if is_blank_level(row[cols["level2"]])
                    else cell_text(row[cols["level2"]])
                ),
                level3=(
                    ""
                    if is_blank_level(row[cols["level3"]])
                    else cell_text(row[cols["level3"]])
                ),
            )
        )
    return tuple(rows)


def _rejected_pairs(rules: Ruleset) -> set[frozenset[str]]:
    pairs: set[frozenset[str]] = set()
    for item in rules.synonyms.get("rejected", []):
        pairs.add(frozenset((norm_key(str(item.get("a", ""))), norm_key(str(item.get("b", ""))))))
    return pairs


def _family_pairs(rules: Ruleset) -> set[frozenset[str]]:
    pairs: set[frozenset[str]] = set()
    for item in rules.synonyms.get("same_family_not_synonym", []):
        names = [norm_key(str(name)) for name in item.get("members", [])]
        for left, right in combinations(names, 2):
            if left and right:
                pairs.add(frozenset((left, right)))
    return pairs


def _canonical(name: str, rules: Ruleset) -> tuple[str, tuple[str, ...]]:
    text = normalize(_VERSION_RE.sub("", name)).replace("纸质", "纸")
    quantities = tuple(_QTY_RE.findall(text))
    body = _QTY_RE.sub("", text)
    body = apply_aliases(body, rules.alias_map)
    return norm_key(body), quantities


def _same_theme_or_color(a: str, b: str, rules: Ruleset) -> bool:
    noise = list(rules.classifier.get("theme_words", [])) + list(
        rules.classifier.get("color_words", [])
    )
    return bool(noise) and norm_key(strip_words(a, noise)) == norm_key(strip_words(b, noise))


def _size_signature(name: str, rules: Ruleset) -> tuple[str, ...]:
    """Return explicit size-tier words found in a category name."""
    text = normalize(name)
    return tuple(
        sorted(
            str(word)
            for word in rules.classifier.get("size_words", [])
            if normalize(str(word)) in text
        )
    )


def _same_except_size(a: str, b: str, rules: Ruleset) -> bool:
    """Whether two names differ only by size tier."""
    size_words = rules.classifier.get("size_words", [])
    return bool(size_words) and norm_key(strip_words(a, size_words)) == norm_key(
        strip_words(b, size_words)
    )


def _synonym_findings(
    rows: tuple[CategoryRow, ...], rules: Ruleset
) -> list[AuditFinding]:
    groups: dict[tuple[str, ...], dict[str, list[int]]] = {}
    for row in rows:
        path = (row.level1, row.level2, row.level3)
        for level, name, parent in (
            ("一级", row.level1, ()),
            ("二级", row.level2, (row.level1,)),
            ("三级", row.level3, (row.level1, row.level2)),
        ):
            if name:
                groups.setdefault((level, *parent), {}).setdefault(name, []).append(row.row_no)
    rejected = _rejected_pairs(rules)
    family = _family_pairs(rules)
    findings: list[AuditFinding] = []
    for names in groups.values():
        for left, right in combinations(sorted(names), 2):
            key_left, qty_left = _canonical(left, rules)
            key_right, qty_right = _canonical(right, rules)
            if not key_left or not key_right:
                continue
            pair = frozenset((norm_key(left), norm_key(right)))
            if pair in rejected or pair in family:
                continue
            if (
                _size_signature(left, rules) != _size_signature(right, rules)
                and _same_except_size(left, right, rules)
            ):
                continue
            if key_left == key_right and qty_left != qty_right:
                continue
            confidence = (
                1.0
                if key_left == key_right
                else SequenceMatcher(None, key_left, key_right).ratio()
            )
            if _same_theme_or_color(left, right, rules):
                issue_type = "主题/颜色差异"
            elif confidence >= 0.82:
                issue_type = "近义疑似"
            else:
                continue
            findings.append(
                AuditFinding(
                    row_no=names[right][0],
                    level="同级",
                    category=f"{left} / {right}",
                    issue_type=issue_type,
                    severity="warning",
                    detail=f"同一父级下名称相似度 {confidence:.2f}，请人工确认是否应合并。",
                    reference_rows="、".join(str(item) for item in names[left]),
                )
            )
    return findings


def _duplicate_findings(rows: tuple[CategoryRow, ...]) -> list[AuditFinding]:
    groups: dict[tuple[str, str, str], list[int]] = {}
    labels: dict[tuple[str, str, str], str] = {}
    for row in rows:
        key = (norm_key(row.level1), norm_key(row.level2), norm_key(row.level3))
        groups.setdefault(key, []).append(row.row_no)
        labels[key] = row.label()
    findings: list[AuditFinding] = []
    for key, row_numbers in groups.items():
        if len(row_numbers) < 2:
            continue
        findings.append(
            AuditFinding(
                row_no=row_numbers[0],
                level="完整路径",
                category=labels[key],
                issue_type="精确重复",
                severity="error",
                detail=f"同一完整类目路径出现 {len(row_numbers)} 次。",
                reference_rows="、".join(str(item) for item in row_numbers[1:]),
                suggestion="保留一条，其余交人工确认后删除。",
            )
        )
    return findings


def _naming_findings(
    rows: Iterable[CategoryRow], rules: Ruleset
) -> list[AuditFinding]:
    findings: list[AuditFinding] = []
    for row in rows:
        for level, name, core in (
            ("二级", row.level2, row.level1),
            ("三级", row.level3, row.level2 or row.level1),
        ):
            if not name:
                continue
            for issue in check_naming(name, core_word=core, rules=rules):
                findings.append(
                    AuditFinding(
                        row_no=row.row_no,
                        level=level,
                        category=name,
                        issue_type="命名规范",
                        severity="error",
                        detail=issue.message,
                    )
                )
    return findings


def audit_taxonomy(clients: Any, rules: Ruleset) -> AuditReport:
    """Audit the full online taxonomy without modifying it."""
    rows = _category_rows(clients)
    findings = [
        *_duplicate_findings(rows),
        *_synonym_findings(rows, rules),
        *_naming_findings(rows, rules),
    ]
    findings.sort(key=lambda item: (item.row_no, item.issue_type, item.detail))
    return AuditReport(category_rows=len(rows), findings=tuple(findings))


def audit_data(report: AuditReport) -> dict[str, Any]:
    """Build platform result fields and table rows."""
    findings = [
        {
            "row_no": item.row_no,
            "level": item.level,
            "category": item.category,
            "issue_type": item.issue_type,
            "severity": item.severity,
            "detail": item.detail,
            "reference_rows": item.reference_rows,
            "suggestion": item.suggestion,
        }
        for item in report.findings
    ]
    return {
        "audited_categories": report.category_rows,
        "duplicates": report.duplicate_count,
        "synonym_issues": report.synonym_count,
        "naming_issues": report.naming_count,
        "audit_issues": len(findings),
        "audit_findings": findings,
    }
