from pathlib import Path

from app.services import config_service


ROOT = Path(__file__).resolve().parents[1]
BOOT_CSS = ROOT / "web" / "src" / "components" / "StartupBoot.module.css"
BOOT_TSX = ROOT / "web" / "src" / "components" / "StartupBoot.tsx"


def test_startup_animation_uses_current_warm_visual_tokens():
    css = BOOT_CSS.read_text(encoding="utf-8")
    assert "#e5e3df" in css
    assert "#0a0a0a" in css
    assert "#0f8f5f" in css
    assert "#050a12" not in css
    assert "#3ddc97" not in css


def test_startup_animation_keeps_full_timeline_and_role_scene():
    source = BOOT_TSX.read_text(encoding="utf-8")
    assert '"role"' in source
    assert "animateMotion" in source
    assert "6400" in source
    assert "1990" in source
    assert 'style: "full"' in source
    css = BOOT_CSS.read_text(encoding="utf-8")
    assert "waveTrace" in css
    assert "ecgTrace" in css


def test_startup_animation_defaults_to_full_style():
    default, _description, value_type = config_service.PARAM_DEFS[
        "startup_animation_style"
    ]
    assert default == "full"
    assert value_type == "str"
