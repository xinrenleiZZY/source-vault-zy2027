# -*- coding: utf-8 -*-
"""AI 采购建议「落库后异步复评」

背景：计算链里的 AI 综合评估发生在**本条结果落库之前**，只能读到"上一版"已落库结果
      （实测：AI 输入里的"最新计算"仍是前一日的行），因此 AI 结论常带上一版口径，
      典型表现是"AI 说无法赶上采购窗口 / 判观察，而规则已判立即采购"。

方案：结果落库后由调度任务异步复评 —— 读取**刚落库的当次结果**重跑 AI，并把结论写入
      score_detail["AI复评"]。默认只记录、不改写等级/数量；参数 `ai_reeval_apply=1` 时
      按复评结论覆盖（写 score_detail["AI复评否决"]），实现"异步否决"。

相关参数（参数页可调）：
  ai_reeval_after_persist  是否启用（1=启用，默认1）
  ai_reeval_max_per_run    每轮最多复评几条（默认20，控制 AI 成本）
  ai_reeval_apply          复评结论是否覆盖等级/数量（1=覆盖，默认0 只记录）
"""

import asyncio
import json
import logging
from datetime import date, datetime

from sqlalchemy import or_, select

from app.database import async_session_factory
from app.models.calculation import CalculationResult
from app.services import ai_eval
from app.services.config_service import get_param

logger = logging.getLogger(__name__)

REEVAL_KEY = "AI复评"           # score_detail 中的复评结论键
APPLY_KEY = "AI复评否决"         # 复评覆盖时的记录键
REEVAL_EVAL_TYPE = "purchase_advice_reeval"
CANDIDATE_LEVELS = ("立即采购", "观察", "建议采购")
DEFAULT_MAX_PER_RUN = 20


def _to_int(v) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _norm(v: str | None) -> str:
    """等级归一（建议采购≈立即采购）"""
    v = (v or "").strip()
    return "立即采购" if v in ("立即采购", "建议采购") else v


def build_reeval_entry(ai_out: dict | None, final_level: str | None, final_qty: int | None,
                       *, applied: bool = False) -> dict:
    """纯函数：把 AI 复评输出整理成写入 score_detail 的结构（可单测）"""
    ai_out = ai_out or {}
    conclusion = (ai_out.get("conclusion") or "").strip()
    return {
        "conclusion": conclusion or None,
        "suggested_qty": _to_int(ai_out.get("suggested_qty")),
        "status": ai_out.get("status"),
        "reason": str(ai_out.get("reason") or ai_out.get("error") or "")[:500],
        "evaluated_at": datetime.now().isoformat(timespec="seconds"),
        "基于": f"当次结果（{final_level or '-'} / {final_qty if final_qty is not None else '-'}件）",
        "与最终等级一致": bool(conclusion) and _norm(conclusion) == _norm(final_level),
        "已按复评覆盖": applied,
    }


def merge_detail_json(raw: str | None, updates: dict) -> str:
    """纯函数：把 updates 合并进 score_detail JSON 字符串（保留原有键）"""
    detail: dict = {}
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                detail = parsed
        except (json.JSONDecodeError, TypeError):
            detail = {}
    detail.update(updates)
    return json.dumps(detail, ensure_ascii=False)


async def _enabled(session) -> tuple[bool, int, bool]:
    """读参数 → (启用, 每轮上限, 是否覆盖)"""
    enabled = int(await get_param(session, "ai_reeval_after_persist") or 1) == 1
    limit = int(await get_param(session, "ai_reeval_max_per_run") or DEFAULT_MAX_PER_RUN)
    apply_ = int(await get_param(session, "ai_reeval_apply") or 0) == 1
    return enabled, max(limit, 1), apply_


async def reeval_one(asin: str, session=None, *, apply_override: bool | None = None) -> dict:
    """对单个 ASIN 做一次"落库后复评"；返回统计 dict（skipped/error/conclusion）"""
    own_session = session is None
    session = session or async_session_factory()
    try:
        if not ai_eval.ai_enabled():
            return {"asin": asin, "skipped": "AI未启用"}
        enabled, _limit, apply_default = await _enabled(session)
        if not enabled and apply_override is None:
            return {"asin": asin, "skipped": "复评未启用"}
        apply_ = apply_default if apply_override is None else bool(apply_override)

        result = (await session.execute(
            select(CalculationResult)
            .where(CalculationResult.asin == asin)
            .order_by(CalculationResult.calc_date.desc(), CalculationResult.id.desc())
            .limit(1)
        )).scalar_one_or_none()
        if result is None:
            return {"asin": asin, "skipped": "无计算结果"}
        try:
            detail = json.loads(result.score_detail or "{}")
        except (json.JSONDecodeError, TypeError):
            detail = {}
        if isinstance(detail, dict) and REEVAL_KEY in detail:
            return {"asin": asin, "skipped": "已有复评"}

        ai_out = await ai_eval.evaluate_purchase(asin, session, eval_type=REEVAL_EVAL_TYPE)
        conclusion = (ai_out.get("conclusion") or "").strip()
        # 复评结论=暂停/终止/观察，且当次等级为可采购 → 若参数允许则覆盖（异步否决）
        veto = apply_ and conclusion in ("暂停", "终止", "观察") \
            and _norm(result.purchase_level) == "立即采购"
        entry = build_reeval_entry(ai_out, result.purchase_level, result.suggested_qty, applied=veto)
        updates = {REEVAL_KEY: entry}
        if veto:
            updates[APPLY_KEY] = {
                "conclusion": conclusion,
                "detail": "复评否决采购：按落库后 AI 复评结论覆盖等级与建议量",
                "原等级": result.purchase_level,
                "原建议量": result.suggested_qty,
            }
            result.purchase_level = {"暂停": "暂停", "终止": "终止"}.get(conclusion, "观察")
            result.purchase_trigger = "无需采购"
            result.suggested_qty = 0
            result.batch_plan = json.dumps({"batches": [], "total_qty": 0}, ensure_ascii=False)
        result.score_detail = merge_detail_json(result.score_detail, updates)
        await session.commit()
        return {"asin": asin, "conclusion": conclusion or None,
                "与最终等级一致": entry["与最终等级一致"], "已覆盖": veto}
    except Exception as e:  # noqa: BLE001
        logger.warning("[%s] AI 复评失败: %s", asin, e)
        try:
            await session.rollback()
        except Exception:  # noqa: BLE001
            pass
        return {"asin": asin, "error": str(e)[:200]}
    finally:
        if own_session:
            await session.close()


async def reeval_pending(limit: int | None = None, concurrency: int = 2) -> dict:
    """批量复评：当次结果中"可执行决策且尚无复评"的产品"""
    async with async_session_factory() as session:
        enabled, cfg_limit, apply_ = await _enabled(session)
        if not enabled:
            return {"enabled": False, "total": 0}
        if not ai_eval.ai_enabled():
            return {"enabled": True, "total": 0, "skipped": "AI未启用"}
        limit = min(limit or cfg_limit, cfg_limit)
        rows = (await session.execute(
            select(CalculationResult.asin)
            .where(
                CalculationResult.calc_date == date.today(),
                or_(CalculationResult.suggested_qty > 0,
                    CalculationResult.purchase_level.in_(CANDIDATE_LEVELS)),
                CalculationResult.score_detail.isnot(None),
                CalculationResult.score_detail.notlike(f"%{REEVAL_KEY}%"),
            )
            .order_by(CalculationResult.purchase_score.desc().nullslast())
            .limit(limit)
        )).scalars().all()
    if not rows:
        return {"enabled": True, "total": 0, "apply": apply_}

    sem = asyncio.Semaphore(max(concurrency, 1))
    stats = {"enabled": True, "total": len(rows), "done": 0, "changed": 0,
             "inconsistent": 0, "skipped": 0, "errors": [], "apply": apply_}

    async def _one(asin: str) -> None:
        async with sem:
            async with async_session_factory() as s:
                r = await reeval_one(asin, s)
            stats["done"] += 1
            if r.get("error"):
                stats["errors"].append(f"{asin}: {r['error']}")
            elif r.get("skipped"):
                stats["skipped"] += 1
            else:
                if r.get("已覆盖"):
                    stats["changed"] += 1
                if r.get("与最终等级一致") is False:
                    stats["inconsistent"] += 1

    await asyncio.gather(*(_one(a) for a in rows))
    logger.info("AI 复评完成: %s", {k: v for k, v in stats.items() if k != "errors"})
    return stats
