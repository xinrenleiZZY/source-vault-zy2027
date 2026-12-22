"""
飞书群消息监听 - 提取 @机器人 + "记录品名：" 的消息
自动查领星补全 SKU / 产品类型，合并到云文档

流程:
  1. 收到群消息 → 解析品名 + 价格
  2. 调用领星 API 查询 SKU 和 is_combo
  3. 读取飞书电子表格现有数据
  4. 按品名合并（更新已有行，追加新行）
  5. 写入 cg_wiki_sheet.json
  6. 调用 import_cg_work.py 导入云文档

用法:
    pip install lark-oapi
    python record_product.py
"""

import json
import os
import queue
import re
import subprocess
import sys
from datetime import datetime

import requests
from dotenv import load_dotenv
from lark_oapi import EventDispatcherHandler, LogLevel
from lark_oapi.api.im.v1.model.p2_im_message_receive_v1 import P2ImMessageReceiveV1
from lark_oapi.ws import Client as WSClient

import jxspace_storage
from feishu_api_bot import (
    add_reaction,
    get_tenant_access_token,
    send_file,
    send_text,
    upload_file,
)
from feishu_client import FeishuClient
from scrape_lingxing import (
    LingxingUnavailableError,
    search_product,
)
from scrape_lingxing import load_config as load_lx_config

load_dotenv()

ENV_APP_ID = os.getenv("FEISHU_APP_ID", "").strip()
ENV_APP_SECRET = os.getenv("FEISHU_APP_SECRET", "")
DEFAULT_BOT_APP_ID = "cli_aa63224f03381d0f"
DEFAULT_BOT_USER_ID = "ou_2b85c964e6689224c2c4973d758a8ab7"
_DATA_DIR = os.getenv("MONITOR_DATA_DIR", os.path.dirname(__file__))
os.makedirs(_DATA_DIR, exist_ok=True)
_DATA_ROOT = os.getenv("JXSPACE_MONITOR_LOCAL_DATA_DIR", _DATA_DIR)

# 从 settings.json 读取发送人 ID（Web 设置页可配置）
_settings_path = jxspace_storage.path(
    "framework",
    "settings.json",
    local_root=os.path.join(os.path.dirname(__file__), "jxspace-framework"),
)
try:
    _saved = json.loads(_settings_path.read_text(encoding="utf-8"))
except Exception:
    _saved = {}


def _find_bot_account(app_id: str) -> dict:
    for account in _saved.get("bot_accounts", []):
        if not isinstance(account, dict):
            continue
        if str(account.get("app_id", "")).strip() == app_id:
            return account
    return {}


BOT_APP_ID = str(
    _saved.get("bot_app_id") or ENV_APP_ID or DEFAULT_BOT_APP_ID
).strip()
_bot_account = _find_bot_account(BOT_APP_ID)
APP_ID = BOT_APP_ID
APP_SECRET = (
    (ENV_APP_SECRET if APP_ID == ENV_APP_ID else "")
    or str(_bot_account.get("app_secret", ""))
    or (ENV_APP_SECRET if not _bot_account else "")
)
BOT_USER_ID = str(
    _saved.get("bot_user_id")
    or _bot_account.get("open_id")
    or (DEFAULT_BOT_USER_ID if APP_ID == DEFAULT_BOT_APP_ID else "")
).strip()
CLPM_USER_ID = str(
    _saved.get("clpm_user_id")
    or _saved.get("gjp_user_id")
    or os.getenv("CLPM_USER_ID", "")
).strip()

# 下游 FeishuClient 和下载/导入子进程继续读取这两个标准变量。
if APP_ID:
    os.environ["FEISHU_APP_ID"] = APP_ID
if APP_SECRET:
    os.environ["FEISHU_APP_SECRET"] = APP_SECRET

# 接收人模式：勾选「接收人为任务发起人」后，接收人 = 发送「记录品名：」消息的人（私发）
RECEIVER_IS_SENDER = bool(_saved.get("receiver_is_sender", False))
WIKI_NODE_TOKEN = _saved.get("wiki_node_token", "BV54workDiC1ivkoUCXcTj1Jnkd")
JSON_PATH = jxspace_storage.path(
    "monitor",
    "cg_wiki_sheet.json",
    local_root=_DATA_ROOT,
)
HEADERS = _saved.get("headers", ["*SKU", "品名", "产品类型", "单位加工费"])
RECORD_REQUEST_RE = re.compile(r"记录品名\s*[：:]\s*")

# 群聊白名单（只处理这些群的消息）
ALLOWED_CHAT_IDS = set(_saved.get("allowed_chat_ids", [
    "oc_c2c75e1c5cdfe176de72fcfb5a9f52b8",   # 测试
    "oc_575b6f7b2c88e363a7840e63e0a2d034",   # 亚马逊财务费用
]))

# 守护进程控制文件
_HEARTBEAT_FILE = jxspace_storage.path(
    "monitor",
    ".monitor_heartbeat",
    local_root=_DATA_ROOT,
)
_STOP_FILE = jxspace_storage.path(
    "monitor",
    ".monitor_stop",
    local_root=_DATA_ROOT,
)

import threading as _threading

_PROCESS_QUEUE: queue.Queue = queue.Queue()

# ===== 详细运行日志（按天轮转，Web UI 可查看） =====
_LOG_DIR = jxspace_storage.path("monitor", "log", local_root=_DATA_ROOT)

def _daily_log_path():
    """返回今天的日志文件路径：log/monitor_detail_YYYYMMDD.log"""
    today = datetime.now().strftime("%Y%m%d")
    _LOG_DIR.mkdir(parents=True, exist_ok=True)
    return _LOG_DIR / f"monitor_detail_{today}.log"

def log(msg: str):
    """写日志到文件 + stdout（docker logs 可见）"""
    print(f"[LOG] {msg}", flush=True)
    try:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_path = _daily_log_path()
        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


def _resolve_runtime_bot_open_id() -> str:
    """读取飞书当前机器人 open_id，兼容配置值与平台返回值不同的情况。"""
    if not APP_ID or not APP_SECRET:
        return ""
    ok, token = get_tenant_access_token(APP_ID, APP_SECRET)
    if not ok:
        log(f"  [WARN] 获取机器人信息失败: {token}")
        return ""
    try:
        response = requests.get(
            "https://open.feishu.cn/open-apis/bot/v3/info",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        response.raise_for_status()
        return str(response.json().get("bot", {}).get("open_id", "")).strip()
    except Exception as exc:
        log(f"  [WARN] 解析机器人 open_id 失败: {exc}")
        return ""


RUNTIME_BOT_USER_ID = _resolve_runtime_bot_open_id()
BOT_USER_IDS = {bot_id for bot_id in (BOT_USER_ID, RUNTIME_BOT_USER_ID) if bot_id}


def _heartbeat_loop():
    """后台线程：每 3 秒写入心跳文件，并检查停止信号"""
    while True:
        try:
            with _HEARTBEAT_FILE.open("w") as f:
                f.write(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass
        # 检查是否需要停止
        if _STOP_FILE.exists():
            write_monitor_log({"type": "daemon_stop", "chat_id": "system", "msg": "收到停止信号，退出"})
            _HEARTBEAT_FILE.unlink(missing_ok=True)
            os._exit(0)
        _threading.Event().wait(3)

# 已处理 message_id 持久化文件，防止重启后重复处理旧消息
_PROCESSED_FILE = jxspace_storage.path(
    "monitor",
    ".processed_ids.json",
    local_root=_DATA_ROOT,
)

# 监控日志文件（JSON Lines，供 Web Dashboard 读取）
MONITOR_LOG = jxspace_storage.path(
    "monitor",
    "monitor_logs.jsonl",
    local_root=_DATA_ROOT,
)

def write_monitor_log(entry: dict):
    """写入一条监控日志到 JSON Lines 文件"""
    try:
        entry["_ts"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with MONITOR_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        try:
            with MONITOR_LOG.open("r", encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) > 500:
                with MONITOR_LOG.open("w", encoding="utf-8") as f:
                    f.writelines(lines[-500:])
        except Exception:
            pass
    except Exception:
        pass

def _load_processed() -> set:
    if _PROCESSED_FILE.exists():
        try:
            with _PROCESSED_FILE.open("r") as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()

def _save_processed(ids: set):
    try:
        with _PROCESSED_FILE.open("w") as f:
            json.dump(list(ids), f)
    except Exception:
        pass

_processed = _load_processed()
_processed_lock = _threading.Lock()
lx_config = None
lx_ready = False


def get_product_type(is_combo: int) -> str:
    return "组合产品" if is_combo == 1 else "普通产品"


def read_existing_sheet() -> list[list]:
    """读取飞书电子表格现有数据行"""
    client = FeishuClient()
    try:
        spreadsheet_token, _ = client.resolve_wiki_sheet(WIKI_NODE_TOKEN)
        meta = client.get_sheet_meta(spreadsheet_token)
        sheets = meta.get("data", {}).get("sheets", [])
        target = None
        for sh in sheets:
            if sh["title"] == "产品":
                target = sh
                break
        if not target:
            log("  [WARN] 未找到工作表「产品」，视为空表")
            return []

        sheet_id = target["sheetId"]
        row_c = target.get("rowCount", 200)
        col_letter = "D"
        values = client.get_sheet_values(spreadsheet_token, sheet_id, f"A1:{col_letter}{row_c}")
        return values[1:] if values else []
    except Exception as e:
        log(f"  [WARN] 读取现有数据失败: {e}")
        return []


def send_csv_to_clpm(recipient_id: str = CLPM_USER_ID):
    """调用 download_wiki.py 下载 xlsx 并私发给接收人（recipient_id）"""
    if not recipient_id:
        log("  [SKIP] 未配置接收人，跳过发送文件")
        write_monitor_log({"type": "send_skip", "chat_id": "system", "msg": "未配置接收人，跳过发送文件"})
        return

    script_dir = os.path.dirname(__file__)
    download_script = os.path.join(script_dir, "download_wiki.py")

    log("  正在下载 CSV...")
    result = subprocess.run(
        [sys.executable, download_script, WIKI_NODE_TOKEN],
        capture_output=True, text=True, cwd=script_dir,
    )
    for line in result.stdout.strip().split("\n"):
        line = line.strip()
        if line:
            log(f"    {line}")
    if result.stderr:
        log(f"    [STDERR] {result.stderr}")
    if result.returncode != 0:
        msg = f"下载 xlsx 失败: {result.stderr or result.stdout or '未知错误'}"
        log(f"  [ERR] {msg}")
        write_monitor_log({"type": "send_error", "chat_id": "system", "msg": msg})
        return

    # 解析输出的文件路径（从 download_wiki 输出中提取重命名后的路径）
    xlsx_path = None
    for line in result.stdout.strip().split("\n"):
        if "重命名" in line and ".xlsx" in line:
            m = re.search(r"→ (.+\.xlsx)", line)
            if m:
                xlsx_path = m.group(1).strip()
                break
    if not xlsx_path:
        for line in result.stdout.strip().split("\n"):
            if "已下载" in line and ".xlsx" in line:
                m = re.search(r"→ (.+\.xlsx)", line)
                if m:
                    xlsx_path = m.group(1).strip()
                    break

    if not xlsx_path or not os.path.exists(xlsx_path):
        msg = "未找到下载的 xlsx 文件"
        log(f"  [ERR] {msg}")
        write_monitor_log({"type": "send_error", "chat_id": "system", "msg": msg})
        return

    log(f"  找到 xlsx: {xlsx_path}")

    success, file_key = upload_file(xlsx_path, app_id=APP_ID, app_secret=APP_SECRET)
    if not success:
        msg = f"上传文件失败: {file_key}"
        log(f"  [ERR] {msg}")
        write_monitor_log({"type": "send_error", "chat_id": "system", "msg": msg})
        return
    log(f"  上传成功, file_key: {file_key}")

    success, msg = send_file(recipient_id, file_key, app_id=APP_ID, app_secret=APP_SECRET)
    if success:
        log(f"  [OK] 已发送 xlsx 给 {recipient_id}")
        write_monitor_log({"type": "send_ok", "chat_id": "system", "msg": f"已发送 xlsx 给 {recipient_id}", "file_key": file_key})
        log("=" * 50)
        log(f"  ✅✅✅ 发送文件成功 → 接收人: {recipient_id}")
        log(f"  ✅✅✅ file_key: {file_key}")
        log("=" * 50)
    else:
        log(f"  [ERR] 发送文件失败: {msg}")
        write_monitor_log({"type": "send_error", "chat_id": "system", "msg": f"发送文件失败: {msg}"})

    try:
        os.remove(xlsx_path)
        log(f"  [OK] 已删除临时文件: {xlsx_path}")
    except Exception as e:
        log(f"  [WARN] 删除临时文件失败: {e}")


def merge_and_save(items_with_sku: list[dict], chat_id: str, sender_id: str = ""):
    """全量替换：只用本次消息的数据写入云文档（清除旧数据）"""
    log("=" * 50)
    log("开始 merge_and_save（全量覆盖模式）...")

    # 本次消息的数据行
    new_rows = []
    for item in items_with_sku:
        new_rows.append([
            item.get("sku", ""),
            item["product_name"],
            get_product_type(item.get("is_combo", 0)),
            item.get("unit_price", ""),
        ])

    log(f"  本次数据: {len(new_rows)} 行")

    # 直接写入 JSON（只保留本次数据，不合并旧数据）
    payload = {
        "name": "产品",
        "type": "sheet",
        "data": {
            "headers": HEADERS,
            "rows": new_rows,
        },
    }
    with JSON_PATH.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=4)
    log(f"  写入 cg_wiki_sheet.json: {len(new_rows)} 行（全量覆盖）")

    # 调用 import_cg_work.py
    log("  正在导入云文档...")
    script_dir = os.path.dirname(__file__)
    result = subprocess.run(
        [
            sys.executable,
            os.path.join(script_dir, "import_cg_work.py"),
            WIKI_NODE_TOKEN,
        ],
        capture_output=True, text=True, cwd=script_dir,
    )
    for line in result.stdout.strip().split("\n"):
        line = line.strip()
        if line:
            log(f"    {line}")
    if result.stderr:
        log(f"    [STDERR] {result.stderr}")
    if result.returncode != 0:
        log(f"  [ERR] 云文档导入失败 (returncode={result.returncode}): {result.stderr or result.stdout}")
        write_monitor_log({"type": "import_error", "chat_id": chat_id,
                          "msg": f"云文档导入失败: {result.stderr or result.stdout or '未知错误'}"})
        return

    log("  [OK] 云文档导入成功")
    write_monitor_log({
        "type": "import_ok",
        "chat_id": chat_id,
        "msg": "云文档导入成功",
    })

    # 立即回复群消息（不依赖后续文件发送是否成功）
    matched_count = sum(1 for it in items_with_sku if it.get("sku"))
    send_text(chat_id,
              f"✅ 完成！已处理 {len(items_with_sku)} 条数据并更新到云文档（匹配 {matched_count} 条）",
              at_user_ids=[sender_id] if sender_id else None,
              app_id=APP_ID, app_secret=APP_SECRET)

    # 下载 xlsx 并发送（后台异步执行，不阻塞主流程）
    # 勾选「接收人为任务发起人」时：接收人 = 发送「记录品名：」消息的人（sender_id），私发给发起人
    # 未勾选时：仅当发送人等于接收人（CLPM_USER_ID）才发送文件，否则视为测试消息不发送
    recipient_id = ""
    if RECEIVER_IS_SENDER:
        recipient_id = sender_id
        if not recipient_id:
            log("  [SKIP] 未获取到任务发起人 open_id，跳过发送 xlsx")
            write_monitor_log({"type": "send_skip", "chat_id": chat_id,
                               "msg": "未获取到任务发起人 open_id，跳过发送 xlsx"})
            return
        log(f"  [INFO] 接收人为任务发起人，私发给: {recipient_id}")
    elif sender_id == CLPM_USER_ID:
        recipient_id = CLPM_USER_ID
    else:
        log(f"  [SKIP] 发送人 {sender_id} ≠ 接收人 {CLPM_USER_ID}，测试消息，跳过发送 xlsx")
        write_monitor_log({
            "type": "send_skip",
            "chat_id": chat_id,
            "msg": "测试消息：发送人非接收人，跳过发送 xlsx",
        })
        return

    log("  [STEP] >>> 启动后台线程 send_csv_to_clpm()")
    t = _threading.Thread(target=_safe_send_csv, args=(recipient_id,), daemon=False, name="send-csv")
    t.start()
    log("  [STEP] <<< 后台线程已启动，主流程继续")


def _safe_send_csv(recipient_id: str):
    """在线程中安全执行 send_csv_to_clpm，确保日志可见"""
    try:
        send_csv_to_clpm(recipient_id)
        log("  [STEP] <<< 后台线程 send_csv_to_clpm() 执行完毕")
    except Exception as e:
        log(f"  [ERR] 后台线程 send_csv_to_clpm() 异常: {e}")


def _processing_loop():
    """串行处理品名任务，避免长耗时业务阻塞飞书事件回调。"""
    while True:
        items, chat_id, sender_id = _PROCESS_QUEUE.get()
        try:
            if process_items(items, chat_id, sender_id):
                log(f"  [QUEUE] 消息处理完成: chat={chat_id}, count={len(items)}")
            else:
                log(f"  [QUEUE] 消息处理未完成: chat={chat_id}, count={len(items)}")
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            log(f"  [QUEUE][ERR] 消息处理异常: {e}")
            for line in tb.split("\n"):
                log(f"    {line}")
            try:
                send_text(
                    chat_id,
                    f"❌ 处理失败: {e}",
                    app_id=APP_ID,
                    app_secret=APP_SECRET,
                )
            except Exception:
                pass
        finally:
            _PROCESS_QUEUE.task_done()


def _claim_message(msg_id: str) -> bool:
    """原子认领消息，避免 WebSocket 与轮询兜底重复处理。"""
    if not msg_id:
        return False
    with _processed_lock:
        if msg_id in _processed:
            return False
        _processed.add(msg_id)
        if len(_processed) > 2000:
            _processed.clear()
            _processed.add(msg_id)
        _save_processed(_processed)
        return True


def process_items(items: list[dict], chat_id: str, sender_id: str = "") -> bool:
    """处理提取到的品名列表：查领星 → 合并 → 导入"""
    global lx_config, lx_ready
    if not items:
        return True

    # 初始化领星配置
    if not lx_ready:
        try:
            lx_config = load_lx_config()
            lx_ready = True
        except Exception as e:
            log(f"  [ERR] 领星登录失败: {e}")
            send_text(chat_id, "❌ 领星登录过期，请重新登录后重试",
                      app_id=APP_ID, app_secret=APP_SECRET)
            return False

    # 逐个查询 SKU
    items_with_sku = []
    for item_index, item in enumerate(items, 1):
        name = item["product_name"]
        log(f"  [QUERY] {item_index}/{len(items)} {name}")
        try:
            results = search_product(lx_config, name)
        except (LingxingUnavailableError, SystemExit) as e:
            detail = str(e) or type(e).__name__
            log(f"  [ERR] 领星查询失败（主账号及兜底账号均不可用）: {detail}")
            send_text(chat_id, f"❌ 领星查询失败：{detail}", app_id=APP_ID, app_secret=APP_SECRET)
            return False
        except Exception as e:
            log(f"  [ERR] 领星查询异常: {e}")
            continue
        matched = None
        for r in results:
            if r["product_name"] == name:
                matched = r
                break
        if matched:
            items_with_sku.append({
                "product_name": name,
                "sku": matched["sku"],
                "is_combo": matched["is_combo"],
                "unit_price": item.get("unit_price", ""),
            })
            log(f"  ✓ {name} → SKU: {matched['sku']}, combo: {matched['is_combo']}")
        else:
            items_with_sku.append({
                "product_name": name,
                "sku": "",
                "is_combo": 0,
                "unit_price": item.get("unit_price", ""),
            })
            log(f"  ⚠ {name} → 未在领星找到")

    # 合并并导入
    merge_and_save(items_with_sku, chat_id, sender_id)

    # 记录处理完成日志
    matched = sum(1 for it in items_with_sku if it.get("sku"))
    write_monitor_log({
        "type": "process_complete",
        "chat_id": chat_id,
        "total": len(items_with_sku),
        "matched": matched,
        "unmatched": len(items_with_sku) - matched,
        "items": items_with_sku,
    })
    return True


def _handle_record_message(
    msg_id: str,
    chat_id: str,
    sender_id: str,
    content_text: str,
    source: str,
):
    """解析并确认采购品名请求；耗时业务交给后台队列。"""
    content_text = content_text or ""
    if not _claim_message(msg_id):
        return

    try:
        content = json.loads(content_text) if content_text else {}
        text_value = content.get("text", "") if isinstance(content, dict) else content_text
    except (json.JSONDecodeError, TypeError):
        text_value = content_text

    clean_text = re.sub(r'<at[^>]*>.*?</at>', '', text_value).strip()
    clean_text = re.sub(r'@_user_\d+', '', clean_text).strip()

    request_match = RECORD_REQUEST_RE.search(clean_text)
    if not request_match:
        return

    now = datetime.now().strftime("%H:%M:%S")

    text_after = clean_text[request_match.end():].strip()
    lines = text_after.strip().split("\n")
    items = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # 从行尾提取价格（支持 1.2、(0.75)、0.65、空格或制表符分隔）
        price_match = re.search(r"([+-]?\d+\.?\d*|\(\d+\.?\d*\))\s*$", line)
        if price_match:
            unit_price = price_match.group(1)
            product_name = line[:price_match.start()].strip()
        else:
            unit_price = ""
            product_name = line
        items.append({"product_name": product_name, "unit_price": unit_price})

    log(f"[{now}] {'='*60}")
    log(f"  发送者: {sender_id}")
    log(f"  品名数: {len(items)}")
    for it in items:
        log(f"    - {it['product_name']}  ({it['unit_price']})")

    write_monitor_log({
        "type": "message_received",
        "chat_id": chat_id,
        "sender_id": sender_id,
        "msg_id": msg_id,
        "source": source,
        "product_count": len(items),
        "products": [{"name": it["product_name"], "price": it["unit_price"]} for it in items],
    })

    # 给收到的那条消息添加 👌 表情，作为"已收到，正在处理"的确认（失败不阻塞流程）
    try:
        ok, res = add_reaction(msg_id, "OK", app_id=APP_ID, app_secret=APP_SECRET)
        if not ok:
            log(f"  [WARN] 添加确认表情失败: {res}")
        else:
            log(f"  [OK] 已给消息添加 👌 表情, reaction_id: {res}")
    except Exception as e:
        log(f"  [WARN] 添加确认表情异常: {e}")

    # 同时发送文本确认消息
    send_text(chat_id, "收到！正在查询领星并更新云文档...",
              app_id=APP_ID, app_secret=APP_SECRET)

    _PROCESS_QUEUE.put((items, chat_id, sender_id))
    log(f"  [QUEUE] 已入队: chat={chat_id}, count={len(items)}")

    log("=" * 60)


def on_message_receive(event: P2ImMessageReceiveV1):
    data = event.event
    if not data or not data.message:
        return

    msg = data.message
    sender = data.sender
    chat_type = msg.chat_type or ""
    content_raw = msg.content or ""
    mentions = msg.mentions or []
    msg_id = msg.message_id or ""
    chat_id = msg.chat_id or ""

    if chat_type != "group":
        return
    if chat_id not in ALLOWED_CHAT_IDS:
        log(f"  [SKIP] 群 {chat_id} 不在白名单中")
        return

    is_at_bot = any(
        True
        for m in mentions
        if m.id and m.id.open_id and m.id.open_id in BOT_USER_IDS
    )
    if not is_at_bot:
        return

    sender_id = sender.sender_id.open_id if sender and sender.sender_id else ""
    _handle_record_message(
        msg_id=msg_id,
        chat_id=chat_id,
        sender_id=sender_id,
        content_text=content_raw,
        source="websocket",
    )


def _poll_allowed_groups():
    """HTTP 轮询兜底：补收飞书长连接遗漏的群消息。"""
    interval = max(5, int(os.getenv("FEISHU_POLL_INTERVAL", "15")))
    lookback = max(0, int(os.getenv("FEISHU_POLL_LOOKBACK_SECONDS", "300")))
    start_ms = int(datetime.now().timestamp() * 1000) - lookback * 1000
    last_seen = {chat_id: start_ms for chat_id in ALLOWED_CHAT_IDS}
    log(f"  HTTP 消息轮询兜底已启动: interval={interval}s, groups={len(ALLOWED_CHAT_IDS)}")

    while True:
        try:
            ok, token = get_tenant_access_token(APP_ID, APP_SECRET)
            if not ok:
                raise RuntimeError(f"获取 token 失败: {token}")
            headers = {"Authorization": f"Bearer {token}"}
            for chat_id in ALLOWED_CHAT_IDS:
                response = requests.get(
                    "https://open.feishu.cn/open-apis/im/v1/messages",
                    params={
                        "container_id_type": "chat",
                        "container_id": chat_id,
                        "sort_type": "ByCreateTimeDesc",
                        "page_size": 50,
                    },
                    headers=headers,
                    timeout=15,
                )
                payload = response.json()
                if response.status_code != 200 or payload.get("code") != 0:
                    log(
                        f"  [POLL][WARN] 群 {chat_id} 读取消息失败: "
                        f"{payload.get('msg', response.status_code)}"
                    )
                    continue
                items = payload.get("data", {}).get("items", [])
                for message in reversed(items):
                    created_ms = int(message.get("create_time", "0") or 0)
                    if created_ms <= last_seen[chat_id]:
                        continue
                    last_seen[chat_id] = max(last_seen[chat_id], created_ms)
                    sender = message.get("sender", {})
                    if sender.get("sender_type") != "user":
                        continue
                    mentions = message.get("mentions", [])
                    if not any(
                        mention.get("id") in BOT_USER_IDS
                        for mention in mentions
                    ):
                        continue
                    content = message.get("body", {}).get("content", "")
                    _handle_record_message(
                        msg_id=str(message.get("message_id", "")),
                        chat_id=chat_id,
                        sender_id=str(sender.get("id", "")),
                        content_text=content,
                        source="poll",
                    )
        except Exception as e:
            log(f"  [POLL][WARN] {e}")
        _threading.Event().wait(interval)


def main():
    log("=" * 60)
    log("飞书群消息监听启动")
    log(f"APP_ID: {APP_ID}")
    if not APP_SECRET:
        log("  [ERR] 当前所选机器人未配置 App Secret，无法启动")
        return
    log(f"BOT_USER_ID: {BOT_USER_ID}")
    if RUNTIME_BOT_USER_ID and RUNTIME_BOT_USER_ID != BOT_USER_ID:
        log(f"RUNTIME_BOT_USER_ID: {RUNTIME_BOT_USER_ID}")
    log(f"CLPM_USER_ID: {CLPM_USER_ID}")
    log("流程: 收到记录品名 → 查领星 → 合并 → 更新云文档\n")

    # 注意：不在此处删除 .monitor_stop。
    # 启停由容器入口 monitor_entrypoint.py 统一控制：
    # 只有不存在 .monitor_stop 时才会拉起本脚本，删除 stop 文件属“启动”操作，由 /api/monitor/start 负责。
    t = _threading.Thread(target=_heartbeat_loop, daemon=True)
    t.start()
    log("  心跳线程已启动\n")
    processing_thread = _threading.Thread(
        target=_processing_loop,
        daemon=True,
        name="product-queue",
    )
    processing_thread.start()
    log("  品名处理队列已启动\n")
    poll_thread = _threading.Thread(
        target=_poll_allowed_groups,
        daemon=True,
        name="group-poll-fallback",
    )
    poll_thread.start()

    handler = (
        EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(on_message_receive)
        .build()
    )
    cli = WSClient(APP_ID, APP_SECRET, event_handler=handler, log_level=LogLevel.INFO)

    write_monitor_log({"type": "daemon_start", "chat_id": "system", "msg": "群监控守护进程启动"})

    try:
        cli.start()
    except KeyboardInterrupt:
        log("\n  已退出")


if __name__ == "__main__":
    main()
