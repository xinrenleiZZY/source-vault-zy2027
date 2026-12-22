from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select

import app.services.old_product_advance_add as advance_service
from app.database import async_session_factory
from app.models.festival_calendar import FestivalCalendar
from app.models.old_product_advance_add import OldProductAdvanceAddResult
from app.models.product import Product
from app.services.old_product_advance_add import (
    add_advance_add_exclusions,
    delete_advance_add_exclusion,
    get_daily_advance_add_summary,
    get_visible_result,
    is_advance_add_excluded,
    list_advance_add_results,
    refresh_for_asin,
    scan_old_product_advance_add,
)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_old_product_advance_add_end_to_end(monkeypatch):
    today = date.today()
    asin = "B0ADVADD01"
    listing_date = today + timedelta(days=30)

    async def fake_cycle_metrics(asin_value, start_date, end_date):
        assert end_date >= start_date
        if asin_value == "B0ADVBLK01":
            return {
                "sales_quantity": 200,
                "sales_amount": 5000,
                "gross_profit": -500,
                "gross_rate": -0.1,
                "ad_spend": None,
            }
        return {
            "sales_quantity": 600,
            "sales_amount": 10000,
            "gross_profit": 1500,
            "gross_rate": 0.15,
            "ad_spend": 500,
        }

    monkeypatch.setattr(
        advance_service,
        "load_previous_cycle_metrics",
        fake_cycle_metrics,
    )
    async with async_session_factory() as session:
        session.add(Product(
            asin=asin,
            product_name="老品提前加订测试产品",
            product_stage="老品",
            product_type="节日产品",
            festival="圣诞节",
            stars=4.2,
            box_quantity=60,
            afn_fulfillable_quantity=100,
            afn_reserved_quantity=10,
            quantity=20,
            afn_inbound_shipped_quantity=30,
            purchase_on_order=40,
            status=True,
        ))
        session.add(FestivalCalendar(
            festival="圣诞节",
            listing_start=datetime.combine(listing_date, datetime.min.time()),
            festival_date=datetime.combine(listing_date + timedelta(days=60), datetime.min.time()),
            festival_end=datetime.combine(listing_date + timedelta(days=90), datetime.min.time()),
        ))
        await session.commit()

        payload = await refresh_for_asin(
            session,
            asin,
            today,
            generate_ai=True,
            force_ai=True,
            commit=False,
        )
        await session.commit()
        assert payload is not None
        assert payload["decision"]["key"] == "observe"
        assert payload["decision"]["title"] == "老品季节性提前加订-建议观察"
        assert payload["history"]["period_start"] < payload["history"]["period_end"]
        assert payload["history"]["sales"] == 600
        assert payload["history"]["profit_rate"] == pytest.approx(0.15)
        assert payload["history"]["ad_spend"] == pytest.approx(500)
        assert payload["inventory"]["current_inventory"] == 200
        assert payload["inventory"]["fba_fc_transfers"] == 0
        assert payload["inventory"]["in_transit_total"] == 70
        assert payload["quantity"]["first_add_qty"] == 540
        assert payload["quantity"]["final_add_qty"] == 0
        assert payload["quantity"]["first_batch_completed_by_in_transit"] is True
        assert payload["ai"]["status"] == "fallback"
        assert any("Listing 评分低于4.3" in issue for issue in payload["data_issues"])

        row = await session.get(OldProductAdvanceAddResult, payload["id"])
        assert row is not None
        assert row.visible is True
        assert row.listing_date == listing_date

        # 分析日期维度：昨天和今天各保留一行，同日重算覆盖当天的行。
        await refresh_for_asin(
            session,
            asin,
            today - timedelta(days=1),
            generate_ai=False,
            commit=True,
        )
        history_count = (
            await session.execute(
                select(func.count()).select_from(OldProductAdvanceAddResult).where(
                    OldProductAdvanceAddResult.asin == asin,
                    OldProductAdvanceAddResult.listing_date == listing_date,
                )
            )
        ).scalar_one()
        assert history_count == 2
        details = await list_advance_add_results(
            session,
            analysis_date=today,
            asins=[asin],
        )
        assert details["summary"]["observe"] == 1
        assert details["items"][0]["decision"]["label"] == "观察"

    stats = await scan_old_product_advance_add(today=today, generate_ai=True)
    assert stats["total"] >= 1
    assert stats["triggered"] == 1
    assert stats["observe"] == 1
    assert not stats["errors"]

    async with async_session_factory() as session:
        row = await session.get(OldProductAdvanceAddResult, payload["id"])
        assert row is not None
        assert row.ai_status == "fallback"
        assert "0%至15%" in (row.ai_analysis or "")

    blocked_asin = "B0ADVBLK01"
    async with async_session_factory() as session:
        session.add(Product(
            asin=blocked_asin,
            product_name="负利润提前加订测试产品",
            product_stage="老品",
            product_type="节日产品",
            festival="万圣节",
            stars=4.8,
            box_quantity=50,
            status=True,
        ))
        session.add(FestivalCalendar(
            festival="万圣节",
            listing_start=datetime.combine(today + timedelta(days=20), datetime.min.time()),
            festival_date=datetime.combine(today + timedelta(days=60), datetime.min.time()),
            festival_end=datetime.combine(today + timedelta(days=80), datetime.min.time()),
        ))
        await session.commit()

        blocked_payload = await refresh_for_asin(
            session, blocked_asin, today, generate_ai=False
        )
        assert blocked_payload is not None
        assert blocked_payload["decision"]["key"] == "blocked"
        assert blocked_payload["decision"]["visible"] is True
        assert blocked_payload["decision"]["title"] == "老品季节性提前加订-禁止加订"
        assert blocked_payload["decision"]["label"] == "禁止加订"
        assert blocked_payload["quantity"]["final_add_qty"] == 0
        assert await get_visible_result(session, blocked_asin, today) is not None
        daily_summary = await get_daily_advance_add_summary(session, today=today)
        assert daily_summary == {
            "total": 2,
            "purchase": 0,
            "observe": 1,
            "data_missing": 0,
            "blocked": 1,
        }


@pytest.mark.integration
@pytest.mark.asyncio
async def test_excluded_asin_skips_advance_add_analysis():
    asin = "B0EXCL0001"
    async with async_session_factory() as session:
        await add_advance_add_exclusions(session, [asin.lower()])
        assert await is_advance_add_excluded(session, asin) is True

        payload = await refresh_for_asin(session, asin, date.today())
        assert payload is None

        assert await delete_advance_add_exclusion(session, asin) is True
        assert await is_advance_add_excluded(session, asin) is False
