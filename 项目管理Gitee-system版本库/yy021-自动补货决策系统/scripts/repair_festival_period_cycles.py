# -*- coding: utf-8 -*-
"""把 festival_periods 的年份对齐到 festival_date 所在周期。

默认只检查；传 --apply 才写库。

用法：
  python -m scripts.repair_festival_period_cycles
  python -m scripts.repair_festival_period_cycles --apply
"""

from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import select

from app.database import async_session_factory
from app.models.festival_calendar import FestivalCalendar
from app.services.festival_lifecycle import (
    resolve_festival_cycle,
    serialize_festival_periods,
)


async def repair(apply: bool) -> dict:
    checked = changed = invalid = 0
    rows: list[dict] = []
    async with async_session_factory() as session:
        records = (
            await session.execute(
                select(FestivalCalendar).where(
                    FestivalCalendar.festival_periods.isnot(None),
                    FestivalCalendar.festival_periods != "[]",
                )
            )
        ).scalars().all()
        for record in records:
            checked += 1
            cycle = resolve_festival_cycle(record)
            if cycle.issues:
                invalid += 1
                rows.append({
                    "id": record.id,
                    "festival": record.festival,
                    "action": "skip",
                    "issues": list(cycle.issues),
                })
                continue
            if not cycle.periods_adjusted:
                continue
            normalized = serialize_festival_periods(cycle.periods)
            rows.append({
                "id": record.id,
                "festival": record.festival,
                "anchor": cycle.anchor_date.isoformat() if cycle.anchor_date else None,
                "before": record.festival_periods,
                "after": normalized,
                "action": "update",
            })
            changed += 1
            if apply:
                record.festival_periods = normalized
        if apply and changed:
            await session.commit()

    return {
        "apply": apply,
        "checked": checked,
        "changed": changed,
        "invalid": invalid,
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="实际写库；默认仅检查")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(repair(args.apply)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
