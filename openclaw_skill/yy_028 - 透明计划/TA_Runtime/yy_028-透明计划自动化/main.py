#!/usr/bin/env python3
"""透明计划自动化 - 主入口

支持三大板块：
  1. A-加入透明标签    : python main.py add --store Seagoodbye --asins B0G5PQ2B48,B0XXXX
  2. B-开启OPR          : python main.py opr --store Seagoodbye --asins B0G5PQ2B48
  3. C-手动同步         : python main.py sync [--store Seagoodbye]  # 不指定店铺则全量同步
  4. 交互菜单          : python main.py

使用方法:
  python main.py add --store 店铺名 --asins ASIN1,ASIN2
  python main.py opr --store 店铺名 --asins ASIN1,ASIN2 --date 2026-08-01
  python main.py sync               # 全量同步8个店铺
  python main.py sync --store jilmart  # 单店铺同步
"""

import argparse
import asyncio
import sys
import os

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.browser import BrowserManager
from core.login import LingxingLogin
from core.state_store import StateStore
from modules.enable_opr import EnableOPRModule
from modules.sync_transparency import SyncTransparencyModule
from scripts.run_add_flow import run_add_flow
from api.lingxing_api import LingXingAPI
from config.settings import ZINIAO, LINGXING, LX_BROWSER, resolve_cdp_port
from config.store_mapping import STORE_MAPPING, SYNC_STORES, get_ziniao_store_name
from utils.log_util import enable_file_logging, update_progress, record_feishu_trigger

# 运行时注入的共享对象（在 main() 中初始化）
LINGXING_API = None
STATE_STORE = None


async def cmd_add(args, browser):
    """板块A：加入透明标签（新逻辑）

    走分步新流程：fetch → pair(UPC 实时库 allocate 预分配 → 领星写备注 ASIN → 回读验证)
    → build(生成模板后 audit) → upload → sync。
    """
    asins = [a.strip() for a in args.asins.split(",") if a.strip()]
    step = getattr(args, "step", "") or ""
    only = getattr(args, "only", "") or ""
    # add 默认跑完整流程（fetch→pair→build→upload→sync），避免被旧检查点截断成只跑某一步；
    # 需要断点续跑时显式指定 --step/--only。
    if not step and not only:
        step = "fetch"
    code = await run_add_flow(
        asins,
        getattr(args, "store", None) or "",
        lx_port=getattr(args, "lx_port", None) or LX_BROWSER.get("cdp_port", 16600),
        dry_run=getattr(args, "dry_run", False),
        step=step,
        only=only,
    )
    if code != 0:
        raise RuntimeError("阶段一执行失败（详见日志）")


async def cmd_opr(args, browser):
    """板块B：开启 OPR（阶段三）

    输入 ASIN + 开启日期，从抓取数据自动判定店铺并分组；
    --store 指定则强制单店铺。多店铺自动切换紫鸟窗口。
    """
    module = EnableOPRModule(browser, lingxing_api=LINGXING_API, state=STATE_STORE)
    asins = [a.strip() for a in args.asins.split(",") if a.strip()]
    asin_dates = [{"asin": a, "opr_date": args.date} for a in asins]

    async def _resolve_port(store_name: str) -> int:
        return await resolve_store_port(store_name, args.cdp_port)

    await module.run(
        asin_dates,
        store_name=getattr(args, "store", None) or "",
        resolve_port=_resolve_port,
        dry_run=getattr(args, "dry_run", False),
    )


async def cmd_sync(args, browser):
    """板块C：手动同步（阶段二-店铺维度管理）

    默认全量同步 8 个店铺（逐个顺序处理）；--store 指定则只同步单个店铺。
    紫鸟按店铺启动（每个店铺独立调试端口）；导入领星走谷歌浏览器 16600。
    --dry-run 演练模式：步骤7 到导入弹窗即停，不真实导入。
    """
    module = SyncTransparencyModule(browser, lingxing_api=LINGXING_API,
                                    state=STATE_STORE, dry_run=args.dry_run)
    if args.store:
        await module.sync_single_store(args.store)
    else:
        async def _resolve_port(store_name: str) -> int:
            return await resolve_store_port(store_name, args.cdp_port)
        await module.sync_all_stores(resolve_port=_resolve_port)


async def resolve_store_port(store_name: str, default_port: int) -> int:
    """按店铺解析 CDP 端口：新链路（ziniao_common）优先，旧链路兜底

    1) ziniao_common 一站式启动/复用店铺，拿 CDP 调试端口；
    2) 失败回退旧链路（窗口标题复用 + 紫鸟 API startBrowser）；
    3) 再失败回退 config 静态端口映射。
    """
    if store_name:
        # 业务别名 -> 紫鸟真实子账号店铺名（如 "Fly Since" -> "FlySince2"），
        # 否则按别名匹配不到店铺
        ziniao_store = get_ziniao_store_name(store_name) or store_name
        # 新链路：ziniao_common 启动/复用店铺
        try:
            from login_logic.ziniao_client import get_store_debug_port_via_common
            port = await asyncio.to_thread(get_store_debug_port_via_common, ziniao_store)
            print(f"[紫鸟] 店铺 {store_name}({ziniao_store}) 调试端口(新链路): {port}")
            return int(port)
        except Exception as e:
            print(f"[紫鸟] 新链路启动 {store_name}({ziniao_store}) 失败，回退旧链路: {e}")
        # 旧链路兜底
        try:
            from login_logic.ziniao_client import get_store_debug_port
            port = await asyncio.to_thread(get_store_debug_port, ziniao_store)
            print(f"[紫鸟] 店铺 {store_name}({ziniao_store}) 调试端口(旧链路): {port}")
            return int(port)
        except Exception as e:
            print(f"[紫鸟] 旧链路启动 {store_name}({ziniao_store}) 失败，回退 config 端口 {default_port}: {e}")
    return resolve_cdp_port(store_name, default_port)


async def ensure_lingxing_login_via_login_logic(port: int, account: str = "", password: str = "") -> bool:
    """使用 login_logic 的领星登录（浏览器保障统一入口，在线程中运行）

    统一调用 ensure_lx_browser_ready()：检测 16600 在线/占用/启动 + 多用户登录态管理，
    登录成功后自动捕获并保存登录态到 data/output_2/lingxing_login_state.json
    （含 auth-token / company_id / uid / cookie），并更新 .env 的 AK_FULL_COOKIE。
    account/password 为空时使用 LingxingConfig 默认凭据。
    """
    try:
        from login_logic.lingxing_api.browser_guard import ensure_lx_browser_ready
        state = await asyncio.to_thread(
            ensure_lx_browser_ready, port, username=account or "", password=password or "")
        return bool(state and state.get("token"))
    except Exception as e:
        print(f"[登录] login_logic 领星登录失败: {e}")
        return False


async def run_interactive(browser):
    """交互式菜单"""
    print("=" * 60)
    print("          透明计划自动化工具 - 交互菜单")
    print("=" * 60)
    print(f"  共 {len(STORE_MAPPING)} 个店铺可操作")
    print("=" * 60)
    print("请选择操作模式:")
    print("  1. 加入透明标签")
    print("  2. 开启 OPR")
    print("  3. 手动同步透明计划到领星")
    print("  0. 退出")
    print("=" * 60)
    choice = input("请输入 [0-3]: ").strip()

    if choice == "1":
        store = input("请输入紫鸟店铺名: ").strip()
        asins_str = input("请输入 ASIN（多个用逗号隔开）: ").strip()
        asins = [a.strip() for a in asins_str.split(",") if a.strip()]
        await run_add_flow(asins, store)

    elif choice == "2":
        store = input("请输入紫鸟店铺名（留空=按抓取数据自动判定店铺）: ").strip()
        asins_str = input("请输入 ASIN（多个用逗号隔开）: ").strip()
        date = input("请输入 OPR 开启日期 (MM/DD/YYYY 或 YYYY-MM-DD，默认今天): ").strip() or None
        asins = [a.strip() for a in asins_str.split(",") if a.strip()]
        asin_dates = [{"asin": a, "opr_date": date} for a in asins]
        module = EnableOPRModule(browser, lingxing_api=LINGXING_API, state=STATE_STORE)

        async def _resolve_port(store_name: str) -> int:
            return await resolve_store_port(store_name, ZINIAO["cdp_port"])

        await module.run(asin_dates, store_name=store, resolve_port=_resolve_port)

    elif choice == "3":
        stores_input = input("请输入店铺名（留空=全量同步8个店铺，多个用逗号隔开）: ").strip()
        module = SyncTransparencyModule(browser, lingxing_api=LINGXING_API, state=STATE_STORE)
        if stores_input:
            stores = [s.strip() for s in stores_input.split(",") if s.strip()]
            for store in stores:
                await module.sync_single_store(store)
        else:
            async def _resolve_port(store_name: str) -> int:
                return await resolve_store_port(store_name, ZINIAO["cdp_port"])
            await module.sync_all_stores(resolve_port=_resolve_port)

    elif choice == "0":
        print("退出。")
        return

    else:
        print("无效选择")


def add_feishu_trigger_args(parser):
    """注册飞书触发上下文参数（仅审计用，不参与任何业务判断）

    用 SUPPRESS 作默认值：顶层与子命令同名参数同时存在时，
    未显式传值的一方不会把另一方已解析的值覆盖成 None。
    """
    parser.add_argument("--sender", default=argparse.SUPPRESS,
                        help="飞书消息发送人，姓名(open_id)；仅记录，不参与业务")
    parser.add_argument("--message", default=argparse.SUPPRESS,
                        help="飞书消息原文；仅记录，超过 2000 字符自动截断")
    parser.add_argument("--message_id", default=argparse.SUPPRESS,
                        help="飞书消息 ID，形如 om_xxx；仅记录")
    parser.add_argument("--task_id", default=argparse.SUPPRESS,
                        help="任务 ID（可选，手动重试时复用）；仅记录")


async def main():
    # Windows 控制台可能是 GBK，统一用 UTF-8 输出，避免特殊字符报错
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    # 统一日志落盘：所有 print 输出同时写入 data/logs/run_*.log
    log_file = enable_file_logging()
    if log_file:
        print(f"[日志] 本次运行日志: {log_file}")

    parser = argparse.ArgumentParser(
        description="透明计划自动化工具 - Amazon Transparency Program",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py add --store Seagoodbye --asins B0G5PQ2B48
  python main.py opr --store Seagoodbye --asins B0G5PQ2B48 --date 2026-08-01
  python main.py sync
  python main.py sync --store jilmart
  python main.py                    # 交互菜单
        """,
    )
    parser.add_argument("--cdp-port", type=int, default=ZINIAO["cdp_port"],
                        help="紫鸟浏览器 CDP 端口（默认 9222）")
    add_feishu_trigger_args(parser)

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # 加入透明标签
    add_parser = subparsers.add_parser("add", help="加入透明标签")
    add_parser.add_argument("--store", default=None, help="紫鸟店铺名（可选；缺省按 Listing 自动判定店铺）")
    add_parser.add_argument("--asins", required=True, help="ASIN列表，逗号分隔")
    add_parser.add_argument("--step", default="", help="从指定步骤开始（fetch/pair/build/upload/sync）")
    add_parser.add_argument("--only", default="", help="只跑指定步骤，逗号分隔")
    add_parser.add_argument("--lx-port", type=int, default=LX_BROWSER.get("cdp_port", 16600),
                            help="步骤5（同步领星）连接的领星浏览器 CDP 端口（默认 16600）")
    add_parser.add_argument("--dry-run", action="store_true",
                            help="演练模式：步骤5 到导入弹窗即停，不真实导入")
    add_feishu_trigger_args(add_parser)

    # 开启 OPR（阶段三：ASIN+日期，自动判定店铺）
    opr_parser = subparsers.add_parser("opr", help="开启 OPR")
    opr_parser.add_argument("--store", default=None, help="紫鸟店铺名（可选；缺省按抓取数据自动判定店铺并分组）")
    opr_parser.add_argument("--asins", required=True, help="ASIN列表，逗号分隔")
    opr_parser.add_argument("--date", default=None, help="OPR 开启日期 (MM/DD/YYYY 或 YYYY-MM-DD)，默认今天")
    opr_parser.add_argument("--dry-run", action="store_true",
                            help="演练模式：上传页选中文件即停，不点击 Upload（不真实提交）")
    add_feishu_trigger_args(opr_parser)

    # 手动同步
    sync_parser = subparsers.add_parser("sync", help="同步透明计划到领星")
    sync_parser.add_argument("--store", default=None, help="紫鸟店铺名，留空则全量同步8个店铺")
    sync_parser.add_argument("--dry-run", action="store_true",
                             help="演练模式：步骤7 到导入弹窗即停，不真实导入")
    add_feishu_trigger_args(sync_parser)

    args = parser.parse_args()

    # 飞书触发上下文：仅审计留痕（stderr + data/logs/run_*.log），不参与业务
    record_feishu_trigger(args)

    # 运行状态写点：exe/外部可通过 logs/run_status.json 轮询最新状态
    update_progress(step=args.command or "interactive", msg="任务启动", ok=None)

    # 按店铺解析紫鸟 CDP 端口：优先紫鸟 API 启动/复用店铺，回退 config 映射
    store_name = getattr(args, "store", None)
    # opr 命令未指定店铺时，从抓取数据按首个 ASIN 自动判定店铺，再按店铺解析端口
    if args.command == "opr" and not store_name and getattr(args, "asins", None):
        try:
            from modules.enable_opr import EnableOPRModule
            probe = EnableOPRModule(BrowserManager())
            items = probe.load_transparency_data()
            first_asin = args.asins.split(",")[0].strip()
            resolved = probe.resolve_gtin_and_store(first_asin, items)
            if resolved:
                store_name = resolved["store"]
                print(f"[OPR] 按首个 ASIN {first_asin} 自动判定店铺: {store_name}")
        except Exception as e:
            print(f"[OPR] 自动判定店铺失败: {e}")
    cdp_port = await resolve_store_port(store_name, args.cdp_port)

    # 领星数据通道：配置了 OpenAPI 密钥则走 API，否则走 UI
    global LINGXING_API, STATE_STORE
    LINGXING_API = LingXingAPI() if LINGXING.get("app_id") else None
    STATE_STORE = StateStore()
    if LINGXING_API:
        print("[启动] 已启用领星 OpenAPI 数据通道")
    else:
        print("[启动] 未配置领星 OpenAPI 密钥，将走 UI 操作（数据提取受限，建议尽快补齐配置）")

    # 启动浏览器（连接紫鸟浏览器 CDP）
    browser = BrowserManager()
    try:
        # 全量 sync（无 --store）：不在此预连紫鸟，由 sync_all_stores 逐店铺 reconnect_cdp 切换端口；
        # 单店铺 / 其他命令：按解析端口预连。否则全量模式会因回退默认 9222 端口在第一步就 ECONNREFUSED。
        # 阶段一（add）改用新分步流程，其内部自行管理紫鸟/领星浏览器，此处不预连、不预登录。
        is_add = args.command == "add"
        preconnect = (not is_add) and not (args.command == "sync" and not store_name)
        if preconnect:
            cdp_url = f"http://127.0.0.1:{cdp_port}"
            print(f"[启动] 连接紫鸟浏览器 CDP: {cdp_url}")
            await browser.connect_cdp(cdp_url)
            print("[启动] 浏览器连接成功")

        # 领星登录保障（仅 UI 模式；领星在谷歌浏览器 16600 操作，登录+捕获+保存登录态）
        # 阶段一（add）由新流程内部 _ensure_lx_session 保障，不在此重复登录。
        if not LINGXING_API and not is_add:
            account = LINGXING.get("login_account") or os.getenv("LX_USERNAME", "")
            password = LINGXING.get("login_password") or os.getenv("LX_PASSWORD", "")
            lx_port = LX_BROWSER.get("cdp_port", 16600)
            ok = await ensure_lingxing_login_via_login_logic(lx_port, account, password)
            if ok:
                print("[登录] 领星登录完成，登录态已保存（login_logic）")
            elif preconnect:
                print("[登录] login_logic 领星登录失败，回退原 Playwright 登录...")
                login = LingxingLogin(browser)
                await login.ensure_logged_in()
            else:
                print("[登录] login_logic 领星登录失败，且全量模式未预连紫鸟，跳过回退（不阻塞全量同步）")

        # 根据命令执行
        if args.command == "add":
            await cmd_add(args, browser)
        elif args.command == "opr":
            await cmd_opr(args, browser)
        elif args.command == "sync":
            await cmd_sync(args, browser)
        else:
            # 无命令 -> 交互菜单
            await run_interactive(browser)
        update_progress(step=args.command or "interactive", msg="运行结束", ok=True)

    except ConnectionRefusedError:
        print(f"\n[错误] 无法连接紫鸟浏览器 CDP (端口: {cdp_port})")
        print(f"请确保紫鸟浏览器已开启 CDP 远程调试功能（端口 {cdp_port}）")
        update_progress(step=args.command or "interactive", msg=f"无法连接紫鸟浏览器 CDP（端口 {cdp_port}）", ok=False)
    except KeyboardInterrupt:
        print("\n[中断] 用户取消操作")
        update_progress(step=args.command or "interactive", msg="用户取消操作", ok=False)
    except Exception as e:
        print(f"\n[错误] {e}")
        import traceback
        traceback.print_exc()
        update_progress(step=args.command or "interactive", msg=f"运行异常: {e}", ok=False)
    finally:
        await browser.close()
        print("[关闭] 浏览器连接已关闭")


if __name__ == "__main__":
    asyncio.run(main())
