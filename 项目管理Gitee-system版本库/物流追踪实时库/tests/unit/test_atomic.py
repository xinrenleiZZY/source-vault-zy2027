"""原子写测试（CR-8.2）。"""

from __future__ import annotations

from pathlib import Path

from app.utils.atomic import append_line, atomic_write_text


def test_atomic_write_replaces_content(tmp_path: Path) -> None:
    target = tmp_path / "stop" / "STOP_WATCHDOG"
    atomic_write_text(target, "first\n")
    assert target.read_text(encoding="utf-8") == "first\n"
    atomic_write_text(target, "second\n")
    assert target.read_text(encoding="utf-8") == "second\n"
    leftovers = [p.name for p in target.parent.iterdir() if p.name != target.name]
    assert leftovers == []


def test_append_line_adds_newline(tmp_path: Path) -> None:
    target = tmp_path / "watchdog.log"
    append_line(target, "line-1")
    append_line(target, "line-2")
    assert target.read_text(encoding="utf-8").splitlines() == ["line-1", "line-2"]
