# -*- coding: utf-8 -*-
"""
上传产品图片自动化工具 - 主入口

新流程:
  1. 读取 xlsx（默认: idxlsx/上传图片测试-7.21.xlsx）
  2. ASIN + FNSKU 匹配 msku_id_clean_full.json → 拼接编辑商品 URL
     （匹配失败则自动运行 scraper 刷新数据）
  3. 连接浏览器（CDP 自动检测/启动）
  4. 登录领星 → 直接跳转编辑商品 URL
  5. NAS 图片选取 → 复制到本地
  6. 编辑页面：图片菜单 → 本地上传 → 上传图片
  7. 检测发布按钮（模拟，不点击）

使用方式:
    python main.py                          # 默认 xlsx
    python main.py --file "路径.xlsx"        # 指定 xlsx
    python main.py --asin B0XXXXX           # 单个 ASIN（需在 xlsx 中有记录）
"""

import sys
import os
import time
import json
import argparse
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    NAS_BASE_PATH,
    LOG_DIR,
    LINGXING_LISTING_URL,
)
from utils.logger import setup_logger, log_info, log_error, log_warn


# ===================== 阶段1：xlsx 读取 + URL 构建 =====================

def build_task_list(xlsx_path: str, name_filter: str = None) -> list[dict]:
    """
    读取 xlsx，为每一行匹配产品数据并构建编辑 URL

    参数:
        xlsx_path: xlsx 文件路径
        name_filter: 负责人名字，提供时只处理该负责人

    返回: [{"asin": "", "fnsku": "", "image_dir": "", "done": "", "owner": "", "note": "", "url": "...", "msku": "...", "store_id": ...}, ...]
    """
    from core.excel_reader import read_upload_tasks
    from core.url_builder import build_edit_url

    rows = read_upload_tasks(xlsx_path, name_filter=name_filter)
    log_info(f"xlsx 读取到 {len(rows)} 条任务")

    tasks = []
    for row in rows:
        asin = row["asin"]
        fnsku = row["fnsku"]
        log_info(f"\n处理: ASIN={asin}, FNSKU={fnsku}, 负责人={row.get('owner','')}, 图片地址={row['image_dir']}")

        url, product = build_edit_url(asin, fnsku)
        if not url:
            log_error(f"  SKIP: 无法匹配 ASIN={asin} FNSKU={fnsku}")
            continue

        tasks.append({
            **row,
            "url": url,
            "msku": product["msku"],
            "store_id": product["store_id"],
        })

    log_info(f"\n有效任务: {len(tasks)}/{len(rows)}")
    return tasks


# ===================== 阶段2：NAS 图片选取 =====================

def select_images_for_asin(asin: str, image_dir: str = "", nas_base_path: str = None) -> dict:
    """
    NAS 图片选取 + 复制到本地

    参数:
        asin: ASIN
        image_dir: Excel 中"图片地址"列的值。
                   如果以 \\ 开头则为完整 NAS 路径，直接使用；
                   否则作为关键词在 NAS_BASE_PATH 下搜索 ASIN 文件夹。
    """
    from core.image_reader import list_images_in_folder, find_asin_folder
    from core.validator import validate_images
    from core.image_selector import ImageSelector
    from core.image_copier import copy_selected_images

    asin = asin.strip().upper()
    image_dir = (image_dir or "").strip()

    # 如果提供了完整 NAS 路径（以 \\ 开头），直接使用
    if image_dir and image_dir.startswith("\\\\"):
        folder = image_dir
        if not os.path.isdir(folder):
            log_error(f"提供的图片路径不存在: {folder}")
            return {"success": False, "summary": f"图片路径不存在: {folder}"}
        # 校验路径中包含 ASIN
        if asin.upper() not in os.path.basename(folder).upper():
            log_warn(f"提供的路径 '{os.path.basename(folder)}' 不包含 ASIN={asin}，但仍继续")
        log_info(f"使用指定路径: {folder}")
    else:
        # 兜底：在 NAS_BASE_PATH 下搜索 ASIN 文件夹
        base = nas_base_path or NAS_BASE_PATH
        if image_dir:
            log_info(f"在 NAS 中查找 ASIN 文件夹（关键词: {image_dir}）: {base}")
        else:
            log_info(f"在 NAS 中查找 ASIN 文件夹: {base}")
        try:
            folder = find_asin_folder(base, asin)
        except FileNotFoundError as e:
            log_error(f"NAS 路径不可访问: {e}")
            return {"success": False, "summary": f"NAS路径不可访问: {e}"}

        if folder is None:
            return {"success": False, "summary": f"未找到 ASIN={asin} 的图片文件夹"}

        # 校验文件夹名是否包含 image_dir 关键词
        folder_name = os.path.basename(folder)
        if image_dir and image_dir not in folder_name:
            log_warn(f"文件夹名 '{folder_name}' 不包含指定的 '{image_dir}'，但仍继续")

    log_info(f"找到文件夹: {folder}")
    try:
        images = list_images_in_folder(folder)
    except Exception as e:
        return {"success": False, "summary": f"读取图片失败: {e}"}

    log_info(f"共找到 {len(images)} 张图片")
    validation = validate_images(images)
    if not validation["valid"]:
        return {"success": False, "summary": validation["reason"]}

    log_info(f"校验通过")
    selector = ImageSelector(images)
    result = selector.select()
    if not result["success"]:
        return {"success": False, "summary": result["summary"]}

    log_info(f"\n{result['summary']}")
    for line in result["detail_log"]:
        log_info(f"  {line}")

    # 复制到本地
    local_positions = copy_selected_images(asin, result["positions"])

    return {
        "success": True,
        "asin": asin,
        "summary": "7张图片已选取",
        "positions": local_positions,
        "position_files": result["position_files"],
        "folder": folder,
    }


# ===================== 阶段3：浏览器上传 =====================

def upload_to_lingxing(page, asin: str, positions: dict, edit_url: str, cdp_port: int = None) -> dict:
    """
    直接导航到编辑商品页面并上传图片

    流程:
      1. 导航到 editListing URL
      2. 检测登录页 → 未登录则执行登录
      3. 点击图片菜单 → 本地上传 → 上传图片 → 发布
    """
    from browser.image_uploader import EditPageUploader
    from browser.lingxing_login import ensure_login, is_on_login_page

    # 导航到编辑页面
    log_info(f"导航到编辑页面: {edit_url}")
    try:
        page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
    except Exception:
        log_warn("页面加载超时，尝试继续...")
        try:
            page.goto(edit_url, wait_until="commit", timeout=15000)
        except Exception as e:
            return {"success": False, "message": f"页面导航失败: {e}"}

    # 等 2 秒后检测是否被重定向到登录页
    time.sleep(2)
    log_info(f"当前 URL: {page.url[:120]}")

    if is_on_login_page(page):
        log_info("检测到登录页，执行登录...")
        if not ensure_login(cdp_port):
            return {"success": False, "message": "领星登录失败"}
        # 登录成功后重新导航到编辑页
        log_info("登录成功，重新导航到编辑页面...")
        try:
            page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            page.goto(edit_url, wait_until="commit", timeout=15000)
        time.sleep(2)
        log_info(f"当前 URL: {page.url[:120]}")

    # 二次兜底检查
    if is_on_login_page(page):
        log_warn("仍在登录页，再次尝试...")
        if not ensure_login(cdp_port):
            return {"success": False, "message": "领星登录失败"}
        page.goto(edit_url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(2)
        if is_on_login_page(page):
            return {"success": False, "message": "登录后仍无法进入编辑页面"}

    log_info(f"当前 URL: {page.url[:120]}")

    # 确认在编辑页面
    if "editListing" not in page.url:
        return {"success": False, "message": f"未能进入编辑页面, 当前: {page.url[:100]}"}

    uploader = EditPageUploader(page)

    # 点击图片菜单
    if not uploader.click_image_menu():
        return {"success": False, "message": "点击图片菜单失败"}

    # 清空已有图片（由 .env CLEAR_IMAGES_BEFORE_UPLOAD 控制，默认 false）
    from config import CLEAR_IMAGES_BEFORE_UPLOAD
    if CLEAR_IMAGES_BEFORE_UPLOAD:
        uploader.clear_images()

    # 点击本地上传
    if not uploader.click_local_upload():
        return {"success": False, "message": "点击本地上传失败"}

    # 上传图片
    log_info(f"开始上传 {len(positions)} 张图片...")
    if not uploader.upload_all(positions):
        return {"success": False, "message": "图片上传失败"}

    # 发布：点击发布 → 等待弹窗 → 确认发布
    if not uploader.click_publish():
        return {"success": False, "message": "点击发布按钮失败"}
    if not uploader.click_confirm_publish():
        return {"success": False, "message": "确认发布按钮未出现"}

    return {"success": True, "message": "图片上传完成，已发布"}


# ===================== 主流程 =====================

def process_single(page, task: dict, cdp_port: int = None) -> dict:
    """处理单条任务"""
    asin = task["asin"]
    log_info(f"\n{'='*50}")
    log_info(f"开始处理: ASIN={asin}")
    log_info(f"{'='*50}")

    # 1. 图片选取
    log_info(">>> 阶段1: NAS 图片选取")
    select_result = select_images_for_asin(asin, task.get("image_dir", ""))
    if not select_result["success"]:
        return {"success": False, "asin": asin, "summary": select_result["summary"],
                "stage": "image_selection"}

    # 2. 浏览器上传
    log_info(">>> 阶段2: 浏览器上传")
    upload_result = upload_to_lingxing(page, asin, select_result["positions"], task["url"], cdp_port)

    if upload_result["success"]:
        log_info(f"OK ASIN={asin}: {upload_result['message']}")
    else:
        log_error(f"FAIL ASIN={asin}: {upload_result['message']}")

    return {
        "success": upload_result["success"],
        "asin": asin,
        "owner": task.get("owner", ""),
        "summary": upload_result["message"],
        "stage": "complete" if upload_result["success"] else "upload",
    }


def process_all(args):
    """主流程入口"""
    xlsx_path = args.file
    name_filter = getattr(args, "name", None)

    # 1. 构建任务列表
    log_info(">>> 步骤1: 读取 xlsx + 构建编辑 URL")
    if name_filter:
        log_info(f"  负责人过滤: {name_filter}")
    tasks = build_task_list(xlsx_path, name_filter=name_filter)

    if not tasks:
        log_error("没有有效任务，退出")
        return

    # 2. 连接浏览器
    log_info("\n>>> 步骤2: 连接浏览器")
    from browser.browser_engine import BrowserEngine
    from config import AUTO_START_BROWSER

    port = args.cdp_port or 18800
    engine = BrowserEngine()

    try:
        engine.connect_cdp(f"http://127.0.0.1:{port}")
    except Exception as e:
        if AUTO_START_BROWSER:
            log_warn("CDP 连接失败，启动浏览器后重新执行...")
            import subprocess

            # 在独立进程启动浏览器
            starter_path = os.path.join(os.path.dirname(__file__), "browser", "browser_starter.py")
            subprocess.Popen(
                [sys.executable, starter_path, "--port", str(port)],
                creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
            )
            # 等浏览器就绪
            for i in range(15):
                time.sleep(1)
                if BrowserEngine.is_cdp_available(port):
                    log_info("浏览器已启动，重新执行 main.py...")
                    break

            # 在独立进程中重新运行 main.py（避开 asyncio 冲突）
            result = subprocess.run(
                [sys.executable, __file__] + sys.argv[1:],
                cwd=os.path.dirname(__file__),
            )
            return  # 子进程已完成，直接退出
        else:
            log_error(f"CDP 连接失败: {e}")
            log_info("AUTO_START_BROWSER=false，不会自动启动浏览器")
            log_info("请手动启动: python browser/browser_starter.py")
            return

    # 2.5 领星登录（统一登录库：5天自动登录勾选 + MFA + 平台切换）
    log_info("\n>>> 步骤2.5: 领星登录")
    from browser.lingxing_login import ensure_login

    if not ensure_login(port):
        log_error("领星登录失败，终止任务")
        engine.close()
        return

    # 3. 逐条处理
    log_info("\n>>> 步骤3: 逐条处理")
    results = []
    try:
        for task in tasks:
            result = process_single(engine.page, task, port)
            results.append(result)
            # 任务间间隔
            time.sleep(1)
    finally:
        engine.close()
        log_info("Playwright 连接已断开，浏览器保持运行")

    # 4. 汇总
    log_info(f"\n{'='*50}")
    success_count = sum(1 for r in results if r['success'])
    log_info(f"处理完成: 成功 {success_count}/{len(results)}")
    for r in results:
        status = "OK" if r["success"] else "FAIL"
        log_info(f"  [{status}] {r['asin']}: {r['summary']}")

    # 5. 标记完成：将成功处理的 ASIN 在 xlsx 中填"是"
    if success_count > 0:
        from core.excel_reader import mark_as_done
        done_asins = [r["asin"] for r in results if r["success"]]
        mark_as_done(xlsx_path, done_asins)

        # 6. 回填飞书云文档（仅当指定 --wiki 时；失败不阻断步骤7通知）
        wiki_url = getattr(args, "wiki", None)
        if wiki_url:
            log_info("\n>>> 步骤6: 回填飞书云文档")
            try:
                from feishu.sync_done_to_wiki import sync_done_to_wiki
                updated = sync_done_to_wiki(wiki_url, done_asins)
                log_info(f"  云文档已更新 {updated} 行 -> 是否完成=是")
            except Exception as e:
                log_error(f"  云文档回填失败（不阻断后续通知）: {e}")

        # 7. 完成通知：上报成功 ASIN + 负责人
        log_info("\n>>> 步骤7: 发送完成通知")
        from feishu.notify_done import notify_done
        done_items = [
            {"asin": r["asin"], "owner": r.get("owner", "")}
            for r in results if r["success"]
        ]
        notified = notify_done(done_items)
        log_info(f"  完成通知: 已上报 {notified} 个 ASIN")


# ===================== 飞书触发上下文（审计） =====================

def log_trigger_context(args):
    """记录飞书触发上下文：仅审计，严禁参与任何业务判断"""
    if not (args.sender or args.message or args.message_id):
        return

    message = args.message or ""
    if len(message) > 2000:
        message = f"{message[:2000]}...(原文 {len(message)} 字符)"

    sender = args.sender or ""
    message_id = args.message_id or ""

    log_info(f"[飞书触发上下文] sender={sender} | message_id={message_id} | message={message}")

    record = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sender": sender,
        "message_id": message_id,
        "message": message,
        "file": args.file,
        "name": args.name,
        "wiki": args.wiki,
    }
    try:
        with open(os.path.join(LOG_DIR, "trigger_context.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as e:
        log_warn(f"触发上下文审计写入失败: {e}")


# ===================== 测试模式 =====================

def run_test():
    """本地测试：仅模拟图片选取规则"""
    log_info("=" * 50)
    log_info("本地测试模式 - 模拟图片选取规则")
    log_info("=" * 50)

    test_images = [
        {"filename": "主图.jpg", "filename_stem": "主图", "filepath": "mock/主图.jpg", "ext": ".jpg"},
        {"filename": "详情图.jpg", "filename_stem": "详情图", "filepath": "mock/详情图.jpg", "ext": ".jpg"},
        {"filename": "细节图.jpg", "filename_stem": "细节图", "filepath": "mock/细节图.jpg", "ext": ".jpg"},
        {"filename": "拼图1.jpg", "filename_stem": "拼图1", "filepath": "mock/拼图1.jpg", "ext": ".jpg"},
        {"filename": "拼图2.jpg", "filename_stem": "拼图2", "filepath": "mock/拼图2.jpg", "ext": ".jpg"},
        {"filename": "1-.jpg", "filename_stem": "1-", "filepath": "mock/1-.jpg", "ext": ".jpg"},
        {"filename": "2-.jpg", "filename_stem": "2-", "filepath": "mock/2-.jpg", "ext": ".jpg"},
        {"filename": "3.jpg", "filename_stem": "3", "filepath": "mock/3.jpg", "ext": ".jpg"},
    ]

    from core.validator import validate_images
    from core.image_selector import ImageSelector

    validation = validate_images(test_images)
    log_info(f"校验结果: {'通过' if validation['valid'] else '不通过'}")
    if not validation["valid"]:
        log_info(f"原因: {validation['reason']}")
        return

    selector = ImageSelector(test_images)
    result = selector.select()
    if result["success"]:
        log_info(f"\n{result['summary']}")
        for line in result["detail_log"]:
            log_info(f"  {line}")
    log_info("\n本地测试完成！")


# ===================== CLI =====================

def main():
    parser = argparse.ArgumentParser(description="上传产品图片自动化工具")
    parser.add_argument("--file", type=str, default=None,
                        help="xlsx 任务文件路径（默认: idxlsx/上传图片测试-7.21.xlsx）")
    parser.add_argument("--name", type=str, default=None,
                        help="负责人名字，只处理该负责人的任务")
    parser.add_argument("--wiki", type=str, default=None,
                        help="飞书 Wiki 链接，处理完成后回填是否完成列到云文档")
    parser.add_argument("--asin", type=str, help="单个 ASIN（复用 xlsx 查询）")
    parser.add_argument("--cdp-port", type=int, default=18800, help="CDP 端口（默认 18800）")
    parser.add_argument("--dry-run", action="store_true", help="仅图片选取和URL构建，不操作浏览器")
    parser.add_argument("--test", action="store_true", help="本地测试（仅图片选取规则）")
    parser.add_argument("--generate-template", action="store_true", help="生成模板 xlsx 到 idxlsx/")
    parser.add_argument("--log-level", type=str, default="INFO", help="日志级别")
    # 飞书触发上下文（仅审计，不参与业务判断）
    parser.add_argument("--sender", type=str, default=None, help="飞书消息发送人")
    parser.add_argument("--message", type=str, default=None, help="飞书消息原文")
    parser.add_argument("--message_id", type=str, default=None, help="飞书消息 ID")
    args = parser.parse_args()

    setup_logger(LOG_DIR, args.log_level)

    # 审计记录（缺失参数时不写）
    log_trigger_context(args)

    if args.test:
        run_test()
        return

    if args.generate_template:
        from core.excel_reader import generate_template
        generate_template()
        return

    # 默认 xlsx
    from config import DEFAULT_XLSX_PATH
    xlsx_path = args.file or DEFAULT_XLSX_PATH

    if not os.path.exists(xlsx_path):
        log_error(f"xlsx 文件不存在: {xlsx_path}")
        log_info("用法: python main.py --file \"路径.xlsx\"")
        return

    args.file = xlsx_path

    # dry-run: 仅图片选取和URL构建
    if args.dry_run:
        name_filter = args.name
        tasks = build_task_list(xlsx_path, name_filter=name_filter)
        for task in tasks:
            asin = task["asin"]
            log_info(f"\nASIN={asin} URL={task['url']}")
            result = select_images_for_asin(asin, task.get("image_dir", ""))
            log_info(f"  图片选取: {result['summary']}")
        return

    process_all(args)


if __name__ == "__main__":
    main()
