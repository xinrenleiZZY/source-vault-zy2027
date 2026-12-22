"""临时脚本：修复节日产品 AI 文案（仅针对今日 SAB 重算的受影响产品）

运行方式：拷贝至容器内 `docker exec -i api python /app/_fix_festival_ai.py`
"""
import asyncio
from datetime import date
from sqlalchemy import select
from app.database import async_session_factory
from app.models.product import Product
from app.models.calculation import CalculationResult
from app.models.ai_evaluation import AiEvaluation
from app.tasks.calculation_tasks import _analyze_inventory, _calc_festival_window, get_daily_summary
from app.services import ai_eval


async def main():
    async with async_session_factory() as s:
        today = date.today()
        # 仅针对今日 SAB 重算的产品（calc_date=today, logic_version=1）
        calc_asins = (await s.execute(
            select(CalculationResult.asin).where(
                CalculationResult.calc_date == today,
                CalculationResult.logic_version == 1,
            ).distinct()
        )).scalars().all()
        print("TODAY_CALC_COUNT=", len(calc_asins))

        affected = []
        for asin in calc_asins:
            p = (await s.execute(
                select(Product).where(Product.asin == asin)
            )).scalar_one_or_none()
            if p is None or not getattr(p, "festival", None):
                continue
            try:
                inv = await _analyze_inventory(p.asin, s)
                fw = await _calc_festival_window(p, s, inv)
            except Exception as e:
                fw = None
                print("IDENTIFY_ERR", p.asin, e)
            if fw:
                affected.append(p.asin)
        print("AFFECTED_COUNT=", len(affected))
        print("AFFECTED=", affected)

        if not affected:
            print("NO_AFFECTED_FESTIVAL_PRODUCTS")
            return

        # 删除受影响产品今天已生成的 purchase_advice AI 记录（强制重新生成）
        recs = (await s.execute(
            select(AiEvaluation).where(
                AiEvaluation.asin.in_(affected),
                AiEvaluation.eval_type == "purchase_advice",
                AiEvaluation.calc_date == today,
            )
        )).scalars().all()
        for r in recs:
            await s.delete(r)
        await s.commit()
        print("DELETED_PURCHASE_ADVICE=", len(recs))

        # 重新评估每个受影响产品（新 prompt：节日窗口口径）
        ok = fail = 0
        for asin in affected:
            try:
                out = await ai_eval.evaluate_purchase(asin, s)
                if out.get("status") == "success":
                    ok += 1
                else:
                    fail += 1
            except Exception as e:
                fail += 1
                print("REEVAL_ERR", asin, e)
        print("REEVAL_OK=", ok, "REEVAL_FAIL=", fail)

        # 重新生成日报 AI（使日报正文与新的逐品文案一致）
        try:
            summary = await get_daily_summary(s, include_results=True)
            if ai_eval.ai_enabled():
                await ai_eval.generate_daily_report_ai(summary, s)
                print("DAILY_REPORT_REGEN=OK")
            else:
                print("DAILY_REPORT_REGEN=SKIP_AI_DISABLED")
        except Exception as e:
            print("DAILY_REPORT_REGEN_ERR", e)


asyncio.run(main())
