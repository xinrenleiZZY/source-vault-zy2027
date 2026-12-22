"""生成门户 aiar 角色初始权限映射。"""

from __future__ import annotations

import json
from pathlib import Path

from app.permissions import DEFAULT_TEMPLATE_PERMISSIONS, PORTAL_PERMISSION_CODE_MAP


ROLE_TARGETS = {
    "admin": {"role_id": 1, "level": "admin"},
    "department_manager": {"role_id": 86, "level": "admin"},
    "executive": {"role_id": 16, "level": "viewer"},
    "gm": {"role_id": 3, "level": "viewer"},
    "it": {"role_id": 6, "level": "data_ops"},
    "position_amazon_operations": {"role_id": 68, "level": "operator"},
    "employee": {"role_id": 2, "level": "guest"},
}


def main() -> None:
    roles = []
    for role_code, target in ROLE_TARGETS.items():
        local_keys = DEFAULT_TEMPLATE_PERMISSIONS[target["level"]]
        roles.append(
            {
                "role_code": role_code,
                "role_id": target["role_id"],
                "level": target["level"],
                "permission_codes": sorted(PORTAL_PERMISSION_CODE_MAP[key] for key in local_keys),
            }
        )
    output = Path(__file__).resolve().parents[1] / "docs" / "aiar-role-permissions.json"
    output.write_text(
        json.dumps({"app_code": "aiar", "roles": roles}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {len(roles)} role mappings to {output}")


if __name__ == "__main__":
    main()
