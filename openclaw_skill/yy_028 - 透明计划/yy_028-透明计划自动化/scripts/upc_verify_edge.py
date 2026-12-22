"""从 Edge 浏览器会话提取领星 Cookie 并回读验证 UPC 备注（纯 API，无头浏览器方式）

原理：
1. 读取 Edge Cookie SQLite（%LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\Default\\Network\\Cookies）
2. 用 DPAPI 解密（当前 Windows 用户上下文，与 Edge 进程相同）
3. 组装领星 Cookie 头，调用 getList 接口回读 UPC 备注

用法：
    python scripts/upc_verify_edge.py
    python scripts/upc_verify_edge.py 730198720076=B0FR99SCSP,730198720069=B0GXVTYSKJ
"""

import os
import shutil
import sqlite3
import sys
import tempfile

try:
    import win32crypt
    from Cryptodome.Cipher import AES
except ImportError:
    print("需要依赖: pip install pywin32 pycryptodome")
    sys.exit(1)

import requests


DEFAULT_PAIRS = [
    ("730198720076", "B0FR99SCSP"),
    ("730198720069", "B0GXVTYSKJ"),
]

BASE = "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"

# Edge / Chrome Cookie 路径
EDGE_COOKIE = os.path.join(
    os.environ["LOCALAPPDATA"],
    r"Microsoft\Edge\User Data\Default\Network\Cookies",
)
CHROME_COOKIE = os.path.join(
    os.environ["LOCALAPPDATA"],
    r"Google\Chrome\User Data\Default\Network\Cookies",
)
# Cookie 加密密钥（v10 版本 cookie 用 AES-GCM 加密，密钥在 Local State）
EDGE_LOCAL_STATE = os.path.join(
    os.environ["LOCALAPPDATA"], r"Microsoft\Edge\User Data\Local State"
)
CHROME_LOCAL_STATE = os.path.join(
    os.environ["LOCALAPPDATA"], r"Google\Chrome\User Data\Local State"
)


def _decrypt_value(enc_value: bytes, key: bytes = None) -> str:
    """解密 Cookie 值（支持 v10 AES-GCM 与 v20 旧版 DPAPI）"""
    if not enc_value:
        return ""
    # v10: 前缀 v10 + 12字节nonce + ciphertext+tag
    if enc_value[:3] == b"v10":
        if not key:
            return ""
        nonce = enc_value[3:15]
        ciphertext = enc_value[15:]
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        try:
            return cipher.decrypt_and_verify(ciphertext[:-16], ciphertext[-16:]).decode("utf-8")
        except Exception:
            return ""
    # 旧版 DPAPI
    try:
        return win32crypt.CryptUnprotectData(enc_value, None, None, None, 0)[1].decode("utf-8")
    except Exception:
        return ""


def _get_aes_key(local_state_path: str) -> bytes | None:
    """从 Local State 解密 Cookie 加密密钥"""
    if not os.path.exists(local_state_path):
        return None
    import json
    with open(local_state_path, encoding="utf-8") as f:
        local_state = json.load(f)
    enc_key = local_state.get("os_crypt", {}).get("encrypted_key", "")
    if not enc_key:
        return None
    import base64
    try:
        key = base64.b64decode(enc_key)
        key = key[5:]  # 去掉 DPAPI 前缀 "DPAPI"
        return win32crypt.CryptUnprotectData(key, None, None, None, 0)[1]
    except Exception:
        return None


def extract_lingxing_cookie() -> str:
    """从 Edge/Chrome Cookie 库提取领星 Cookie 头

    用 sqlite3 只读 immutable URI 模式读取，绕过浏览器对 Cookie 文件的写锁。
    """
    cookie_db = None
    local_state = None
    for db, ls in ((EDGE_COOKIE, EDGE_LOCAL_STATE), (CHROME_COOKIE, CHROME_LOCAL_STATE)):
        if os.path.exists(db):
            cookie_db, local_state = db, ls
            break
    if not cookie_db:
        raise FileNotFoundError("未找到 Edge/Chrome Cookie 数据库")

    key = _get_aes_key(local_state)

    # 只读 immutable 模式：绕过浏览器写锁（WinError 32）
    uri = "file:" + cookie_db.replace("\\", "/") + "?mode=ro&immutable=1"

    cookie_parts = []
    try:
        conn = sqlite3.connect(uri, uri=True)
        cur = conn.cursor()
        cur.execute(
            "SELECT host_key, name, encrypted_value FROM cookies "
            "WHERE host_key LIKE '%lingxing%'"
        )
        rows = cur.fetchall()
        conn.close()

        for host, name, enc in rows:
            value = _decrypt_value(bytes(enc), key)
            if value:
                cookie_parts.append(f"{name}={value}")
    except Exception as e:
        # 兜底：尝试复制（若锁已释放）
        tmp_dir = tempfile.mkdtemp()
        tmp_db = os.path.join(tmp_dir, "cookies.db")
        try:
            shutil.copy2(cookie_db, tmp_db)
            conn = sqlite3.connect(tmp_db)
            cur = conn.cursor()
            cur.execute(
                "SELECT host_key, name, encrypted_value FROM cookies "
                "WHERE host_key LIKE '%lingxing%'"
            )
            rows = cur.fetchall()
            conn.close()
            for host, name, enc in rows:
                value = _decrypt_value(bytes(enc), key)
                if value:
                    cookie_parts.append(f"{name}={value}")
        except Exception as e2:
            raise RuntimeError(f"读取 Cookie 失败: {e2}") from e
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return "; ".join(cookie_parts)


def build_headers(cookie: str) -> dict:
    """构造领星内部接口请求头"""
    # 从 cookie 中提取 authToken（可能需要 URL 解码）
    def _extract(name: str) -> str:
        for part in cookie.split(";"):
            part = part.strip()
            if part.startswith(name + "="):
                return part[len(name) + 1:]
        return ""

    tok = _extract("auth-token") or _extract("authToken") or _extract("token")
    return {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": "https://huizhixin.lingxing.com",
        "auth-token": tok,
        "x-ak-company-id": _extract("company_id") or "90136117059997696",
        "x-ak-env-key": _extract("env_key") or "huizhixin",
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-uid": _extract("uid") or "11054904",
        "x-ak-version": "3.8.9.3.0.005",
        "x-ak-zid": "1",
        "referer": "https://huizhixin.lingxing.com/erp/upcManage",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36",
        "Cookie": cookie,
    }


def get_upc_item(headers: dict, upc: str) -> dict | None:
    """按 UPC 精确查询"""
    offset = 0
    while offset < 2000:
        params = {
            "offset": offset, "length": 100, "search_code": upc, "search_date_type": 1,
            "sort_field": "gmt_create", "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        }
        data = requests.get(BASE, params=params, headers=headers, timeout=20).json()
        d = data.get("data") or {}
        items = d.get("list") or []
        target = next((i for i in items if i.get("commodity_code") == upc), None)
        if target:
            return target
        if len(items) < 100:
            break
        offset += 100
    return None


def main() -> int:
    args = sys.argv[1:]
    pairs = []
    for pair in args:
        if "=" in pair:
            upc, asin = pair.split("=", 1)
            pairs.append((upc.strip(), asin.strip()))
    if not pairs:
        pairs = DEFAULT_PAIRS

    print("[提取] 从 Edge/Chrome 读取领星 Cookie...")
    try:
        cookie = extract_lingxing_cookie()
    except Exception as e:
        print(f"[提取] 失败: {e}")
        print("提示：请先使用 Edge 登录 https://huizhixin.lingxing.com")
        return 1

    if not cookie or "auth" not in cookie.lower():
        print("[提取] 未找到领星 auth 相关 Cookie，请确认已在 Edge 登录领星")
        return 1

    headers = build_headers(cookie)
    print(f"[验证] 共 {len(pairs)} 个 UPC\n")
    results = []
    for upc, asin in pairs:
        item = get_upc_item(headers, upc)
        if not item:
            print(f"[{upc}] ❌ 接口未查到该 UPC")
            results.append(False)
            continue
        remark = str(item.get("remark") or "").strip()
        status = item.get("is_used_desc")
        match = remark == asin
        results.append(match)
        mark = "✅ 配对成功" if match else "❌ 不匹配"
        print(f"[{upc}] 备注={remark!r} 状态={status} 期望={asin} -> {mark}")

    ok = sum(results)
    print(f"\n{'='*50}")
    print(f"验证结果: {ok}/{len(pairs)} 成功")
    print("=" * 50)
    return 0 if ok == len(pairs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
