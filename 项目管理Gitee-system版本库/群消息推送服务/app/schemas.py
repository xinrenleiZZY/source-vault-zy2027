"""接口请求 / 响应模型（pydantic v2）。"""

from __future__ import annotations

import ast
from typing import Any, Dict, List, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class ColumnDef(BaseModel):
    """自定义列定义"""

    model_config = ConfigDict(extra="allow")

    key: str
    label: Optional[str] = None
    aliases: List[str] = Field(default_factory=list)


class SendRequest(BaseModel):
    """群消息推送请求（核心接口）

    rows 支持二维列表：
        [["店铺","运营","缺陷项","缺陷率","APR","状态","费用"], ...]
    也支持字典列表：
        [{"店铺": "...", "运营": "...", "缺陷项": "...", ...}]
    """

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    rows: List[Any] = Field(default_factory=list, description="待推送的列表数据")
    columns: Optional[List[Any]] = Field(
        default=None, description="列定义，不传则按默认 7 列顺序解析"
    )
    title: Optional[str] = Field(default=None, description="消息标题")
    target: Optional[str] = Field(
        default=None,
        description="目标群：群名称或 chat_id；传 all/全部 则群发 FEISHU_GROUPS 里的所有群；缺省用默认群",
    )
    channel: Optional[str] = Field(
        default=None, description="发送通道 auto/app/webhook"
    )
    mode: Optional[str] = Field(
        default=None, description="消息形态 card/post/post_md/text"
    )
    at: bool = Field(default=True, description="是否 @ 到对应运营")
    only_issues: bool = Field(
        default=False, description="只推送严重/关注的条目，过滤正常项"
    )
    source: Optional[str] = Field(default=None, description="来源标识，便于追溯")
    note: Optional[str] = Field(default=None, description="消息末尾附加说明")
    dry_run: bool = Field(
        default=False, description="只看渲染结果，不真正发送（用于预览/联调）"
    )

    @field_validator("rows", mode="before")
    @classmethod
    def _rows_is_list(cls, value: Any) -> Any:
        if value is None:
            return []
        if isinstance(value, (list, tuple)):
            return list(value)
        raise ValueError("rows 必须是二维列表或字典列表")

    def row_limit(self, limit: int) -> None:
        if len(self.rows) > limit:
            raise ValueError(
                f"rows 超过上限：最多 {limit} 行，当前 {len(self.rows)} 行"
            )


class PreviewRequest(SendRequest):
    """消息预览请求：只渲染，不发送"""

    dry_run: bool = True


class SendResponse(BaseModel):
    """统一响应信封"""

    code: int = 0
    message: str = "ok"
    data: Optional[Dict[str, Any]] = None
    meta: Optional[Dict[str, Any]] = None


class GroupDef(BaseModel):
    """可前端维护的群配置。"""

    model_config = ConfigDict(extra="ignore")

    name: str = ""
    chat_id: str

    @field_validator("name", "chat_id", mode="before")
    @classmethod
    def _strip_group(cls, value: Any) -> str:
        return str(value or "").strip()


class RobotCreate(BaseModel):
    """飞书应用机器人或群机器人配置。"""

    model_config = ConfigDict(extra="ignore")

    name: str
    app_id: str = ""
    app_secret: str = ""
    webhook_url: str = ""
    channel: str = "auto"
    inherit_env: bool = False
    enabled: bool = True


class RobotUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: Optional[str] = None
    app_id: Optional[str] = None
    app_secret: Optional[str] = None
    webhook_url: Optional[str] = None
    channel: Optional[str] = None
    inherit_env: Optional[bool] = None
    enabled: Optional[bool] = None
    clear_app_secret: bool = False
    clear_webhook: bool = False

    def changes(self) -> Dict[str, Any]:
        return self.model_dump(exclude_none=True)


class PersonnelCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    user_id: str
    aliases: List[str] = Field(default_factory=list)
    enabled: bool = True


class PersonnelUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: Optional[str] = None
    user_id: Optional[str] = None
    aliases: Optional[List[str]] = None
    enabled: Optional[bool] = None

    def changes(self) -> Dict[str, Any]:
        return self.model_dump(exclude_none=True)


class ServiceUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: Optional[str] = None
    description: Optional[str] = None
    bot_id: Optional[int] = None
    default_chat_id: Optional[str] = None
    groups: Optional[List[GroupDef]] = None
    config: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None

    def changes(self) -> Dict[str, Any]:
        data = self.model_dump(exclude_none=True)
        if "groups" in data:
            data["groups"] = [
                {"name": item["name"], "chat_id": item["chat_id"]}
                for item in data["groups"]
            ]
        return data


def _parse_nested_sequence(value: Any) -> List[Any]:
    """解析外层列表字符串；仅当每个元素本身仍是结构化记录时展开。"""
    if not isinstance(value, str) or not value.strip().startswith("["):
        return []
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return []
    if not isinstance(parsed, list) or not parsed:
        return []
    nested_strings = all(
        isinstance(item, (list, tuple, dict))
        or (isinstance(item, str) and item.strip().startswith("["))
        for item in parsed
    )
    return parsed if nested_strings else []


class CouponSendRequest(BaseModel):
    """Coupon 服务的两个业务参数：@ 人员和警告店铺列表。"""

    model_config = ConfigDict(extra="forbid")

    personnel: List[Any] = Field(
        min_length=1,
        validation_alias=AliasChoices(
            "personnel",
            "at_personnel",
            "people",
            "mentions",
            "当前店铺_pro",
            "glv['当前店铺_pro']",
        ),
        description="人员列表；二维列表时读取中间一列的运营名称",
    )
    warning_stores: List[Any] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "warning_stores",
            "stores",
            "warning_store_list",
            "failure_shops",
            "FailureShop",
            "glv['FailureShop']",
        ),
        description="失败店铺列表；列表字面量时读取第一个元素，允许为空",
    )
    mode: Optional[str] = Field(
        default=None,
        description="消息形态 post_md/post/card/text；默认读取服务配置",
    )
    target: Optional[str] = Field(
        default=None,
        description="可选目标群；缺省使用服务配置的默认群",
    )

    @field_validator("personnel", mode="before")
    @classmethod
    def _clean_personnel(cls, values: Any) -> List[str]:
        if values is None:
            raise ValueError("人员列表不能为空")
        items: List[Any] = list(values) if isinstance(values, (list, tuple)) else [values]
        expanded: List[Any] = []
        for item in items:
            parsed_items = _parse_nested_sequence(item)
            expanded.extend(parsed_items if parsed_items else [item])
        cleaned: List[str] = []
        seen: set[str] = set()
        for value in expanded:
            text = ""
            if isinstance(value, dict):
                text = str(
                    value.get("operator")
                    or value.get("name")
                    or value.get("personnel")
                    or ""
                ).strip()
            elif isinstance(value, (list, tuple)):
                text = str(value[1] if len(value) >= 2 else value[0] if value else "").strip()
            else:
                text = str(value or "").strip()
                if text.startswith("["):
                    try:
                        parsed = ast.literal_eval(text)
                    except (ValueError, SyntaxError):
                        parsed = None
                    if isinstance(parsed, (list, tuple)) and parsed:
                        text = str(
                            parsed[1] if len(parsed) >= 2 else parsed[0]
                        ).strip()
            if text and text not in seen:
                cleaned.append(text)
                seen.add(text)
        if not cleaned:
            raise ValueError("人员列表不能为空")
        return cleaned

    @field_validator("warning_stores", mode="before")
    @classmethod
    def _clean_warning_stores(cls, values: Any) -> List[str]:
        if values is None:
            return []
        items: List[Any] = list(values) if isinstance(values, (list, tuple)) else [values]
        expanded: List[Any] = []
        for item in items:
            parsed_items = _parse_nested_sequence(item)
            expanded.extend(parsed_items if parsed_items else [item])
        cleaned: List[str] = []
        seen: set[str] = set()
        for value in expanded:
            store = ""
            if isinstance(value, dict):
                store = str(
                    value.get("store")
                    or value.get("account")
                    or value.get("name")
                    or ""
                ).strip()
            elif isinstance(value, (list, tuple)):
                store = str(value[0] if value else "").strip()
            else:
                store = str(value or "").strip()
                if store.startswith("["):
                    try:
                        parsed = ast.literal_eval(store)
                    except (ValueError, SyntaxError):
                        parsed = None
                    if isinstance(parsed, (list, tuple)) and parsed:
                        store = str(parsed[0]).strip()
            if store and store not in seen:
                cleaned.append(store)
                seen.add(store)
        return cleaned
