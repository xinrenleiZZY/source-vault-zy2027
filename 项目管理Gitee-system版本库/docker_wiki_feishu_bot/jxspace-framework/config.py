"""
JXSpace-定时唤醒 配置文件
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

JXSPACE_STORAGE_ROOT = Path(__file__).resolve().parent.parent
if str(JXSPACE_STORAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(JXSPACE_STORAGE_ROOT))

import jxspace_storage

# ===== 应用信息 =====
APP_NAME = "JXSpace-定时唤醒"
VERSION = "V5.2.0"
DEVELOPER = "IT-钟"
PHONE = "18072740843"

# ===== 路径 =====
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
SETTINGS_PATH = jxspace_storage.path("framework", "settings.json", local_root=BASE_DIR)
BACKUP_DIR = jxspace_storage.path("framework", "backup", local_root=BASE_DIR)
TASKS_FILE = jxspace_storage.path("framework", "tasks.json", local_root=BASE_DIR)

# ===== 默认值 =====
DEFAULT_THEME = "light"  # light / dark

# ===== 设置持久化 =====
def load_settings():
    """加载持久化设置"""
    defaults = {
        "theme": DEFAULT_THEME,
        "auto_update": True,
        "update_source": "auto",
        "err_report": False,
        "err_email": "2787326121@qq.com",
        "pinned_tasks": [],  # 添加到首页的任务ID列表
        "bot_accounts": [],  # [{"id":"...","name":"...","app_id":"...","app_secret":"...","open_id":"..."}]
        "chats": [],         # [{"id":"...","name":"...","chat_id":"..."}]
        "users": [],         # [{"id":"...","name":"...","open_id":"..."}]
    }
    if SETTINGS_PATH.exists():
        try:
            with SETTINGS_PATH.open('r', encoding='utf-8') as f:
                saved = json.load(f)
                defaults.update(saved)
        except:
            pass
    return defaults

def save_settings(settings: dict):
    """保存持久化设置（合并写入，避免覆盖其他模块的设置）"""
    try:
        # 先读取现有数据，合并后再写入
        existing = {}
        if SETTINGS_PATH.exists():
            try:
                with SETTINGS_PATH.open('r', encoding='utf-8') as f:
                    existing = json.load(f)
            except:
                pass
        existing.update(settings)
        with SETTINGS_PATH.open('w', encoding='utf-8') as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[config] 保存设置失败: {e}")


def backup_config_files():
    """备份配置信息文件到 backup 文件夹
    命名格式: XXX_YYYY-MM-DD
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")
    files_to_backup = {
        SETTINGS_PATH: f"settings_{date_str}.json",
        TASKS_FILE: f"tasks_{date_str}.json",
    }
    copied = 0
    for src, dst_name in files_to_backup.items():
        if src.exists():
            try:
                destination = BACKUP_DIR / dst_name
                destination.write_bytes(src.read_bytes())
                copied += 1
            except Exception as e:
                print(f"[config] 备份 {src} 失败: {e}")
    return copied


def clean_old_backups(max_days: int = 30):
    """清理超过 max_days 天的备份文件"""
    if not BACKUP_DIR.exists():
        return
    now = datetime.now()
    for fpath in BACKUP_DIR.iterdir():
        if fpath.is_file():
            try:
                mtime = datetime.fromtimestamp(fpath.stat().st_mtime)
                if (now - mtime).days > max_days:
                    fpath.unlink()
            except:
                pass


def _is_valid_json_file(filepath: str) -> bool:
    """验证文件是否为合法的 JSON 格式"""
    try:
        with filepath.open('r', encoding='utf-8') as f:
            json.load(f)
        return True
    except (json.JSONDecodeError, IOError, UnicodeDecodeError):
        return False


def _get_latest_backup(prefix: str):
    """获取 backup 目录中指定前缀的最新备份文件路径"""
    if not BACKUP_DIR.exists():
        return None
    files = [f for f in BACKUP_DIR.iterdir()
             if f.name.startswith(prefix) and f.name.endswith(".json")]
    if not files:
        return ""
    files.sort(key=lambda item: item.name, reverse=True)
    return files[0]


def restore_from_backup() -> tuple:
    """从 backup 目录恢复数据
    合并逻辑：
      - 若当前文件不存在或损坏，直接用备份文件
      - 若当前文件存在且有效，合并备份中的数据（备份优先覆盖）
    返回: (success: bool, message: str)
    """
    results = []
    files_to_restore = [
        ("settings", SETTINGS_PATH),
        ("tasks", TASKS_FILE),
    ]
    for prefix, current_path in files_to_restore:
        backup_path = _get_latest_backup(prefix)
        if not backup_path:
            results.append(f"❌ {prefix}: 未找到备份文件")
            continue
        if not _is_valid_json_file(backup_path):
            results.append(f"❌ {prefix}: 备份文件格式无效")
            continue

        current_exists = current_path.exists() and _is_valid_json_file(current_path)
        try:
            with backup_path.open('r', encoding='utf-8') as f:
                backup_data = json.load(f)

            if current_exists:
                with current_path.open('r', encoding='utf-8') as f:
                    current_data = json.load(f)
                # 合并：备份数据覆盖当前数据(列表合并去重，字典深度更新)
                if isinstance(backup_data, dict) and isinstance(current_data, dict):
                    merged = {**current_data, **backup_data}
                elif isinstance(backup_data, list) and isinstance(current_data, list):
                    # 列表合并去重（按 id 字段去重）
                    ids = {item.get("id") for item in current_data if isinstance(item, dict)}
                    merged = list(current_data)
                    for item in backup_data:
                        if isinstance(item, dict) and item.get("id") not in ids:
                            merged.append(item)
                            ids.add(item["id"])
                else:
                    merged = backup_data

                with current_path.open('w', encoding='utf-8') as f:
                    json.dump(merged, f, ensure_ascii=False, indent=2)
                results.append(f"✅ {prefix}: 已合并备份数据（{backup_path.name}）")
            else:
                # 当前文件不存在或损坏，直接拷贝备份
                current_path.write_bytes(backup_path.read_bytes())
                results.append(f"✅ {prefix}: 已从备份恢复（{backup_path.name}）")
        except Exception as e:
            results.append(f"❌ {prefix}: 恢复失败 - {e}")

    success_count = sum(1 for r in results if r.startswith("✅"))
    msg = "\n".join(results)
    return success_count > 0, msg
