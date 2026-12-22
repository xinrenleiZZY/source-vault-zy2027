"""
JXSpace 群聊配置页面
存放群聊 chat_id（可备注名称）
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import load_settings, save_settings
from PyQt5.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    InfoBar,
    LineEdit,
    MessageBoxBase,
    PrimaryPushButton,
    ScrollArea,
    SimpleCardWidget,
    StrongBodyLabel,
    SubtitleLabel,
    TitleLabel,
    TransparentToolButton,
)
from qfluentwidgets import FluentIcon as FIC


def new_id():
    return uuid.uuid4().hex[:8]


class ChatEditDialog(MessageBoxBase):
    def __init__(self, parent=None, data: dict = None):
        super().__init__(parent)
        self.data = data
        self.titleLabel = SubtitleLabel("编辑群聊" if data else "添加群聊")
        self._setup_ui()
        if data: self._load(data)
        self.widget.setMinimumWidth(480)

    def _setup_ui(self):
        self.viewLayout.addWidget(self.titleLabel)
        w = QWidget(); layout = QVBoxLayout(w); layout.setSpacing(12)
        layout.addWidget(BodyLabel("群聊名称"))
        self.name_edit = LineEdit(); self.name_edit.setPlaceholderText("如: 项目群")
        layout.addWidget(self.name_edit)
        layout.addWidget(BodyLabel("chat_id"))
        self.chat_id_edit = LineEdit(); self.chat_id_edit.setPlaceholderText("oc_xxxxxxxxxxxxxxxxxxxxx")
        layout.addWidget(self.chat_id_edit)
        layout.addStretch(); self.viewLayout.addWidget(w)

    def _load(self, data):
        self.name_edit.setText(data.get("name", ""))
        self.chat_id_edit.setText(data.get("chat_id", ""))

    def get_data(self):
        return {"name": self.name_edit.text().strip(), "chat_id": self.chat_id_edit.text().strip()}


class ChatConfigPage(ScrollArea):
    def __init__(self, parent):
        super().__init__()
        self.main = parent
        self.setObjectName("chatConfigPage")
        self._setup_ui()
        self._refresh()

    def _setup_ui(self):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        self._layout = QVBoxLayout(w); self._layout.setSpacing(12)
        self._layout.setContentsMargins(32, 24, 32, 24)
        header = QHBoxLayout()
        header.addWidget(TitleLabel("群聊配置"))
        header.addStretch()
        self._add_btn = PrimaryPushButton(FIC.ADD, "添加群聊")
        self._add_btn.clicked.connect(self._on_add)
        header.addWidget(self._add_btn)
        self._layout.addLayout(header)
        self._layout.addWidget(CaptionLabel("管理飞书群聊 ID，用于发送消息到指定群"))
        self._layout.addSpacing(4)
        self._container = QVBoxLayout(); self._container.setSpacing(8)
        self._layout.addLayout(self._container)
        self._layout.addStretch()
        self.setWidget(w); self.setWidgetResizable(True)

    def _refresh(self):
        while self._container.count():
            it = self._container.takeAt(0)
            if it is None:
                continue
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        settings = load_settings()
        chats = settings.get("chats", [])
        if not chats:
            lbl = BodyLabel("暂无群聊配置，点击上方「添加群聊」添加")
            lbl.setStyleSheet("color:#888;padding:16px 0;")
            self._container.addWidget(lbl)
            return
        for chat in chats:
            card = SimpleCardWidget(); card.setBorderRadius(10)
            row = QHBoxLayout(card); row.setContentsMargins(20, 12, 20, 12)
            col = QVBoxLayout(); col.setSpacing(2)
            col.addWidget(StrongBodyLabel(chat.get("name", "未命名")))
            col.addWidget(CaptionLabel(f"chat_id: {chat.get('chat_id', '')}"))
            row.addLayout(col, 1)
            acts = QHBoxLayout(); acts.setSpacing(4)
            cid = chat["id"]
            edit_btn = TransparentToolButton(FIC.EDIT); edit_btn.setToolTip("编辑")
            edit_btn.clicked.connect(lambda checked, x=cid: self._on_edit(x))
            acts.addWidget(edit_btn)
            del_btn = TransparentToolButton(FIC.DELETE); del_btn.setToolTip("删除")
            del_btn.clicked.connect(lambda checked, x=cid: self._on_delete(x))
            acts.addWidget(del_btn)
            row.addLayout(acts)
            self._container.addWidget(card)

    def _on_add(self):
        dlg = ChatEditDialog(self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["name"] or not data["chat_id"]: return
            data["id"] = new_id()
            s = load_settings(); s.setdefault("chats", []).append(data); save_settings(s)
            self._refresh(); InfoBar.success("成功", f"已添加群聊「{data['name']}」", parent=self)

    def _on_edit(self, cid):
        s = load_settings(); chats = s.get("chats", [])
        chat = next((c for c in chats if c["id"] == cid), None)
        if not chat: return
        dlg = ChatEditDialog(self, chat)
        if dlg.exec():
            data = dlg.get_data(); chat.update(data); save_settings(s)
            self._refresh(); InfoBar.success("成功", "已更新", parent=self)

    def _on_delete(self, cid):
        from PyQt5.QtWidgets import QMessageBox
        if QMessageBox.question(self, "确认", "确定要删除该群聊配置吗？", QMessageBox.Yes|QMessageBox.No) != QMessageBox.Yes: return
        s = load_settings(); s["chats"] = [c for c in s.get("chats", []) if c["id"] != cid]; save_settings(s); self._refresh()
