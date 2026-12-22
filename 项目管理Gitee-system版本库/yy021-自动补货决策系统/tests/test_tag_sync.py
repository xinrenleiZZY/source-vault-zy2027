"""领星产品标签接口接入测试。"""

import json

from scraper import lingxing_tag_scraper as tag_scraper


def test_fetch_tags_prefers_station_proxy(monkeypatch):
    """标签请求优先走服务站，避免依赖本机 auth-token。"""
    expected = [{
        "relationId": "30pcs paper sticker elf photo frames",
        "sid": 106,
        "tagInfos": [
            {"globalTagId": "1", "tagName": "圣诞节"},
            {"globalTagId": "2", "tagName": "26年"},
        ],
    }]
    captured: dict = {}

    def fake_station_proxy(**kwargs):
        captured.update(kwargs)
        return {"success": True, "data": expected, "total": 1}

    monkeypatch.setattr("app.services.lx_station.station_proxy", fake_station_proxy)
    monkeypatch.setattr("app.services.raw_store.collect_raw", lambda *a, **k: None)

    bind = [{"sid": 106, "relationId": "30pcs paper sticker elf photo frames"}]
    assert tag_scraper.fetch_tags(bind, 1) == expected
    assert captured["url"] == tag_scraper.API_URL
    assert captured["body"] == {"bindDetail": bind}


def test_clean_tags_maps_relation_by_store_and_msku(monkeypatch, tmp_path):
    """清洗必须按 sid+relationId 匹配，避免跨店铺同 MSKU 串号。"""
    raw_path = tmp_path / "msku_tags_raw.jsonl"
    tags_path = tmp_path / "tags_full.json"
    response = [{
        "relationId": "30pcs paper sticker elf photo frames",
        "sid": 106,
        "tagInfos": [
            {"globalTagId": "1", "tagName": "圣诞节"},
            {"globalTagId": "2", "tagName": "26年"},
        ],
    }]
    raw_path.write_text(
        json.dumps({"products": [], "data": response}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(tag_scraper, "RAW_JSONL_PATH", str(raw_path))
    monkeypatch.setattr(tag_scraper, "TAGS_JSON_PATH", str(tags_path))
    monkeypatch.setattr(tag_scraper, "read_all_products", lambda: [{
        "asin": "B0HDPGH756",
        "mskus": [{"store_id": 106, "msku": "30pcs paper sticker elf photo frames"}],
    }])

    stats = tag_scraper.clean_tags()
    tags = json.loads(tags_path.read_text(encoding="utf-8"))
    assert [t["tagName"] for t in tags["B0HDPGH756"]] == ["圣诞节", "26年"]
    assert stats["tagged_asins"] == 1
