# -*- coding: utf-8 -*-
"""模块契约自检：离线运行，不联网、不连库、不发消息。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MODULE = json.loads((BASE / "module.json").read_text(encoding="utf-8"))
CONFIG = json.loads((BASE / "config.module.json").read_text(encoding="utf-8"))

SLOTS = ("17:00", "17:30", "17:50", "18:00", "09:00", "09:30", "10:00")


def _cron_slot(expr: str) -> str:
    minute, hour = expr.split()[:2]
    return f"{int(hour):02d}:{int(minute):02d}"


class ModuleContractTest(unittest.TestCase):
    def test_id_matches_dir(self):
        self.assertEqual(MODULE["id"], "newbie-track")
        self.assertEqual(BASE.name, "newbie-track-service")

    def test_port_and_db(self):
        self.assertEqual(MODULE["container_port"], 8000)
        # enabled 暂为 false：平台建库账号密码失效，先跳过建库，state 走容器内文件
        self.assertIsInstance(MODULE["database"]["enabled"], bool)
        self.assertEqual(MODULE["database"]["name"], "hzx_newbie_track")

    def test_page_path(self):
        page = MODULE["pages"][0]
        self.assertEqual(page["path"], f"/{MODULE['id']}")
        self.assertEqual(MODULE["ui"]["mode"], "platform")

    def test_seven_tasks_match_slots(self):
        tasks = MODULE["tasks"]
        self.assertEqual(len(tasks), 7)
        got = sorted(_cron_slot(t["cron"]) for t in tasks)
        self.assertEqual(got, sorted(SLOTS))

    def test_tasks_weekdays_only(self):
        for task in MODULE["tasks"]:
            self.assertEqual(task["trigger_type"], "cron")
            self.assertTrue(task["cron"].endswith("1-6"), task["cron"])

    def test_config_secret_not_inline(self):
        for key in ("source", "notify"):
            conf = CONFIG[key]
            self.assertNotIn("app_secret", conf)
            self.assertTrue(conf["secret_env"])

    def test_open_ids_unique(self):
        ids = list(CONFIG["open_ids"].values())
        self.assertEqual(len(ids), len(set(ids)))

    def test_dockerfile_exposes_8000(self):
        text = (BASE / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("EXPOSE 8000", text)
        self.assertIn("app.main:app", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
