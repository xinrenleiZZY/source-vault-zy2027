"""
HZX 定时任务管理页面（分页面2）
- 创建/编辑/删除定时任务
- 配置飞书 Webhook、消息内容、@人员
- 设置调度方式（间隔 / cron）
"""
import sys, os, json
from datetime import datetime

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QWidget, QLabel,
    QDialog, QFormLayout, QDialogButtonBox,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QGroupBox,
)
from PyQt5.QtGui import QColor

from qfluentwidgets import (
    ScrollArea, TitleLabel, CaptionLabel, BodyLabel,
    StrongBodyLabel, SimpleCardWidget, PrimaryPushButton,
    PushButton, LineEdit, TextEdit, ComboBox, SpinBox,
    SwitchButton, InfoBar, InfoBarPosition, FluentIcon as FIC,
    HorizontalFlipView, MessageBoxBase, SubtitleLabel,
    ToolButton, TransparentToolButton,
)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from task_engine import load_tasks, save_tasks, default_task, new_task_id, find_task
from config import load_settings, save_settings


# ===== 创建/编辑任务对话框 =====
class TaskEditDialog(MessageBoxBase):
    """创建/编辑定时任务的对话框"""

    def __init__(self, parent=None, task: dict = None):
        super().__init__(parent)
        self.task = task
        self.titleLabel = SubtitleLabel("编辑定时任务" if task else "新建定时任务")
        self._setup_ui()
        if task:
            self._load_task(task)
        self.widget.setMinimumWidth(520)

    def _setup_ui(self):
        self.viewLayout.addWidget(self.titleLabel)

        # 表单布局
        self._form_widget = QWidget()
        layout = QVBoxLayout(self._form_widget)
        layout.setSpacing(12)

        # 任务名称
        row1 = QHBoxLayout()
        row1.addWidget(BodyLabel("任务名称"))
        self.name_edit = LineEdit()
        self.name_edit.setPlaceholderText("请输入任务名称")
        self.name_edit.setText("新定时任务")
        row1.addWidget(self.name_edit, 1)
        layout.addLayout(row1)

        # 调度类型
        row2 = QHBoxLayout()
        row2.addWidget(BodyLabel("调度方式"))
        self.schedule_combo = ComboBox()
        self.schedule_combo.addItems(["间隔执行（每N秒）", "Cron 表达式"])
        self.schedule_combo.currentIndexChanged.connect(self._on_schedule_type_change)
        row2.addWidget(self.schedule_combo, 1)
        layout.addLayout(row2)

        # 间隔设置
        self._interval_widget = QWidget()
        interval_layout = QHBoxLayout(self._interval_widget)
        interval_layout.setContentsMargins(0, 0, 0, 0)
        self.interval_spin = SpinBox()
        self.interval_spin.setRange(1, 999999)
        self.interval_spin.setValue(86400)
        self.interval_spin.setSingleStep(3600)
        interval_layout.addWidget(self.interval_spin, 1)
        self.interval_unit = ComboBox()
        self.interval_unit.addItems(["秒", "分钟", "小时"])
        self.interval_unit.setCurrentIndex(2)
        self.interval_unit.currentIndexChanged.connect(self._on_interval_unit_change)
        interval_layout.addWidget(self.interval_unit)
        interval_layout.addStretch()
        layout.addWidget(self._interval_widget)

        # Cron 表达式
        self._cron_widget = QWidget()
        cron_layout = QHBoxLayout(self._cron_widget)
        cron_layout.setContentsMargins(0, 0, 0, 0)
        self.cron_edit = LineEdit()
        self.cron_edit.setPlaceholderText("分 时 日 月 周（例: 0 9 * * * 表示每天9点）")
        self.cron_edit.setText("0 9 * * *")
        cron_layout.addWidget(self.cron_edit, 1)
        cron_layout.addStretch()
        self._cron_widget.setVisible(False)
        layout.addWidget(self._cron_widget)

        # 发送方式
        self._send_type = "webhook"

        # ====== 发送方式选择 ======
        send_row = QHBoxLayout()
        send_row.addWidget(BodyLabel("发送方式"))
        self.send_type_combo = ComboBox()
        self.send_type_combo.addItems(["Webhook（旧方式）", "应用机器人（推荐）"])
        self.send_type_combo.currentIndexChanged.connect(self._on_send_type_change)
        send_row.addWidget(self.send_type_combo, 1)
        layout.addLayout(send_row)

        # ====== API 方式配置区 ======
        self._api_widget = QWidget()
        api_layout = QVBoxLayout(self._api_widget)
        api_layout.setContentsMargins(0, 0, 0, 0)
        api_layout.setSpacing(10)
        self._api_widget.setVisible(False)

        # 选择机器人
        r1 = QHBoxLayout()
        r1.addWidget(BodyLabel("发送机器人"))
        self.bot_combo = ComboBox()
        r1.addWidget(self.bot_combo, 1)
        api_layout.addLayout(r1)

        # 选择目标（群聊/用户）
        r2 = QHBoxLayout()
        r2.addWidget(BodyLabel("发送到"))
        self.target_type_combo = ComboBox()
        self.target_type_combo.addItems(["群聊", "用户（私聊）"])
        self.target_type_combo.currentIndexChanged.connect(self._on_target_type_change)
        r2.addWidget(self.target_type_combo)
        self.chat_combo = ComboBox()
        r2.addWidget(self.chat_combo, 1)
        api_layout.addLayout(r2)

        api_layout.addStretch()
        layout.addWidget(self._api_widget)

        # ====== Webhook 方式配置区（旧）=====
        self._webhook_widget = QWidget()
        wh_layout = QVBoxLayout(self._webhook_widget)
        wh_layout.setContentsMargins(0, 0, 0, 0)
        wh_layout.setSpacing(10)

        # @相关人员
        row3 = QHBoxLayout()
        row3.addWidget(BodyLabel("@人员 ID"))
        self.at_edit = LineEdit()
        self.at_edit.setPlaceholderText("飞书用户ID，多个用逗号分隔")
        row3.addWidget(self.at_edit, 1)
        test_btn = PushButton(FIC.SEND, "测试")
        test_btn.setFixedWidth(60)
        test_btn.clicked.connect(self._on_test_at)
        row3.addWidget(test_btn)
        wh_layout.addLayout(row3)
        hint = BodyLabel("💡 以 ou_ 开头 → open_id，否则按 user_id 处理")
        hint.setStyleSheet("color:#888;font-size:12px;")
        wh_layout.addWidget(hint)

        # @所有人
        row4 = QHBoxLayout()
        row4.addWidget(BodyLabel("@所有人"))
        self.at_all_switch = SwitchButton()
        row4.addWidget(self.at_all_switch)
        row4.addStretch()
        wh_layout.addLayout(row4)

        layout.addWidget(self._webhook_widget)

        # ====== 消息内容 ======
        layout.addWidget(BodyLabel("消息内容"))
        self.message_edit = TextEdit()
        self.message_edit.setPlaceholderText("请输入要发送的消息内容...")
        self.message_edit.setMaximumHeight(100)
        self.message_edit.setText("定时任务提醒")
        layout.addWidget(self.message_edit)

        # ====== @ 用户选择（API 方式用）=====
        self._at_widget = QWidget()
        at_layout = QHBoxLayout(self._at_widget)
        at_layout.setContentsMargins(0, 0, 0, 0)
        at_layout.addWidget(BodyLabel("@用户"))
        self.at_user_combo = ComboBox()
        self.at_user_combo.setPlaceholderText("选择要 @ 的用户（可选）")
        at_layout.addWidget(self.at_user_combo, 1)
        self._at_widget.setVisible(False)
        layout.addWidget(self._at_widget)

        layout.addStretch()
        self._form_widget.setLayout(layout)
        self.viewLayout.addWidget(self._form_widget)

    def _on_schedule_type_change(self, idx):
        self._interval_widget.setVisible(idx == 0)
        self._cron_widget.setVisible(idx == 1)

    def _on_interval_unit_change(self, idx):
        multipliers = [1, 60, 3600]
        self.interval_spin.setSingleStep(multipliers[idx])

    def _on_send_type_change(self, idx):
        """切换发送方式"""
        is_api = idx == 1
        self._api_widget.setVisible(is_api)
        self._webhook_widget.setVisible(not is_api)
        self._at_widget.setVisible(is_api)
        self._refresh_api_combos()

    def _on_target_type_change(self, idx):
        """切换群聊/用户目标"""
        self._refresh_chat_combo()

    def _refresh_api_combos(self):
        """刷新机器人、群聊、用户下拉"""
        from config import load_settings
        s = load_settings()

        # 刷新机器人
        self.bot_combo.clear()
        bots = s.get("bot_accounts", [])
        for b in bots:
            label = b.get("name", "") or b.get("app_id", "")[:12]
            self.bot_combo.addItem(label, userData=b["id"])
        if not bots:
            self.bot_combo.addItem("（暂无机器人，请先配置）", userData="")

        # 刷新目标
        self._refresh_chat_combo()

        # 刷新 @ 用户
        self.at_user_combo.clear()
        self.at_user_combo.addItem("（不 @ 任何人）", userData="")
        users = s.get("users", [])
        for u in users:
            label = f"{u.get('name', '')} ({u.get('open_id', '')[:12]}...)"
            self.at_user_combo.addItem(label, userData=u["id"])
        # 也加入机器人作为 @ 选项
        for b in bots:
            if b.get("open_id"):
                label = f"🤖 {b.get('name', '')} ({b.get('open_id', '')[:12]}...)"
                self.at_user_combo.addItem(label, userData=b.get("open_id", ""))

    def _refresh_chat_combo(self):
        """刷新群聊/用户下拉"""
        from config import load_settings
        s = load_settings()
        self.chat_combo.clear()
        is_chat = self.target_type_combo.currentIndex() == 0
        if is_chat:
            chats = s.get("chats", [])
            for c in chats:
                label = c.get("name", "") or c.get("chat_id", "")[:16]
                self.chat_combo.addItem(label, userData=c["id"])
            if not chats:
                self.chat_combo.addItem("（暂无群聊，请先配置）", userData="")
        else:
            users = s.get("users", [])
            for u in users:
                label = f"{u.get('name', '')} ({u.get('open_id', '')[:12]}...)"
                self.chat_combo.addItem(label, userData=u["id"])
            if not users:
                self.chat_combo.addItem("（暂无用户，请先配置）", userData="")

    def _load_task(self, task: dict):
        self.name_edit.setText(task.get("name", ""))
        is_interval = task.get("schedule_type", "interval") == "interval"
        self.schedule_combo.setCurrentIndex(0 if is_interval else 1)
        if is_interval:
            val = task.get("interval_seconds", 86400)
            if val % 3600 == 0 and val >= 3600:
                self.interval_spin.setValue(val // 3600)
                self.interval_unit.setCurrentIndex(2)
            elif val % 60 == 0:
                self.interval_spin.setValue(val // 60)
                self.interval_unit.setCurrentIndex(1)
            else:
                self.interval_spin.setValue(val)
                self.interval_unit.setCurrentIndex(0)
        else:
            self.cron_edit.setText(task.get("cron_expr", "0 9 * * *"))

        # 发送方式
        send_type = task.get("send_type", "webhook")
        self.send_type_combo.setCurrentIndex(1 if send_type == "api" else 0)
        self._on_send_type_change(self.send_type_combo.currentIndex())

        # 加载 API 配置
        self._refresh_api_combos()
        bot_id = task.get("bot_id", "")
        chat_ref = task.get("chat_id", "")
        chat_type = task.get("chat_type", "chat")
        at_user_ids = task.get("at_user_ids", [])

        # 选中机器人
        for i in range(self.bot_combo.count()):
            if self.bot_combo.itemData(i) == bot_id:
                self.bot_combo.setCurrentIndex(i); break
        # 选中目标类型
        self.target_type_combo.setCurrentIndex(0 if chat_type == "chat" else 1)
        self._refresh_chat_combo()
        for i in range(self.chat_combo.count()):
            if self.chat_combo.itemData(i) == chat_ref:
                self.chat_combo.setCurrentIndex(i); break
        # 选中 @ 用户（按 open_id 匹配）
        if at_user_ids and at_user_ids[0]:
            target_open_id = at_user_ids[0]
            for i in range(self.at_user_combo.count()):
                data = self.at_user_combo.itemData(i)
                if data == target_open_id:  # 直接匹配 open_id
                    self.at_user_combo.setCurrentIndex(i); break
                # 尝试按用户配置中的 open_id 匹配
                if not data.startswith("ou_"):
                    s = load_settings()
                    users = s.get("users", [])
                    user = next((u for u in users if u["id"] == data), None)
                    if user and user.get("open_id") == target_open_id:
                        self.at_user_combo.setCurrentIndex(i); break

        self.message_edit.setText(task.get("message", ""))
        self.at_edit.setText(", ".join(task.get("at_user_ids", [])))
        self.at_all_switch.setChecked(task.get("at_all", False))

    def _on_test_at(self):
        """测试 @ 人员是否有效"""
        from config import load_settings
        from feishu_bot import send_text, DEFAULT_WEBHOOK_URL, DEFAULT_SECRET

        at_text = self.at_edit.text().strip()
        at_ids = [x.strip() for x in at_text.split(",") if x.strip()]

        if not at_ids:
            InfoBar.warning("提示", "请先输入要 @ 的人员 ID", parent=self)
            return

        settings = load_settings()
        webhook = settings.get("feishu_webhook", "") or DEFAULT_WEBHOOK_URL
        secret = settings.get("feishu_secret", "") or DEFAULT_SECRET
        msg = self.message_edit.toPlainText().strip() or "【HZX 定时任务】@测试消息"

        id_type = "open_id" if at_ids[0].startswith("ou_") else "user_id"
        InfoBar.info("测试中", f"正在用 {id_type} 发送测试消息...", parent=self)

        import threading
        def _do_test():
            ok, result = send_text(webhook, secret, msg, at_ids)
            from PyQt5.QtCore import QTimer
            if ok:
                QTimer.singleShot(0, lambda: InfoBar.success("发送成功", "请到飞书群查看 @ 效果", parent=self))
            else:
                QTimer.singleShot(0, lambda: InfoBar.error("发送失败", f"错误: {result}", parent=self))
        threading.Thread(target=_do_test, daemon=True).start()

    def get_task_data(self) -> dict:
        """获取对话框中的任务数据"""
        is_interval = self.schedule_combo.currentIndex() == 0
        if is_interval:
            multipliers = [1, 60, 3600]
            interval_seconds = self.interval_spin.value() * multipliers[self.interval_unit.currentIndex()]
        else:
            interval_seconds = 86400

        is_api = self.send_type_combo.currentIndex() == 1

        data = {
            "name": self.name_edit.text().strip() or "未命名任务",
            "schedule_type": "interval" if is_interval else "cron",
            "interval_seconds": interval_seconds,
            "cron_expr": self.cron_edit.text().strip() if not is_interval else "0 9 * * *",
            "message": self.message_edit.toPlainText().strip() or "定时任务提醒",
            "send_type": "api" if is_api else "webhook",
        }

        if is_api:
            data["bot_id"] = self.bot_combo.currentData() or ""
            data["chat_id"] = self.chat_combo.currentData() or ""
            data["chat_type"] = "chat" if self.target_type_combo.currentIndex() == 0 else "user"

            # 解析 @ 用户的 open_id（从配置 ID 转为真实 open_id）
            at_id = self.at_user_combo.currentData() or ""
            if at_id:
                # 检查是否已经是 open_id（以 ou_ 开头）
                if at_id.startswith("ou_"):
                    data["at_user_ids"] = [at_id]
                else:
                    # 是用户配置 ID，查找真实 open_id
                    s = load_settings()
                    users = s.get("users", [])
                    user = next((u for u in users if u["id"] == at_id), None)
                    data["at_user_ids"] = [user.get("open_id", "")] if user else []
            else:
                data["at_user_ids"] = []
            data["webhook_url"] = ""
            data["secret"] = ""
            data["at_all"] = False
        else:
            at_text = self.at_edit.text().strip()
            data["at_user_ids"] = [x.strip() for x in at_text.split(",") if x.strip()]
            data["at_all"] = self.at_all_switch.isChecked()
            data["bot_id"] = ""
            data["chat_id"] = ""
            data["chat_type"] = "chat"

        return data


# ===== 任务管理页面 =====
class TaskManagerPage(ScrollArea):
    def __init__(self, parent):
        super().__init__()
        self.main = parent
        self.setObjectName("taskManagerPage")
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        widget = QWidget()
        widget.setStyleSheet("background:transparent;")
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(32, 24, 32, 24)

        # 标题区域
        header = QHBoxLayout()
        header.addWidget(TitleLabel("定时任务管理"))
        header.addStretch()

        # 配置飞书凭证按钮
        self.config_btn = PushButton(FIC.SETTING, "飞书配置")
        self.config_btn.clicked.connect(self._on_config)
        header.addWidget(self.config_btn)

        # 新建任务按钮
        self.add_btn = PrimaryPushButton(FIC.ADD, "新建任务")
        self.add_btn.clicked.connect(self._on_add_task)
        header.addWidget(self.add_btn)

        layout.addLayout(header)
        layout.addWidget(CaptionLabel("创建和管理定时任务，到达时间自动发送飞书消息"))
        layout.addSpacing(4)

        # 任务卡片容器
        self._task_container = QVBoxLayout()
        self._task_container.setSpacing(8)
        layout.addLayout(self._task_container)

        layout.addStretch()
        self.setWidget(widget)
        self.setWidgetResizable(True)

    def _refresh_list(self):
        """刷新任务列表（卡片式布局）"""
        tasks = load_tasks()

        # 清空容器
        while self._task_container.count():
            item = self._task_container.takeAt(0)
            if item is None:
                continue
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        if not tasks:
            label = BodyLabel("暂无任务，点击上方「新建任务」开始")
            label.setStyleSheet("color:#888;padding:16px 0;")
            self._task_container.addWidget(label)
            return

        for task in tasks:
            task_id = task["id"]
            stats = task.get("stats", {})

            card = SimpleCardWidget()
            card.setBorderRadius(10)

            # 主行：名称 + 调度 + 启用 + 操作
            row = QHBoxLayout()
            row.setContentsMargins(20, 12, 20, 12)

            # ===== 左侧：任务名称 + 调度信息 =====
            info_col = QVBoxLayout()
            info_col.setSpacing(2)
            name_label = StrongBodyLabel(task.get("name", "未命名"))
            info_col.addWidget(name_label)

            # 调度方式 + 周期
            if task.get("schedule_type") == "interval":
                secs = task.get("interval_seconds", 86400)
                if secs >= 3600 and secs % 3600 == 0:
                    period = f"每 {secs//3600} 小时"
                elif secs >= 60:
                    period = f"每 {secs//60} 分钟"
                else:
                    period = f"每 {secs} 秒"
                schedule_text = f"⏱ 间隔: {period}"
            else:
                schedule_text = f"⏱ Cron: {task.get('cron_expr', '0 9 * * *')}"
            sched_label = CaptionLabel(schedule_text)
            info_col.addWidget(sched_label)

            # 消息预览
            msg = task.get("message", "")
            if msg:
                msg_label = CaptionLabel(f"💬 {msg[:40]}{'...' if len(msg) > 40 else ''}")
                msg_label.setStyleSheet("color:#888;")
                info_col.addWidget(msg_label)

            row.addLayout(info_col, 1)

            # ===== 中间：最近执行 + 状态 =====
            status_col = QVBoxLayout()
            status_col.setSpacing(2)
            last_run = stats.get("last_run_time", "")
            last_status = stats.get("last_status", "")
            if last_run:
                status_text = f"最近: {last_run}"
                status_icon = "✅" if last_status == "success" else "❌"
                last_label = BodyLabel(f"{status_icon} {status_text}")
            else:
                last_label = BodyLabel("⏹ 未执行")
                last_label.setStyleSheet("color:#888;")
            status_col.addWidget(last_label)

            # 统计
            s_total = stats.get("total_runs", 0)
            s_success = stats.get("success_count", 0)
            s_fail = stats.get("fail_count", 0)
            stats_text = f"总 {s_total} | ✅ {s_success} | ❌ {s_fail}"
            if stats.get("last_duration"):
                stats_text += f" | ⏱ {stats['last_duration']:.1f}s"
            stat_label = CaptionLabel(stats_text)
            stat_label.setStyleSheet("color:#888;")
            status_col.addWidget(stat_label)

            row.addLayout(status_col)

            # ===== 右侧：启用开关 + 操作按钮 =====
            actions = QHBoxLayout()
            actions.setSpacing(4)

            # 启用开关
            sw = SwitchButton()
            sw.setChecked(task.get("enabled", True))
            sw.checkedChanged.connect(lambda checked, tid=task_id: self._on_toggle_task(tid, checked))
            actions.addWidget(sw)

            # 立即执行
            run_btn = TransparentToolButton(FIC.PLAY)
            run_btn.setToolTip("立即执行")
            run_btn.clicked.connect(lambda checked, tid=task_id: self._on_run_now(tid))
            actions.addWidget(run_btn)

            # ⭐ 添加到首页
            settings_data = load_settings()
            is_pinned = task_id in settings_data.get("pinned_tasks", [])
            pin_btn = PushButton("⭐" if is_pinned else "☆")
            pin_btn.setFixedWidth(36)
            pin_btn.setToolTip("从首页移除" if is_pinned else "添加到首页监控")
            if is_pinned:
                pin_btn.setStyleSheet("color:#FFB300;font-size:18px;")
            else:
                pin_btn.setStyleSheet("color:#888;font-size:18px;")
            pin_btn.clicked.connect(lambda checked, tid=task_id: self._on_toggle_pin(tid))
            actions.addWidget(pin_btn)

            # 编辑
            edit_btn = TransparentToolButton(FIC.EDIT)
            edit_btn.setToolTip("编辑")
            edit_btn.clicked.connect(lambda checked, tid=task_id: self._on_edit_task(tid))
            actions.addWidget(edit_btn)

            # 删除
            del_btn = TransparentToolButton(FIC.DELETE)
            del_btn.setToolTip("删除")
            del_btn.clicked.connect(lambda checked, tid=task_id: self._on_delete_task(tid))
            actions.addWidget(del_btn)

            row.addLayout(actions)
            card.setLayout(row)
            self._task_container.addWidget(card)

    def _on_add_task(self):
        """新建任务"""
        dialog = TaskEditDialog(self, task=None)
        if dialog.exec():
            data = dialog.get_task_data()
            task = default_task(data["name"])
            task.update(data)
            tasks = load_tasks()
            tasks.append(task)
            save_tasks(tasks)
            self.main.log_page.add_log(f"✅ 新建定时任务: {task['name']}")
            self._refresh_list()
            InfoBar.success("成功", f"任务「{task['name']}」已创建", parent=self)

    def _on_edit_task(self, task_id: str):
        """编辑任务"""
        tasks = load_tasks()
        task = find_task(tasks, task_id)
        if not task:
            return
        dialog = TaskEditDialog(self, task=task)
        if dialog.exec():
            data = dialog.get_task_data()
            task.update(data)
            save_tasks(tasks)
            self.main.log_page.add_log(f"✅ 更新定时任务: {task['name']}")
            self._refresh_list()
            InfoBar.success("成功", f"任务「{task['name']}」已更新", parent=self)

    def _on_delete_task(self, task_id: str):
        """删除任务"""
        from PyQt5.QtWidgets import QMessageBox
        tasks = load_tasks()
        task = find_task(tasks, task_id)
        if not task:
            return
        reply = QMessageBox.question(
            self.main, "确认删除", f"确定要删除任务「{task['name']}」吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        tasks = [t for t in tasks if t["id"] != task_id]
        save_tasks(tasks)
        self.main.log_page.add_log(f"🗑️ 删除定时任务: {task['name']}")
        self._refresh_list()
        InfoBar.success("已删除", f"任务「{task['name']}」已删除", parent=self)

    def _on_toggle_task(self, task_id: str, enabled: bool):
        """启用/禁用任务"""
        tasks = load_tasks()
        task = find_task(tasks, task_id)
        if not task:
            return
        task["enabled"] = enabled
        save_tasks(tasks)
        status = "已启用" if enabled else "已禁用"
        self.main.log_page.add_log(f"🔄 任务「{task['name']}」{status}")
        InfoBar.info("提示", f"任务「{task['name']}」{status}", parent=self)

    def _on_run_now(self, task_id: str):
        """立即执行任务"""
        from task_engine import TaskScheduler
        ok, msg = TaskScheduler.run_now(task_id)
        if ok:
            InfoBar.success("已触发", "任务已提交执行", parent=self)
        else:
            InfoBar.error("失败", msg, parent=self)

    def _on_toggle_pin(self, task_id: str):
        """切换任务在首页的置顶状态"""
        settings = load_settings()
        pinned = settings.get("pinned_tasks", [])
        if task_id in pinned:
            pinned.remove(task_id)
            InfoBar.info("已移除", "任务已从首页移除", parent=self)
        else:
            pinned.append(task_id)
            InfoBar.success("已添加", "任务已添加到首页监控", parent=self)
        settings["pinned_tasks"] = pinned
        save_settings(settings)
        self._refresh_list()

    def _on_config(self):
        """配置飞书凭证"""
        from config import load_settings, save_settings
        settings = load_settings()

        dialog = TaskConfigDialog(self, settings)
        if dialog.exec():
            data = dialog.get_config_data()
            settings["feishu_webhook"] = data["webhook"]
            settings["feishu_secret"] = data["secret"]
            save_settings(settings)

            # 更新调度器凭证
            from task_engine import TaskScheduler
            TaskScheduler().set_credentials(data["webhook"], data["secret"])

            self.main.log_page.add_log("✅ 飞书配置已更新")
            InfoBar.success("成功", "飞书配置已保存", parent=self)


# ===== 飞书配置对话框 =====
class TaskConfigDialog(MessageBoxBase):
    def __init__(self, parent=None, settings: dict = None):
        super().__init__(parent)
        self.titleLabel = SubtitleLabel("飞书机器人配置")
        self._setup_ui(settings or {})
        self.widget.setMinimumWidth(480)

    def _setup_ui(self, settings):
        self.viewLayout.addWidget(self.titleLabel)

        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)

        layout.addWidget(BodyLabel("Webhook 地址"))
        self.webhook_edit = LineEdit()
        self.webhook_edit.setText(
            settings.get("feishu_webhook",
                         "https://open.feishu.cn/open-apis/bot/v2/hook/a33e0c5b-93b5-48f8-9846-32287b65e9f4")
        )
        layout.addWidget(self.webhook_edit)

        layout.addWidget(BodyLabel("签名校验 Secret"))
        self.secret_edit = LineEdit()
        self.secret_edit.setText(
            settings.get("feishu_secret", "FGum57mBkK3ZMKxUxiTRuc")
        )
        layout.addWidget(self.secret_edit)

        layout.addStretch()
        self.viewLayout.addWidget(widget)

    def get_config_data(self) -> dict:
        return {
            "webhook": self.webhook_edit.text().strip(),
            "secret": self.secret_edit.text().strip(),
        }
