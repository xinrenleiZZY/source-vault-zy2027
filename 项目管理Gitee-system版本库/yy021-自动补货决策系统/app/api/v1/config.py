"""自定义参数配置 API 路由"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.product import Product
from app.services import config_service

router = APIRouter()


class ConfigUpdate(BaseModel):
    # 必须显式指定单个字段，并与 URL 中的 key 一致，禁止整页/批量隐式覆盖
    key: str
    value: str
    # 页面加载时看到的服务端值；被其他人改过后拒绝覆盖
    expected_value: str
    operator: str  # 人工修改必须明确记录操作人


@router.get("")
async def list_params(session: AsyncSession = Depends(get_session)):
    """列出所有可自定义参数（当前值/默认值/说明）"""
    return await config_service.get_all_params(session)


def _split_asins(raw) -> set:
    return config_service.split_asins(raw)


async def _apply_listing_override(session: AsyncSession, key: str) -> None:
    """排除/保留列表保存后立即应用到产品状态（否则要等重新导入才生效）"""
    if key == "listing_exclude_asins":
        exclude = _split_asins(await config_service.get_param(session, "listing_exclude_asins"))
        keep = _split_asins(await config_service.get_param(session, "listing_keep_asins"))
        to_disable = exclude - keep
        if to_disable:
            await session.execute(
                update(Product)
                .where(Product.asin.in_(sorted(to_disable)), Product.status == True)  # noqa: E712
                .values(status=False, status_text="已排除")
            )
    elif key == "listing_keep_asins":
        keep = _split_asins(await config_service.get_param(session, "listing_keep_asins"))
        if keep:
            await session.execute(
                update(Product)
                .where(Product.asin.in_(sorted(keep)), Product.status == False)  # noqa: E712
                .values(status=True, status_text="在售")
            )
    else:
        return
    await session.commit()
    # 手动改动 ASIN 列表 → 记录操作时间并置待刷新（10 分钟内重新清洗刷新状态）
    await config_service.touch_asin_list(session)


@router.get("/audits", summary="参数变更历史（谁/何时/旧值/新值）")
async def list_param_audits(
    key: str | None = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
):
    """Phase 1 / G-12：回答"谁把日报范围改成 3 个生命周期"。"""
    return await config_service.list_audits(session, key=key, limit=limit)


@router.put("/{key}")
async def update_param(
    key: str,
    body: ConfigUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """显式修改单个指定参数（带操作人和并发版本校验）。"""
    if body.key.strip() != key:
        raise HTTPException(status_code=400, detail="请求体 key 必须与 URL 中的参数 key 一致")
    operator = body.operator.strip()
    if not operator:
        raise HTTPException(status_code=400, detail="必须填写操作人")
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",", 1)[0].strip()
    client_ip = forwarded or (request.client.host if request.client else None)
    user_agent = (request.headers.get("user-agent") or "")[:300] or None
    try:
        result = await config_service.set_param(session, key, body.value,
                                               operator=operator, source="api",
                                               expected_value=body.expected_value,
                                               client_ip=client_ip,
                                               user_agent=user_agent)
        await _apply_listing_override(session, key)
        return result
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except config_service.ConfigConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
