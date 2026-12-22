# -*- coding: utf-8 -*-
"""
全局配置文件
"""
import time

# 1. 领星ERP基础配置
LINGXING_URL = "https://huizhixin.lingxing.com/"
USERNAME = "xiazhanggui"
PASSWORD = "123amazoncom"

# 2. 各规则商品筛选配置，每个规则可独立配置
# filter_type 可选：负责人 / 国家 / 店铺（对应弹窗下拉）；为 None 则不筛选
# filter_value 为对应筛选值
RULE_FILTERS = {
    "fba": {
        "负责人": "运营-李玉怡",
        "国家": "北美洲\美国",
        "店铺": "",
        "通知用户": "运营-李玉怡",
        "通知方式": "飞书", # 邮件，飞书
        "MSKU": "",
        "父ASIN": "",
        "ASIN":"B0DMCXWPLK"
    },
    "listing": {
        "负责人": "古金萍",
        "国家": "",
        "店铺": "",
        "商品维度": "MSKU",
        "通知用户": "古金萍",
        "通知方式": "飞书",
        "MSKU": "tropical fish",
        "父ASIN": "",
        "ASIN":""
    },
    "buybox": {
        "负责人": "吴君怡",
        "国家": "北美洲\美国",
        "店铺": "",
        "通知用户": "吴君怡",
        "通知方式": "飞书",
        "MSKU": "",
        "父ASIN": "B0D8KVPJRL",
        "ASIN":""
    },
}


# 3. FBA费用预警阈值
FBA_RISE_LIMIT = 0.01    # 上升阈值
FBA_DROP_LIMIT = 0.01    # 下降阈值

# 4. 运行配置
HEADLESS = False         # False=显示浏览器，True=无头运行
SLOW_MO = 500            # 操作延时(ms)，防页面没加载完
RETRY_TIMES = 2          # 重试次数

# 5. 自动生成规则名称
def get_rule_name(rule_type):
    return f"{rule_type}{time.strftime('%m%d')}_自动创建"