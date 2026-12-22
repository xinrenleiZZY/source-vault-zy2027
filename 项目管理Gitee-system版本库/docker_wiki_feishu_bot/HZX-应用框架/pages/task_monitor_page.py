"""
HZX 定时任务监控页面（分页面3）- 卡片式布局
- 每个任务的状态（成功/失败/运行中）
- 运行时间、累计次数
- 查看每个任务的日志文件
- 全局概览统计
"""
import sys
import os

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QWidget,
)
from PyQt5.QtGui import QColor

from qfluentwidgets import (
    ScrollArea, TitleLabel, CaptionLabel, BodyLabel,
    StrongBodyLabel, SimpleCardWidget, PrimaryPushButton,
    PushButton, InfoBar, InfoBarPosition, FluentIcon as FIC,
    MessageBoxBase, SubtitleLabel, TransparentToolButton,
    ComboBox, LineEdit, TextEdit,
)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from task_engine import load_tasks, get_task_log_content


# ===== 日志查看对话框 =====
class TaskLogDialog(MessageBoxBase):
    def __init__(self, parent=None, task_name: str = "", task_id: str = ""):
        super().__init__(parent)
        self.titleLabel = SubtitleLabel(f"任务日志 - {task_name}")
        self._setup_ui(task_id)
        self.widget.setMinimumWidth(600)
        self.widget.setMinimumHeight(400)

    def _setup_ui(self, task_id):
        self.viewLayout.addWidget(self.titleLabel)
        log_content = get_task_log_content(task_id)
        self.log_edit = TextEdit()
        self.log_edit.setPlainText(log_content)
        self.log_edit.setReadOnly(True)
        self.log_edit.setMaximumHeight(300)
        self.viewLayout.addWidget(self.log_edit)
        btn_layout = QHBoxLayout()
        refresh_btn = PushButton(FIC.UPDATE, "刷新")
        refresh_btn.clicked.connect(lambda: self._refresh_log(task_id))
        btn_layout.addStretch()
        btn_layout.addWidget(refresh_btn)
        self.viewLayout.addLayout(btn_layout)

    def _refresh_log(self, task_id):
        self.log_edit.setPlainText(get_task_log_content(task_id))


# ===== 定时任务监控页面（卡片式） =====
class TaskMonitorPage(ScrollArea):
    def __init__(self, parent):
        super().__init__()
        self.main = parent
        self.setObjectName("taskMonitorPage")

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._refresh_data)
        self._refresh_timer.start(5000)

        self._setup_ui()
        self._refresh_data()

    def _setup_ui(self):
        widget = QWidget()
        widget.setStyleSheet("background:transparent;")
        self._layout = QVBoxLayout(widget)
        self._layout.setSpacing(12)
        self._layout.setContentsMargins(32, 24, 32, 24)

        self._layout.addWidget(TitleLabel("定时任务监控"))
        self._layout.addWidget(CaptionLabel("查看所有定时任务的运行状态和统计信息"))
        self._layout.addSpacing(4)

        # ===== 概览统计卡片 =====
        self._stats_card = SimpleCardWidget()
        self._stats_card.setBorderRadius(12)
        stats_layout = QHBoxLayout(self._stats_card)
        stats_layout.setContentsMargins(24, 16, 24, 16)
        self._total_label = StrongBodyLabel("总任务: 0")
        stats_layout.addWidget(self._total_label)
        stats_layout.addSpacing(24)
        self._enabled_label = BodyLabel("启用: 0")
        self._enabled_label.setStyleSheet("color:#4CAF50;")
        stats_layout.addWidget(self._enabled_label)
        stats_layout.addSpacing(24)
        self._success_label = BodyLabel("累计成功: 0")
        self._success_label.setStyleSheet("color:#2196F3;")
        stats_layout.addWidget(self._success_label)
        stats_layout.addSpacing(24)
        self._fail_label = BodyLabel("累计失败: 0")
        self._fail_label.setStyleSheet("color:#F44336;")
        stats_layout.addWidget(self._fail_label)
        stats_layout.addSpacing(24)
        self._rate_label = BodyLabel("成功率: -")
        stats_layout.addWidget(self._rate_label)
        stats_layout.addStretch()
        self._layout.addWidget(self._stats_card)

        # ===== 任务卡片容器 =====
        self._task_container = QVBoxLayout()
        self._task_container.setSpacing(8)
        self._layout.addLayout(self._task_container)

        self._layout.addStretch()
        self.setWidget(widget)
        self.setWidgetResizable(True)

    def _refresh_data(self):
        """刷新数据（卡片式）"""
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

        total_stats = {"total": 0, "enabled": 0, "success": 0, "fail": 0}

        for task in tasks:
            task_id = task["id"]
            stats = task.get("stats", {})
            s_total = stats.get("total_runs", 0)
            s_success = stats.get("success_count", 0)
            s_fail = stats.get("fail_count", 0)
            last_run = stats.get("last_run_time", "")
            last_duration = stats.get("last_duration", 0)
            last_status = stats.get("last_status", "")

            total_stats["total"] += 1
            if task.get("enabled", True):
                total_stats["enabled"] += 1
            total_stats["success"] += s_success
            total_stats["fail"] += s_fail

            # ===== 任务卡片 =====
            card = SimpleCardWidget()
            card.setBorderRadius(10)
            row = QHBoxLayout()
            row.setContentsMargins(20, 12, 20, 12)

            # 左侧：任务名称 + 状态
            info_col = QVBoxLayout()
            info_col.setSpacing(2)
            name_label = StrongBodyLabel(task.get("name", "未命名"))
            info_col.addWidget(name_label)

            # 状态文字
            if not task.get("enabled", True):
                status_text = "⏸ 已停用"
                status_color = "#9E9E9E"
            elif last_status == "success":
                status_text = "✅ 成功"
                status_color = "#4CAF50"
            elif last_status == "fail":
                status_text = "❌ 失败"
                status_color = "#F44336"
            elif last_run:
                status_text = "🔄 等待中"
                status_color = "#2196F3"
            else:
                status_text = "⏳ 未执行"
                status_color = "#9E9E9E"
            status_label = CaptionLabel(status_text)
            status_label.setStyleSheet(f"color:{status_color};font-weight:bold;")
            info_col.addWidget(status_label)
            row.addLayout(info_col, 1)

            # 中间：统计数字
            stats_col = QVBoxLayout()
            stats_col.setSpacing(2)
            stats_col.addWidget(BodyLabel(f"总 {s_total} 次"))
            stats_col.addWidget(CaptionLabel(f"✅ 成功: {s_success}"))
            stats_col.addWidget(CaptionLabel(f"❌ 失败: {s_fail}"))
            row.addLayout(stats_col)

            # 中右：时间
            time_col = QVBoxLayout()
            time_col.setSpacing(2)
            if last_run:
                time_col.addWidget(CaptionLabel(f"最近: {last_run}"))
            if last_duration:
                time_col.addWidget(CaptionLabel(f"耗时: {last_duration:.1f}s"))
            row.addLayout(time_col)

            # 右侧：操作按钮
            actions = QHBoxLayout()
            actions.setSpacing(4)
            log_btn = TransparentToolButton(FIC.DOCUMENT)
            log_btn.setToolTip("查看日志")
            task_name = task.get("name", "")
            log_btn.clicked.connect(
                lambda checked, tn=task_name, tid=task_id: self._show_log(tn, tid)
            )
            actions.addWidget(log_btn)
            row.addLayout(actions)

            card.setLayout(row)
            self._task_container.addWidget(card)

        # 无任务
        if not tasks:
            label = BodyLabel("暂无任务数据")
            label.setStyleSheet("color:#888;padding:16px;")
            self._task_container.addWidget(label)

        # 更新概览
        total = total_stats["total"]
        s_t = total_stats["success"]
        f_t = total_stats["fail"]
        rate = (s_t / (s_t + f_t) * 100) if (s_t + f_t) > 0 else None
        self._total_label.setText(f"总任务: {total}")
        self._enabled_label.setText(f"启用: {total_stats['enabled']}")
        self._success_label.setText(f"累计成功: {s_t}")
        self._fail_label.setText(f"累计失败: {f_t}")
        if rate is not None:
            c = "#4CAF50" if rate >= 80 else "#FF9800" if rate >= 50 else "#F44336"
            self._rate_label.setText(f"成功率: {rate:.1f}%")
            self._rate_label.setStyleSheet(f"color:{c};font-weight:bold;")
        else:
            self._rate_label.setText("成功率: -")

    def _show_log(self, task_name: str, task_id: str):
        dialog = TaskLogDialog(self, task_name, task_id)
        dialog.exec()

    def closeEvent(self, event):
        self._refresh_timer.stop()
        super().closeEvent(event)
