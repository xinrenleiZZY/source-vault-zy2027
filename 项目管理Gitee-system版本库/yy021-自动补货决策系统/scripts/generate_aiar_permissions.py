"""生成门户 aiar 权限点导入清单。"""

from __future__ import annotations

import json
from pathlib import Path

from app.permissions import (
    FUNCTION_PERMISSIONS,
    PAGE_PERMISSIONS,
    portal_permission_code,
)


def main() -> None:
    permissions = []
    for sort_order, item in enumerate((*PAGE_PERMISSIONS, *FUNCTION_PERMISSIONS), start=10):
        code = portal_permission_code(item.key)
        resource = code.split(":")[1]
        action = code.split(":")[2]
        permissions.append(
            {
                "code": code,
                "name": item.label,
                "type": "menu" if item.kind == "page" else "api",
                "resource": resource,
                "action": action,
                "description": item.description or f"自动补货决策系统 · {item.group} · {item.label}",
                "sort_order": sort_order,
            }
        )

    payload = {
        "schema_version": "1.0",
        "app_code": "aiar",
        "app_name": "自动补货决策系统",
        "permissions": permissions,
    }
    output = Path(__file__).resolve().parents[1] / "docs" / "aiar-permissions.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(permissions)} permissions to {output}")


if __name__ == "__main__":
    main()
