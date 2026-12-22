"""
JXSpace 用户配置页面
存放用户 open_id（可备注名称，区分用户和机器人）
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
    ComboBox,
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


class UserEditDialog(MessageBoxBase):
    def __init__(self, parent=None, data: dict = None):
        super().__init__(parent)
        self.data = data
        self.titleLabel = SubtitleLabel("编辑用户" if data else "添加用户")
        self._setup_ui()
        if data: self._load(data)
        self.widget.setMinimumWidth(480)

    def _setup_ui(self):
        self.viewLayout.addWidget(self.titleLabel)
        w = QWidget(); layout = QVBoxLayout(w); layout.setSpacing(12)
        layout.addWidget(BodyLabel("备注名称"))
        self.name_edit = LineEdit(); self.name_edit.setPlaceholderText("如: 张三 / 二号虾掌柜机器人")
        layout.addWidget(self.name_edit)
        layout.addWidget(BodyLabel("类型"))
        self.type_combo = ComboBox()
        self.type_combo.addItems(["用户", "应用机器人"])
        layout.addWidget(self.type_combo)
        layout.addWidget(BodyLabel("open_id"))
        self.open_id_edit = LineEdit(); self.open_id_edit.setPlaceholderText("ou_xxxxxxxxxxxxxxxxxxxxx")
        layout.addWidget(self.open_id_edit)
        layout.addStretch(); self.viewLayout.addWidget(w)

    def _load(self, data):
        self.name_edit.setText(data.get("name", ""))
        self.type_combo.setCurrentIndex(0 if data.get("type", "user") == "user" else 1)
        self.open_id_edit.setText(data.get("open_id", ""))

    def get_data(self):
        return {
            "name": self.name_edit.text().strip(),
            "type": "user" if self.type_combo.currentIndex() == 0 else "bot",
            "open_id": self.open_id_edit.text().strip(),
        }


class UserConfigPage(ScrollArea):
    def __init__(self, parent):
        super().__init__()
        self.main = parent
        self.setObjectName("userConfigPage")
        self._setup_ui()
        self._refresh()

    def _setup_ui(self):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        self._layout = QVBoxLayout(w); self._layout.setSpacing(12)
        self._layout.setContentsMargins(32, 24, 32, 24)
        header = QHBoxLayout()
        header.addWidget(TitleLabel("用户管理"))
        header.addStretch()
        self._add_btn = PrimaryPushButton(FIC.ADD, "添加用户")
        self._add_btn.clicked.connect(self._on_add)
        header.addWidget(self._add_btn)
        self._layout.addLayout(header)
        self._layout.addWidget(CaptionLabel("管理用户和应用机器人的 open_id，用于 @ 指定人"))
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
        users = settings.get("users", [])
        if not users:
            lbl = BodyLabel("暂无用户配置，点击上方「添加用户」添加")
            lbl.setStyleSheet("color:#888;padding:16px 0;")
            self._container.addWidget(lbl)
            return
        for u in users:
            card = SimpleCardWidget(); card.setBorderRadius(10)
            row = QHBoxLayout(card); row.setContentsMargins(20, 12, 20, 12)
            col = QVBoxLayout(); col.setSpacing(2)
            col.addWidget(StrongBodyLabel(u.get("name", "未命名")))
            t = "👤 用户" if u.get("type") == "user" else "🤖 机器人"
            col.addWidget(CaptionLabel(f"{t} | open_id: {u.get('open_id', '')}"))
            row.addLayout(col, 1)
            acts = QHBoxLayout(); acts.setSpacing(4)
            uid = u["id"]
            edit_btn = TransparentToolButton(FIC.EDIT); edit_btn.setToolTip("编辑")
            edit_btn.clicked.connect(lambda checked, x=uid: self._on_edit(x))
            acts.addWidget(edit_btn)
            del_btn = TransparentToolButton(FIC.DELETE); del_btn.setToolTip("删除")
            del_btn.clicked.connect(lambda checked, x=uid: self._on_delete(x))
            acts.addWidget(del_btn)
            row.addLayout(acts)
            self._container.addWidget(card)

    def _on_add(self):
        dlg = UserEditDialog(self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["name"] or not data["open_id"]: return
            data["id"] = new_id()
            s = load_settings(); s.setdefault("users", []).append(data); save_settings(s)
            self._refresh(); InfoBar.success("成功", f"已添加用户「{data['name']}」", parent=self)

    def _on_edit(self, uid):
        s = load_settings(); users = s.get("users", [])
        u = next((x for x in users if x["id"] == uid), None)
        if not u: return
        dlg = UserEditDialog(self, u)
        if dlg.exec():
            data = dlg.get_data(); u.update(data); save_settings(s)
            self._refresh(); InfoBar.success("成功", "已更新", parent=self)

    def _on_delete(self, uid):
        from PyQt5.QtWidgets import QMessageBox
        if QMessageBox.question(self, "确认", "确定要删除吗？", QMessageBox.Yes|QMessageBox.No) != QMessageBox.Yes: return
        s = load_settings(); s["users"] = [x for x in s.get("users", []) if x["id"] != uid]; save_settings(s); self._refresh()
