"""Pure exact-name resolution against a tenant's portal user directory."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any


class UserNameResolutionError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ResolvedUserName:
    input_name: str
    normalized_name: str
    user_uid: int
    username: str
    display_name: str | None
    match_field: str


def normalize_user_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or "")).strip()
    return re.sub(r"\s+", " ", normalized).casefold()


def _resolve_names(
    requested_names: list[str],
    directory: list[dict[str, Any]],
    *,
    fields: tuple[str, ...],
    entity_label: str = "门户用户",
) -> list[ResolvedUserName]:
    """Resolve exact names; ambiguous or missing names fail as a batch."""
    cleaned_names = [str(name).strip() for name in requested_names if str(name).strip()]
    if not cleaned_names:
        return []
    normalized_names = [normalize_user_name(name) for name in cleaned_names]
    if len(normalized_names) != len(set(normalized_names)):
        raise UserNameResolutionError("duplicate_name", "user_names 不能包含重复姓名")

    aliases: dict[str, dict[str, list[dict[str, Any]]]] = {
        field: {}
        for field in fields
    }
    for row in directory:
        for field in fields:
            value = normalize_user_name(str(row.get(field) or ""))
            if value:
                aliases[field].setdefault(value, []).append(row)

    resolved: list[ResolvedUserName] = []
    missing: list[str] = []
    ambiguous: list[str] = []
    for input_name in cleaned_names:
        normalized = normalize_user_name(input_name)
        matched_field = ""
        candidates_by_uid: dict[int, dict[str, Any]] = {}
        for field in fields:
            field_candidates = aliases[field].get(normalized, [])
            for row in field_candidates:
                uid = int(row["user_uid"])
                if uid not in candidates_by_uid:
                    candidates_by_uid[uid] = row
                    if not matched_field:
                        matched_field = field
        if not candidates_by_uid:
            missing.append(input_name)
            continue
        if len(candidates_by_uid) > 1:
            ambiguous.append(input_name)
            continue
        row = next(iter(candidates_by_uid.values()))
        resolved.append(
            ResolvedUserName(
                input_name=input_name,
                normalized_name=normalized,
                user_uid=int(row["user_uid"]),
                username=str(row["username"]),
                display_name=(
                    str(row["display_name"])
                    if row.get("display_name")
                    else None
                ),
                match_field=matched_field,
            )
        )

    if ambiguous:
        raise UserNameResolutionError(
            "ambiguous_name",
            f"存在多个同名{entity_label}，无法按姓名唯一匹配："
            + "、".join(ambiguous),
        )
    if missing:
        raise UserNameResolutionError(
            "user_not_found",
            f"未找到以下{entity_label}：" + "、".join(missing),
        )
    return resolved


def resolve_user_names(
    requested_names: list[str],
    directory: list[dict[str, Any]],
) -> list[ResolvedUserName]:
    return _resolve_names(
        requested_names,
        directory,
        fields=("display_name", "username", "employee_name"),
        entity_label="门户用户",
    )


def resolve_employee_names(
    requested_names: list[str],
    directory: list[dict[str, Any]],
) -> list[ResolvedUserName]:
    """Resolve only confirmed employee real names to portal users."""
    return _resolve_names(
        requested_names,
        directory,
        fields=("employee_name",),
        entity_label="已确认员工",
    )
