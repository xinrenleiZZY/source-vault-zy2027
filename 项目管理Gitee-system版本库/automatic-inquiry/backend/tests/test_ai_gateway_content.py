"""AI Gateway must never expose private reasoning as final content."""

import pytest

from app.ai_gateway import AIGatewayError, _final_message_content


def test_final_content_uses_only_content():
    assert _final_message_content({
        "content": "好的，麻烦报一下单价和工期。",
        "reasoning_content": "内部推理过程",
    }) == "好的，麻烦报一下单价和工期。"


def test_reasoning_content_is_never_used_as_fallback():
    with pytest.raises(AIGatewayError, match="reasoning_content"):
        _final_message_content({
            "content": "",
            "reasoning_content": "客户最后说好的。需要追问缺失字段。写：报价多少？",
        })


def test_multimodal_final_content_is_joined():
    assert _final_message_content({
        "content": [
            {"type": "text", "text": "请先"},
            {"type": "text", "text": "报价"},
        ],
    }) == "请先报价"
