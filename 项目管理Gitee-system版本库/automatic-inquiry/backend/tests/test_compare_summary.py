"""比价表简洁字段归一化回归测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import repo


CASES = [
    ({"moq": "1件起批"}, "moq", "1（件）"),
    ({"moq": "500套起订"}, "moq", "500（套）"),
    ({"moq": "一张起订"}, "moq", "1（张）"),
    ({"freight": "商品不含运费"}, "freight", "不含运费"),
    ({"freight": "包邮"}, "freight", "包邮"),
    ({"freight": "运费另议"}, "freight", "运费另议"),
    ({"sample_lead_time": "打样周期约48小时（首样）"}, "sample_lead_time", "48小时（首样）"),
    ({"bulk_lead_time": "大货交期约2至3天左右"}, "bulk_lead_time", "2-3天"),
    ({"bulk_lead_time": "1000多张，10-15天左右（400套起）"}, "bulk_lead_time", "10-15天"),
    ({"sample_fee_refundable": "大货可退还"}, "sample_fee_refundable", "金额待补·可退"),
    ({"sample_fee_refundable": "打样费不退"}, "sample_fee_refundable", "金额待补·不退"),
    ({"sample_fee_refundable": "打样费50元，做大货可退"}, "sample_fee_refundable", "50元·可退"),
    ({"sample_fee_refundable": "打样费一个图30元，大货可以返"},
     "sample_fee_refundable", "30元·可退"),
    ({"sample_fee_refundable": "打样费80元；大货满300个可抵扣"},
     "sample_fee_refundable", "80元·可抵大货款"),
    ({"sample_fee_refundable": "打样实收（具体金额未报），大货可抵扣货款"},
     "sample_fee_refundable", "金额待补·可抵大货款"),
    ({"price_incl_sample_fee": "125元/套"}, "price_incl_sample_fee", "¥125"),
    ({"defect_rate": "次品率约1%左右"}, "defect_rate", "1%"),
    ({"nda": "支持签订保密协议"}, "nda", "可签"),
]

for source, key, expected in CASES:
    actual = repo.compare_summary_fields(source)[key]
    assert actual == expected, f"{source} => {actual!r}, expected {expected!r}"

headers, rows = repo.compare_export_rows([], concise=True)
assert headers[4:13] == [
    "起订量", "运费", "打样工期", "大货工期", "打样费可退",
    "大货不退含样费价", "次品率", "保密协议", "次品条款确认",
]
assert rows == []

risk_headers, risk_rows = repo.compare_export_rows([{
    "defect_terms_confirmation": "不接受我方5%次品率，抽检规则也不认可",
}], concise=True)
assert risk_headers[-1] == "次品条款确认"
assert risk_rows[0][-1] == "风险｜不接受我方5%次品率，抽检规则也不认可"
assert repo.defect_terms_has_risk("接受我方5%次品率和20套抽检规则") is False
assert repo.defect_terms_has_risk("不能接受我方抽检规则") is True
assert repo.sample_fee_has_amount("打样费一个图30元，大货可以返") is True
assert repo.sample_fee_has_amount("可退") is False
assert repo.sample_fee_has_amount("1000张起可退样品费") is False

print("compare-summary: PASS")
