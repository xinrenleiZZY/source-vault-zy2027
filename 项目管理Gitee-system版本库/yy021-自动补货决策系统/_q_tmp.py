import asyncio
from sqlalchemy import text
from app.database import async_session_factory


async def main():
    async with async_session_factory() as s:
        async def q(sql):
            r = await s.execute(text(sql))
            return r.fetchall()
        print('AI_TODAY=', await q("SELECT count(*) FROM ai_evaluations WHERE calc_date='2026-08-31' AND eval_type='purchase_advice'"))
        print('AI_SAB=', await q("SELECT count(*) FROM ai_evaluations e JOIN products p ON p.asin=e.asin WHERE e.calc_date='2026-08-31' AND e.eval_type='purchase_advice' AND p.status=True AND p.product_level IN ('S','A','B')"))
        print('AI_TYPES=', await q("SELECT eval_type, count(*) FROM ai_evaluations GROUP BY eval_type"))
        await s.rollback()


asyncio.run(main())
