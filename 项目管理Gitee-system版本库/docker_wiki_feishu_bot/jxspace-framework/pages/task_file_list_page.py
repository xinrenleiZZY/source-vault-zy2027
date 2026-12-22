"""
JXSpace 定时任务文件列表页面（分页面4）
- 展示每个定时任务的日志文件（卡片式布局，参考文件列表设计）
- 可刷新、打开目录、查看文件详情
"""
import os
import sys
from datetime import datetime

from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    InfoBar,
    MessageBoxBase,
    PrimaryPushButton,
    PushButton,
    ScrollArea,
    SimpleCardWidget,
    StrongBodyLabel,
    SubtitleLabel,
    TextEdit,
    TitleLabel,
)
from qfluentwidgets import FluentIcon as FIC

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from task_engine import TASK_LOG_DIR, get_task_log_content, load_tasks


# ===== 日志查看对话框 =====
class TaskLogViewDialog(MessageBoxBase):
    def __init__(self, parent=None, task_name="", task_id="", file_path=""):
        super().__init__(parent)
        self.titleLabel = SubtitleLabel(f"日志 - {task_name}")
        self._setup_ui(task_id, file_path)
        self.widget.setMinimumWidth(620)
        self.widget.setMinimumHeight(420)

    def _setup_ui(self, task_id, file_path):
        self.viewLayout.addWidget(self.titleLabel)
        info = BodyLabel(f"文件路径: {file_path}")
        info.setStyleSheet("color:#888;")
        self.viewLayout.addWidget(info)

        log_content = get_task_log_content(task_id) if task_id else ""
        if not log_content and os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    log_content = f.read()
            except:
                log_content = "读取日志失败"

        self.log_edit = TextEdit()
        self.log_edit.setPlainText(log_content or "暂无日志内容")
        self.log_edit.setReadOnly(True)
        self.log_edit.setMaximumHeight(320)
        self.viewLayout.addWidget(self.log_edit)

        btn_layout = QHBoxLayout()
        refresh_btn = PushButton(FIC.UPDATE, "刷新")
        refresh_btn.clicked.connect(lambda: self._refresh(task_id, file_path))
        btn_layout.addStretch()
        btn_layout.addWidget(refresh_btn)
        self.viewLayout.addLayout(btn_layout)

    def _refresh(self, task_id, file_path):
        content = get_task_log_content(task_id) if task_id else ""
        if not content and os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except:
                content = "读取日志失败"
        self.log_edit.setPlainText(content or "暂无日志内容")


# ===== 文件列表页面（卡片式布局 =====
class TaskFileListPage(ScrollArea):
    def __init__(self, parent):
        super().__init__()
        self.main = parent
        self.setObjectName("taskFileListPage")
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        widget = QWidget()
        widget.setStyleSheet("background:transparent;")
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(32, 24, 32, 24)

        layout.addWidget(TitleLabel("任务文件列表"))
        layout.addWidget(CaptionLabel("查看每个定时任务生成的日志文件"))
        layout.addSpacing(4)

        # 卡片1：任务日志文件列表
        self._files_card = SimpleCardWidget()
        self._files_card.setBorderRadius(12)
        self._files_layout = QVBoxLayout(self._files_card)
        self._files_layout.setContentsMargins(24, 16, 24, 16)
        self._files_layout.addWidget(StrongBodyLabel("任务日志文件"))
        self._files_label = BodyLabel("暂无日志文件")
        self._files_label.setStyleSheet("color:#888;")
        self._files_layout.addWidget(self._files_label)
        layout.addWidget(self._files_card)

        # 按钮行
        btn_row = QHBoxLayout()
        self._btn_refresh = PushButton(FIC.UPDATE, "刷新列表")
        self._btn_refresh.clicked.connect(self._refresh_list)
        btn_row.addWidget(self._btn_refresh)
        self._btn_open = PrimaryPushButton(FIC.FOLDER, "📂 打开日志目录")
        self._btn_open.clicked.connect(self._open_log_dir)
        btn_row.addWidget(self._btn_open)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        layout.addStretch()
        self.setWidget(widget)
        self.setWidgetResizable(True)

    def _refresh_list(self):
        """刷新文件列表（卡片式）"""
        tasks = load_tasks()
        task_name_map = {t["id"]: t.get("name", "未命名") for t in tasks}

        log_dir = TASK_LOG_DIR
        log_files = []
        if os.path.exists(log_dir):
            for fname in sorted(os.listdir(log_dir), key=lambda x: os.path.getmtime(os.path.join(log_dir, x)), reverse=True):
                fpath = os.path.join(log_dir, fname)
                if os.path.isfile(fpath) and fname.endswith(".log"):
                    task_id = fname[:-4]
                    task_name = task_name_map.get(task_id, f"未知任务({task_id[:8]}...)")
                    try:
                        size = os.path.getsize(fpath)
                        mtime = os.path.getmtime(fpath)
                        mtime_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
                    except:
                        size = 0; mtime_str = "-"

                    if size >= 1024*1024:
                        size_str = f"{size/1024/1024:.1f} MB"
                    elif size >= 1024:
                        size_str = f"{size/1024:.1f} KB"
                    else:
                        size_str = f"{size} B"
                    log_files.append((task_name, task_id, fname, size_str, mtime_str, fpath))

        # 清空卡片内容（保留标题）
        while self._files_layout.count() > 1:
            item = self._files_layout.takeAt(1)
            if item is None:
                continue
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        if not log_files:
            new_label = BodyLabel("暂无日志文件")
            new_label.setStyleSheet("color:#888;")
            self._files_layout.addWidget(new_label)
            return

        for task_name, task_id, fname, size_str, mtime_str, fpath in log_files:
            row_widget = QWidget()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 6, 0, 6)

            # 文件信息
            info_text = f"📄 {fname}  ({size_str})  {mtime_str}"
            info_label = BodyLabel(info_text)
            info_label.setStyleSheet("color:#333;")
            row_layout.addWidget(info_label, 1)

            # 任务名称
            name_label = BodyLabel(f"[{task_name}]")
            name_label.setStyleSheet("color:#666;")
            row_layout.addWidget(name_label)

            # 查看按钮
            view_btn = PushButton(FIC.DOCUMENT, "查看")
            view_btn.clicked.connect(
                lambda checked, tn=task_name, tid=task_id, fp=fpath: self._view_log(tn, tid, fp)
            )
            row_layout.addWidget(view_btn)

            self._files_layout.addWidget(row_widget)

    def _view_log(self, task_name, task_id, file_path):
        dialog = TaskLogViewDialog(self, task_name, task_id, file_path)
        dialog.exec()

    def _open_log_dir(self):
        if os.path.exists(TASK_LOG_DIR):
            QDesktopServices.openUrl(QUrl.fromLocalFile(TASK_LOG_DIR))
            InfoBar.success("已打开", f"目录: {TASK_LOG_DIR}", parent=self)
        else:
            InfoBar.warning("提示", "日志目录不存在", parent=self)
