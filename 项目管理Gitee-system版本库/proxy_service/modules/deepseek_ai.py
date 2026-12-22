# -*- coding: utf-8 -*-
"""
DeepSeek AI 接口解析 — 自动构建可请求的领星 URL 接口和参数

输入：用户提供的领星接口信息（接口文档片段 / 抓包 URL / 说明文字）
输出：标准化的接口定义 {name, url, method, params, description}

调用 DeepSeek Chat API，返回 JSON 结构，前端可编辑后存入接口库。
"""
import json
import logging

import requests

from . import config

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是领星ERP（lingxingerp）开放接口专家。用户会提供一段领星接口的信息（可能是：
接口文档说明、抓包得到的URL、请求示例、cURL、或自然语言描述）。请分析并输出一个标准的接口定义。

【请求上下文（服务端已自动处理，无需你构造）】
- 请求方法 POST/GET，领星接口域名可能是 https://gw.lingxingerp.com（网关）或 https://huizhixin.lingxing.com（Web ERP）
- 请求头固定部分：Content-Type: application/json;charset=UTF-8、X-AK-Request-Source: erp、
  X-AK-Version: 3.8.9.3.0.121、X-AK-Platform: 1、X-AK-Language: zh
- 请求头动态部分（来自账号登录 cookie，服务端自动注入）：auth-token（登录凭证）、
  X-AK-Company-Id（公司ID）、X-AK-Uid（用户ID）、X-AK-Zid（分区）、X-AK-Env-Key（环境，huizhixin）

严格只输出一个 JSON 对象，格式如下，不要输出任何其他文字或markdown代码块标记：
{
  "name": "接口名称（简短中文，如：在线商品列表）",
  "url": "完整可请求的领星API地址（如 https://gw.lingxingerp.com/listing-api/api/product/showOnline）",
  "method": "POST 或 GET",
  "params": { "参数名": 示例值, ... },
  "description": "一句话接口用途说明"
}

规则（重要）：
- URL 必须原样保留用户提供的完整地址和域名，不得改写域名或路径；如果用户只给了路径（如
  /listing-api/api/product/showOnline），按路径特征补全域名（listing-api/global-tag 等网关类补
  https://gw.lingxingerp.com；/api/ 或 /erp/ 类补 https://huizhixin.lingxing.com）。
- 若用户提供了完整请求体（Payload / 请求示例 / cURL 的 -d），params 必须 1:1 还原其中的字段、
  值与类型，不得自行增删改、不得用默认值覆盖已有值；不确定含义的字段也原样保留
  （req_time_sequence 等前端序列字段可保留或省略）。
- 参数类型必须与原始请求一致：数组字段给数组（如 product_type: [1,2]、status: []、bind_ids: []），
  对象字段给对象（如 cg_price: {"left":"","right":"","symbol":"gt"}），不要用空字符串替代数组或对象
  ——类型错误是接口返回空数据/报错的常见原因。
- cURL 请解析出 method、URL、-H 中与业务相关的部分和 -d/--data 的 JSON body；请求头中由服务端
  注入的 auth-token、X-AK-* 等不要放进 params。
- 只有当用户只给说明、没有请求示例时，才允许用行业默认值补全：分页接口给 offset=0、length=200；
  搜索接口给 search_field、exact_search 等；时间区间给 begin_date/end_date（YYYY-MM-DD）；
  涉及店铺/分类的给对应 id 字段。
- 输出必须是合法 JSON。"""


def ai_parse(text: str, api_key: str = "") -> dict:
    """调用 DeepSeek 解析接口信息，返回接口定义 dict"""
    text = (text or "").strip()
    if not text:
        raise ValueError("请输入领星接口信息（URL/文档/说明）")
    key = api_key or config.DEEPSEEK_API_KEY
    if not key or key.startswith("sk-") is False and len(key) < 20:
        raise ValueError("未配置 DeepSeek API Key")

    try:
        resp = requests.post(
            config.DEEPSEEK_API_URL,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": text},
                ],
                "temperature": 0.3,
                "stream": False,
            },
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return _extract_json(content)
    except requests.RequestException as e:
        raise RuntimeError(f"DeepSeek 调用失败: {e}")
    except (KeyError, IndexError, ValueError) as e:
        raise RuntimeError(f"DeepSeek 返回解析失败: {e} → {content[:200] if 'content' in dir() else ''}")


def _extract_json(content: str) -> dict:
    """从 AI 返回中提取 JSON（容忍 ```json 围栏、夹杂说明文字、多个对象等）"""
    content = (content or "").strip()

    def _try_parse(text):
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    # 1) 直接解析
    result = _try_parse(content)
    if result is None:
        # 2) 去 markdown 围栏后再解析
        cleaned = "\n".join(
            l for l in content.splitlines() if not l.lstrip().startswith("```")
        ).strip()
        result = _try_parse(cleaned)
    if result is None:
        # 3) 括号配对扫描：容忍 AI 夹杂说明文字/输出多个对象，优先取含 url 字段的对象
        candidates = []
        start = content.find("{")
        while start != -1:
            depth = 0
            for i in range(start, len(content)):
                ch = content[i]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        obj = _try_parse(content[start:i + 1])
                        if obj:
                            candidates.append(obj)
                        break
            start = content.find("{", start + 1)
        if not candidates:
            raise ValueError(f"AI 未返回有效 JSON: {content[:200]}")
        result = next((c for c in candidates if "url" in c), candidates[0])

    return _normalize(result)


def _normalize(result: dict) -> dict:
    """规范化并校验 AI 解析结果（URL 补全/校验、method 归一化）"""
    return {
        "name": str(result.get("name") or "未命名接口").strip(),
        "url": _normalize_url(str(result.get("url") or "").strip()),
        "method": str(result.get("method") or "POST").upper(),
        "params": result.get("params") if isinstance(result.get("params"), dict) else {},
        "description": str(result.get("description", "")).strip(),
    }


def _normalize_url(url: str) -> str:
    """URL 规范化：补 scheme、补域名；非法 URL 报错（避免 AI 幻觉导致接入失败）"""
    if url.startswith("/"):
        url = "https://gw.lingxingerp.com" + url
    elif url and not url.startswith(("http://", "https://")):
        url = "https://" + url
    if not url.startswith(("http://", "https://")):
        raise ValueError("AI 未返回有效 URL")
    return url
