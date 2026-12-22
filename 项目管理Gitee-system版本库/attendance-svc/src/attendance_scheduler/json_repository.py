from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from .models import (
    AppConfig,
    CompanyDocument,
    DataBundle,
    DepartmentDocument,
    EmployeeDocument,
    HolidayDocument,
    OverrideDocument,
    RuleDocument,
    ShiftDocument,
    TemplateDocument,
)


T = TypeVar("T", bound=BaseModel)


DEFINITIONS = {
    "config": ("配置.json", AppConfig),
    "companies": ("公司.json", CompanyDocument),
    "departments": ("部门.json", DepartmentDocument),
    "employees": ("人员.json", EmployeeDocument),
    "shifts": ("班次.json", ShiftDocument),
    "rules": ("排班规则.json", RuleDocument),
    "holidays": ("节假日.json", HolidayDocument),
    "overrides": ("人工调整.json", OverrideDocument),
    "templates": ("导出模板.json", TemplateDocument),
}


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


class JsonRepository:
    def __init__(self, root: Path | str):
        self.root = Path(root)

    def _load(self, key: str, model: type[T]) -> T:
        filename, _ = DEFINITIONS[key]
        path = self.root / filename
        if not path.exists():
            raise FileNotFoundError(
                f"missing {path}; run `python -m attendance_scheduler bootstrap` first"
            )
        return model.model_validate(_read_json(path))

    def load(self) -> DataBundle:
        manifest_path = self.root / "数据源清单.json"
        manifest = _read_json(manifest_path) if manifest_path.exists() else {}
        return DataBundle(
            config=self._load("config", AppConfig),
            companies=self._load("companies", CompanyDocument),
            departments=self._load("departments", DepartmentDocument),
            employees=self._load("employees", EmployeeDocument),
            shifts=self._load("shifts", ShiftDocument),
            rules=self._load("rules", RuleDocument),
            holidays=self._load("holidays", HolidayDocument),
            overrides=self._load("overrides", OverrideDocument),
            templates=self._load("templates", TemplateDocument),
            source_manifest=manifest,
        )
