"""采购对接表分享链接 → 本地 xlsx。

现状（2026-12-18 实测）：分类表 L 列是 QNAP 文件站单文件分享链接
`http://<ip>:5000/share.cgi?ssid=<ssid>`。直接 GET 只返回 HTML 分享页，
必须在分享页 HTML 里读出 `LINK_NAME`，再用
`share.cgi?ssid=…&filename=<urlencode(LINK_NAME)>&openfolder=forcedownload`
才拿到真文件（不带 filename 时返回的是 zip，里面装着那个 xlsx）。
"""

from __future__ import annotations

import io
import re
import time
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import requests

__all__ = ["PurchaseLinkError", "download_purchase_xlsx", "is_qnap_share"]

_TIMEOUT = 60.0
_XLSX_SUFFIXES = (".xlsx", ".xlsm")
_LINK_NAME_RE = re.compile(r'LINK_NAME\s*=\s*"([^"]+)"')
_UNSAFE_RE = re.compile(r'[\\/:*?"<>|\s]+')
_DOWNLOAD_ERRORS = (requests.RequestException, OSError)


class PurchaseLinkError(RuntimeError):
    """采购对接表链接下载/解析失败。"""


def is_qnap_share(url: str) -> bool:
    """是不是 QNAP 文件站的单文件分享链接（`.../share.cgi?ssid=...`）。

    Args:
        url: 表里填的链接。

    Returns:
        是 QNAP 分享链返回 True。
    """
    lowered = (url or "").lower()
    return "share.cgi" in lowered and "ssid=" in lowered


def _safe_name(name: str) -> str:
    """把链接里的文件名洗成安全的本地文件名（统一 .xlsx 后缀）。

    Args:
        name: 原始文件名。

    Returns:
        安全文件名。
    """
    stem = name.rsplit("/", 1)[-1]
    if stem.lower().endswith(_XLSX_SUFFIXES):
        stem = Path(stem).stem
    cleaned = _UNSAFE_RE.sub("_", stem).strip("_") or "purchase"
    return f"{cleaned}.xlsx"


def _ssid(url: str) -> str:
    """取 URL 查询串里的 `ssid`。"""
    values = parse_qs(urlparse(url).query).get("ssid") or []
    return values[0] if values else ""


def _save_xlsx(payload: bytes, dest_dir: Path, name_hint: str) -> Path:
    """把响应字节落成 xlsx（响应是 zip 包时解出里面的第一个 xlsx）。

    Args:
        payload: HTTP 响应体。
        dest_dir: 落盘目录。
        name_hint: 文件名提示。

    Returns:
        落盘后的路径。

    Raises:
        PurchaseLinkError: 既不是 xlsx 也不是含 xlsx 的 zip。
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    inner_name = ""
    data = payload
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            inner = [
                item
                for item in archive.namelist()
                if item.lower().endswith(_XLSX_SUFFIXES)
            ]
            if inner:
                inner_name = inner[0]
                data = archive.read(inner[0])
    except zipfile.BadZipFile as exc:
        raise PurchaseLinkError(f"下载到的不是 Excel / zip：{exc}") from exc
    target = dest_dir / _safe_name(inner_name or name_hint)
    if target.exists():
        return target
    try:
        target.write_bytes(data)
    except PermissionError:
        target = target.with_name(f"{target.stem}_{time.strftime('%Y%m%d%H%M%S')}{target.suffix}")
        try:
            target.write_bytes(data)
        except PermissionError as exc:
            raise PurchaseLinkError(f"采购表文件被占用，写不进去：{exc}") from exc
    return target


def _page_text(page: object) -> str:
    """分享页文本：优先按 UTF-8 解 `content`。

    `requests` 对没写 charset 的 HTML 会默认 ISO-8859-1，`page.text` 拿到的中文
    就是乱码（LINK_NAME 跟着乱，落盘文件名也变乱码）。

    Args:
        page: `requests.Response`（测试里可能是只有 content/text 的替身）。

    Returns:
        解码后的文本。
    """
    raw = getattr(page, "content", b"") or b""
    if raw:
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
    return str(getattr(page, "text", "") or "")


def _download_qnap(url: str, dest_dir: Path) -> Path:
    """QNAP 单文件分享链：先从分享页拿文件名，再带 filename 强制下载。

    Args:
        url: `share.cgi?ssid=...` 分享链接。
        dest_dir: 落盘目录。

    Returns:
        本地 xlsx 路径。

    Raises:
        PurchaseLinkError: 网络失败、分享页里拿不到文件名、或下载内容不是 Excel。
    """
    try:
        page = requests.get(url, timeout=_TIMEOUT)
        page.raise_for_status()
    except _DOWNLOAD_ERRORS as exc:
        raise PurchaseLinkError(f"打开分享页失败：{exc}") from exc
    match = _LINK_NAME_RE.search(_page_text(page))
    if not match:
        raise PurchaseLinkError("分享页里找不到 LINK_NAME（链接失效或不是单文件分享）")
    name = match.group(1)
    ssid = _ssid(url)
    base = url.split("?", 1)[0]
    forced = (
        f"{base}?ssid={ssid}&filename={quote(name)}"
        "&openfolder=forcedownload&_dc=1"
    )
    try:
        response = requests.get(forced, timeout=_TIMEOUT)
        response.raise_for_status()
    except _DOWNLOAD_ERRORS as exc:
        raise PurchaseLinkError(f"下载采购对接表失败：{exc}") from exc
    return _save_xlsx(response.content, dest_dir, name)


def _download_direct(url: str, dest_dir: Path) -> Path:
    """非 QNAP 链接：直接 GET 当作 xlsx 下载。

    Args:
        url: 直链。
        dest_dir: 落盘目录。

    Returns:
        本地 xlsx 路径。

    Raises:
        PurchaseLinkError: 网络失败或内容不是 Excel。
    """
    try:
        response = requests.get(url, timeout=_TIMEOUT)
        response.raise_for_status()
    except _DOWNLOAD_ERRORS as exc:
        raise PurchaseLinkError(f"下载采购对接表失败：{exc}") from exc
    name = Path(urlparse(url).path).name or "purchase.xlsx"
    return _save_xlsx(response.content, dest_dir, name)


def download_purchase_xlsx(url: str, dest_dir: Path) -> Path:
    """按表里的链接把采购对接表下到 `dest_dir`。

    Args:
        url: 分类表 L 列里的链接。
        dest_dir: 落盘目录（不存在会自动建）。

    Returns:
        本地 xlsx 路径。

    Raises:
        PurchaseLinkError: 链接为空或下载失败。
    """
    text = (url or "").strip()
    if not text:
        raise PurchaseLinkError("链接为空")
    if is_qnap_share(text):
        return _download_qnap(text, dest_dir)
    return _download_direct(text, dest_dir)
