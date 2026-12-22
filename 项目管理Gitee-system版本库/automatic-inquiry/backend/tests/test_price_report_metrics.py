from app import report


def test_report_search_and_contact_counts_are_unique():
    offers = [
        {"shop_name": "宏印翔包装制品", "offer_id": "1"},
        {"shop_name": "宏印翔包装制品", "offer_id": "2"},
        {"shop_name": "万宝成印刷工厂", "offer_id": "3"},
        {"shop_name": "gzbmh2018", "offer_id": "4"},
    ]
    contacts = [
        {"shop_name": "gzbmh2018", "status": "opened"},
        {"shop_name": "gzbmh2018", "status": "opened"},
        {"shop_name": "失败商家", "status": "failed"},
    ]

    assert report._unique_search_shops(offers) == 3
    assert report._unique_contacted_shops(contacts) == 1


def test_report_creator_uses_display_name_then_username():
    assert report._creator_name({"created_by_name": "陈庆莹", "created_by": "qingying"}) == "陈庆莹"
    assert report._creator_name({"created_by": "qingying"}) == "qingying"
    assert report._creator_name({}) == "未记录"
