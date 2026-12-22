"""通用访问工具。租户资源判断转发到 IAMResourceGrant 服务。"""
from __future__ import annotations

def client_ip_from_headers(
    x_forwarded_for: str | None,
    x_real_ip: str | None,
    fallback: str | None,
) -> str:
    """优先使用 Nginx 注入的真实客户端 IP，并拒绝空值/异常长值。"""
    candidate = ""
    if x_forwarded_for:
        candidate = x_forwarded_for.split(",", 1)[0].strip()
    if not candidate and x_real_ip:
        candidate = x_real_ip.strip()
    if not candidate and fallback:
        candidate = fallback.strip()
    normalized = (candidate or "unknown")[:80]
    # Docker Desktop 网关通常来自内部 rewrite；它不是可区分的用户真实 IP。
    if normalized in {"172.23.0.1", "::ffff:172.23.0.1"}:
        return "来源IP未识别"
    return normalized
