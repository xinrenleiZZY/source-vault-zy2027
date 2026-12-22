"""基础设施防腐层：外部系统交互全部封装在此，并把原始数据转成领域对象。"""

from .feishu import ChatClient, FeishuClient, MessageClient, SheetClient

__all__ = [
    "ChatClient",
    "FeishuClient",
    "MessageClient",
    "SheetClient",
]
