from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import CompanyApiConfig


@dataclass(slots=True)
class CompanyEmployee:
    employee_id: str | None
    employee_no: str | None
    open_id: str
    name: str | None
    template_name_text: str | None
    name_lookup_source: str | None
    company_id: str | None
    status: str | None


def _get_path(payload: Any, path: str) -> Any:
    if not path:
        return payload
    current = payload
    for part in path.split("."):
        match = re.fullmatch(r"([^\[]+)(?:\[(\d+)\])?", part)
        if not match:
            raise ValueError(f"invalid mapping path segment: {part}")
        key, index = match.groups()
        if not isinstance(current, dict) or key not in current:
            raise KeyError(f"mapping path not found: {path}")
        current = current[key]
        if index is not None:
            current = current[int(index)]
    return current


def _get_optional(payload: Any, path: str) -> Any:
    if not path:
        return None
    try:
        return _get_path(payload, path)
    except KeyError:
        return None


class CompanyIdentityClient:
    def __init__(self, config: CompanyApiConfig):
        self.config = config

    def fetch_employees(self) -> list[CompanyEmployee]:
        headers = {"Accept": "application/json", **self.config.extra_headers}
        if self.config.auth.type in {"BEARER", "HEADER"}:
            if not self.config.auth.token_env:
                raise ValueError("company API auth token_env is required")
            token = os.environ.get(self.config.auth.token_env)
            if not token:
                raise ValueError(
                    f"environment variable {self.config.auth.token_env} is missing"
                )
            headers[self.config.auth.header_name] = (
                f"{self.config.auth.value_prefix}{token}"
            )

        employees: list[CompanyEmployee] = []
        seen_open_ids: set[str] = set()
        offset = 0
        mapping = self.config.response
        while True:
            query = urllib.parse.urlencode(
                {"offset": offset, "limit": self.config.page_size}
            )
            url = (
                self.config.base_url.rstrip("/")
                + "/"
                + self.config.employees_path.lstrip("/")
                + "?"
                + query
            )
            data = b"{}" if self.config.method == "POST" else None
            request = urllib.request.Request(
                url,
                data=data,
                headers=headers,
                method=self.config.method,
            )
            try:
                with urllib.request.urlopen(
                    request,
                    timeout=self.config.timeout_seconds,
                ) as response:
                    raw = response.read()
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                raise RuntimeError(
                    f"company identity API returned HTTP {exc.code}: {body[:500]}"
                ) from exc
            except urllib.error.URLError as exc:
                raise RuntimeError(
                    f"cannot reach company identity API: {exc}"
                ) from exc

            payload = json.loads(raw.decode("utf-8"))
            items = _get_path(payload, mapping.items_path)
            if not isinstance(items, list):
                raise ValueError("company API response items must be a list")
            for item in items:
                employee = self._parse_employee(item, seen_open_ids)
                if employee:
                    employees.append(employee)
            total = int(payload.get("total", len(employees)))
            page_limit = int(payload.get("limit", self.config.page_size))
            offset += len(items)
            if not items or offset >= total or len(items) < page_limit:
                break
        return employees

    def _parse_employee(
        self,
        item: dict,
        seen_open_ids: set[str],
    ) -> CompanyEmployee | None:
        mapping = self.config.response
        open_id = str(_get_optional(item, mapping.open_id_field) or "").strip()
        if not open_id:
            return None
        if open_id in seen_open_ids:
            raise ValueError(f"duplicate open_id returned by company API: {open_id}")
        status = str(_get_optional(item, mapping.status_field) or "").strip()
        if (
            self.config.active_statuses
            and status
            and status not in self.config.active_statuses
        ):
            return None
        expected_prefixes = self.config.expected_open_id_prefixes
        if expected_prefixes and not any(
            open_id.startswith(prefix) for prefix in expected_prefixes
        ):
            raise ValueError(
                f"value {open_id!r} does not match expected open_id prefixes "
                f"{expected_prefixes}; verify user_id_type"
            )
        seen_open_ids.add(open_id)

        def required_or_none(path: str) -> str | None:
            value = _get_optional(item, path)
            if value in (None, ""):
                return None
            return str(value).strip() or None

        return CompanyEmployee(
            employee_id=required_or_none(mapping.employee_id_field),
            employee_no=required_or_none(mapping.employee_no_field),
            open_id=open_id,
            name=required_or_none(mapping.name_field),
            template_name_text=required_or_none(mapping.template_name_text_field),
            name_lookup_source=required_or_none(mapping.name_lookup_source_field),
            company_id=required_or_none(mapping.company_id_field),
            status=status or None,
        )
