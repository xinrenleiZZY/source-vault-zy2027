"""ASIN 文本解析：把用户粘贴的多行/逗号/杂文本归一成 ASIN 列表

产品页（上传比对、清洗、排除/保留列表）与计算结果页（多项精确搜索）共用同一口径，
避免两处各写一套正则导致"同一份粘贴内容在不同页面识别结果不一致"。
"""

from __future__ import annotations

import re

# 10 位字母数字（ASIN 形态）；B0 开头的 10 位优先按"从整段文本里抠出来"处理
_ASIN_TOKEN = re.compile(r"[A-Z0-9]{10}")
_B0_ASIN = re.compile(r"B0[A-Z0-9]{8}")
_SEPARATORS = re.compile(r"[\s,;，；、\t|]+")


def parse_asins(value) -> list[str]:
    """str / list[str] → 去重保序的 ASIN 列表

    规则（与产品页上传比对一致）：
    - 按空白、逗号（中英文）、分号、顿号、竖线切分；
    - 大写归一；能抠出 B0 开头的 10 位则取之，否则要求整项为 10 位字母数字；
    - 空项与非法项丢弃，重复项去重。
    """
    out: list[str] = []
    items = value if isinstance(value, (list, tuple, set)) else [value]
    for item in items:
        for token in _SEPARATORS.split(str(item or "")):
            token = token.strip().upper()
            if not token:
                continue
            m = _B0_ASIN.search(token)
            if m:
                token = m.group(0)
            elif not _ASIN_TOKEN.fullmatch(token):
                continue
            if token not in out:
                out.append(token)
    return out
