"""Supported AI provider presets and business route metadata."""

from __future__ import annotations


PROVIDER_PRESETS: list[dict] = [
    {
        "provider_id": "deepseek",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "protocol": "openai_compatible",
        "models": ["deepseek-flash", "deepseek-chat", "deepseek-reasoner"],
    },
    {
        "provider_id": "volcengine",
        "name": "火山引擎",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "protocol": "openai_compatible",
        "models": [],
    },
    {
        "provider_id": "aliyun",
        "name": "阿里云百炼",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "protocol": "openai_compatible",
        "models": ["qwen-plus", "qwen-max", "qwen-vl-max"],
    },
    {
        "provider_id": "siliconflow",
        "name": "硅基流动",
        "base_url": "https://api.siliconflow.cn/v1",
        "protocol": "openai_compatible",
        "models": [],
    },
    {
        "provider_id": "bigmodel",
        "name": "智谱 BigModel",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "protocol": "openai_compatible",
        "models": ["glm-4-plus", "glm-4-flash", "glm-4v-plus"],
    },
    {
        "provider_id": "kimi",
        "name": "Kimi / Moonshot",
        "base_url": "https://api.moonshot.cn/v1",
        "protocol": "openai_compatible",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"],
    },
    {
        "provider_id": "minimax",
        "name": "MiniMax",
        "base_url": "https://api.minimaxi.com/v1",
        "protocol": "openai_compatible",
        "models": ["MiniMax-Text-01", "abab6.5s-chat"],
    },
    {
        "provider_id": "openrouter",
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "protocol": "openai_compatible",
        "models": [],
    },
    {
        "provider_id": "openai",
        "name": "OpenAI GPT",
        "base_url": "https://api.openai.com/v1",
        "protocol": "openai_compatible",
        "models": [
            "gpt-6.1-sol",
            "gpt-6-astra",
            "gpt-6-luna",
            "gpt-6.1-terra",
        ],
    },
    {
        "provider_id": "custom",
        "name": "自定义 OpenAI 兼容接口",
        "base_url": "",
        "protocol": "openai_compatible",
        "models": [],
    },
]


AI_ROUTE_LABELS: dict[str, str] = {
    "campaign_preflight": "任务启动前需求预检",
    "product_screen": "商品名称审核",
    "quote_stage1": "报价解析·第一阶段",
    "quote_stage1_evidence_repair": "报价解析·证据修复",
    "quote_stage2": "报价解析·字段提取",
    "quote_stage2_evidence_repair": "字段提取·证据修复",
    "compose_reply": "追问话术生成",
    "session_compact": "会话历史压缩",
}


def preset(provider_id: str) -> dict | None:
    return next(
        (item for item in PROVIDER_PRESETS if item["provider_id"] == provider_id),
        None,
    )
