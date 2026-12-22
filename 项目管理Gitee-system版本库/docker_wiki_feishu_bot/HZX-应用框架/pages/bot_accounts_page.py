"""
HZX 应用机器人配置页面
存放每个机器人的 APP_ID / APP_SECRET / open_id
"""
import sys, os, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QVBoxLayout, QHBoxLayout, QWidget
from qfluentwidgets import (
    ScrollArea, TitleLabel, CaptionLabel, BodyLabel,
    StrongBodyLabel, SimpleCardWidget, PrimaryPushButton,
    PushButton, LineEdit, TextEdit, SwitchButton,
    InfoBar, FluentIcon as FIC, MessageBoxBase, SubtitleLabel,
    TransparentToolButton,
)
from config import load_settings, save_settings


def new_id():
    return uuid.uuid4().hex[:8]


# ===== 编辑对话框 =====
class BotEditDialog(MessageBoxBase):
    def __init__(self, parent=None, data: dict = None):
        super().__init__(parent)
        self.data = data
        self.titleLabel = SubtitleLabel("编辑应用机器人" if data else "添加应用机器人")
        self._setup_ui()
        if data:
            self._load(data)
        self.widget.setMinimumWidth(480)

    def _setup_ui(self):
        self.viewLayout.addWidget(self.titleLabel)
        w = QWidget(); layout = QVBoxLayout(w); layout.setSpacing(12)
        layout.addWidget(BodyLabel("备注名称"))
        self.name_edit = LineEdit(); self.name_edit.setPlaceholderText("如: 二号虾掌柜")
        layout.addWidget(self.name_edit)
        layout.addWidget(BodyLabel("App ID"))
        self.app_id_edit = LineEdit(); self.app_id_edit.setPlaceholderText("cli_xxxxxxxxxxxxxx")
        layout.addWidget(self.app_id_edit)
        layout.addWidget(BodyLabel("App Secret"))
        self.app_secret_edit = LineEdit(); self.app_secret_edit.setPlaceholderText("xxxxxxxxxxxxxxxx")
        layout.addWidget(self.app_secret_edit)
        layout.addWidget(BodyLabel("Bot open_id（可选，用于 @）"))
        self.open_id_edit = LineEdit(); self.open_id_edit.setPlaceholderText("ou_xxxxxxxxxxxxxxxxxxxxx")
        layout.addWidget(self.open_id_edit)
        layout.addStretch()
        self.viewLayout.addWidget(w)

    def _load(self, data):
        self.name_edit.setText(data.get("name", ""))
        self.app_id_edit.setText(data.get("app_id", ""))
        self.app_secret_edit.setText(data.get("app_secret", ""))
        self.open_id_edit.setText(data.get("open_id", ""))

    def get_data(self):
        return {
            "name": self.name_edit.text().strip(),
            "app_id": self.app_id_edit.text().strip(),
            "app_secret": self.app_secret_edit.text().strip(),
            "open_id": self.open_id_edit.text().strip(),
        }


class BotAccountsPage(ScrollArea):
    def __init__(self, parent):
        super().__init__()
        self.main = parent
        self.setObjectName("botAccountsPage")
        self._setup_ui()
        self._refresh()

    def _setup_ui(self):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        self._layout = QVBoxLayout(w); self._layout.setSpacing(12)
        self._layout.setContentsMargins(32, 24, 32, 24)
        header = QHBoxLayout()
        header.addWidget(TitleLabel("应用机器人"))
        header.addStretch()
        self._add_btn = PrimaryPushButton(FIC.ADD, "添加机器人")
        self._add_btn.clicked.connect(self._on_add)
        header.addWidget(self._add_btn)
        self._layout.addLayout(header)
        self._layout.addWidget(CaptionLabel("管理飞书自建应用机器人凭证，用于发送消息"))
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
        bots = settings.get("bot_accounts", [])
        if not bots:
            lbl = BodyLabel("暂无应用机器人，点击上方「添加机器人」添加")
            lbl.setStyleSheet("color:#888;padding:16px 0;")
            self._container.addWidget(lbl)
            return
        for bot in bots:
            card = SimpleCardWidget(); card.setBorderRadius(10)
            row = QHBoxLayout(card); row.setContentsMargins(20, 12, 20, 12)
            col = QVBoxLayout(); col.setSpacing(2)
            col.addWidget(StrongBodyLabel(bot.get("name", "未命名")))
            col.addWidget(CaptionLabel(f"APP_ID: {bot.get('app_id', '')[:20]}..."))
            if bot.get("open_id"):
                col.addWidget(CaptionLabel(f"open_id: {bot.get('open_id', '')}"))
            row.addLayout(col, 1)
            acts = QHBoxLayout(); acts.setSpacing(4)
            eid = bot["id"]
            edit_btn = TransparentToolButton(FIC.EDIT); edit_btn.setToolTip("编辑")
            edit_btn.clicked.connect(lambda checked, x=eid: self._on_edit(x))
            acts.addWidget(edit_btn)
            del_btn = TransparentToolButton(FIC.DELETE); del_btn.setToolTip("删除")
            del_btn.clicked.connect(lambda checked, x=eid: self._on_delete(x))
            acts.addWidget(del_btn)
            row.addLayout(acts)
            self._container.addWidget(card)

    def _on_add(self):
        dlg = BotEditDialog(self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["name"] or not data["app_id"] or not data["app_secret"]:
                InfoBar.warning("提示", "名称、APP_ID、APP_Secret 为必填", parent=self)
                return
            data["id"] = new_id()
            s = load_settings(); s.setdefault("bot_accounts", []).append(data); save_settings(s)
            self._refresh(); InfoBar.success("成功", f"已添加机器人「{data['name']}」", parent=self)

    def _on_edit(self, bid):
        s = load_settings(); bots = s.get("bot_accounts", [])
        bot = next((b for b in bots if b["id"] == bid), None)
        if not bot: return
        dlg = BotEditDialog(self, bot)
        if dlg.exec():
            data = dlg.get_data()
            if not data["name"] or not data["app_id"] or not data["app_secret"]: return
            bot.update(data); save_settings(s)
            self._refresh(); InfoBar.success("成功", "已更新", parent=self)

    def _on_delete(self, bid):
        from PyQt5.QtWidgets import QMessageBox
        if QMessageBox.question(self, "确认", "确定要删除该机器人配置吗？", QMessageBox.Yes|QMessageBox.No) != QMessageBox.Yes:
            return
        s = load_settings()
        s["bot_accounts"] = [b for b in s.get("bot_accounts", []) if b["id"] != bid]
        save_settings(s); self._refresh()
