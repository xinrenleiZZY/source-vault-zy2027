# -*- coding: utf-8 -*-
"""采集端界面：tkinter，无第三方依赖。"""
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import config, hardware, profile_store, serial_number, uploader

TITLE = "主机信息采集 v1.0"


class CollectorApp:
    def __init__(self, root):
        self.root = root
        self.profile = profile_store.load()
        self.msgs = queue.Queue()
        self.busy = False
        root.title(TITLE)
        root.geometry("560x460")
        root.resizable(False, False)
        self._build_ui()
        self._refresh_info()
        for line in config.diagnostics():        # 启动就把共享配置打出来，出问题截图即可定位
            self._append(line)
        root.after(200, self._poll)
        if profile_store.is_first_time(self.profile):
            self.root.after(300, self.on_edit_profile)
        self.root.after(300, self._bg_flush)

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        pad = {"padx": 10, "pady": 4}
        info = ttk.LabelFrame(self.root, text="本人信息")
        info.pack(fill="x", **pad)
        self.lbl_name = ttk.Label(info, text="", width=26)
        self.lbl_dept = ttk.Label(info, text="", width=26)
        self.lbl_post = ttk.Label(info, text="", width=26)
        self.lbl_name.grid(row=0, column=0, sticky="w", padx=6, pady=2)
        self.lbl_dept.grid(row=1, column=0, sticky="w", padx=6, pady=2)
        self.lbl_post.grid(row=2, column=0, sticky="w", padx=6, pady=2)
        self.lbl_last = ttk.Label(info, text="", foreground="#555")
        self.lbl_last.grid(row=3, column=0, columnspan=2, sticky="w", padx=6, pady=2)

        btns = ttk.Frame(self.root)
        btns.pack(fill="x", **pad)
        self.btn_collect = ttk.Button(btns, text="采集并上传", command=self.on_collect)
        self.btn_update = ttk.Button(btns, text="一键更新", command=self.on_quick_update)
        self.btn_edit = ttk.Button(btns, text="修改资料", command=self.on_edit_profile)
        self.btn_last = ttk.Button(btns, text="查看上次数据", command=self.on_show_last)
        self.btn_collect.grid(row=0, column=0, padx=4, pady=2, sticky="ew")
        self.btn_update.grid(row=0, column=1, padx=4, pady=2, sticky="ew")
        self.btn_edit.grid(row=0, column=2, padx=4, pady=2, sticky="ew")
        self.btn_last.grid(row=0, column=3, padx=4, pady=2, sticky="ew")
        for c in range(4):
            btns.columnconfigure(c, weight=1)

        self.pb = ttk.Progressbar(self.root, mode="indeterminate")
        self.pb.pack(fill="x", padx=12, pady=(2, 6))

        box = ttk.LabelFrame(self.root, text="运行日志")
        box.pack(fill="both", expand=True, **pad)
        self.txt = tk.Text(box, height=12, wrap="word", state="disabled")
        self.txt.pack(fill="both", expand=True, padx=6, pady=6)

        self.status = ttk.Label(self.root, text="就绪", relief="sunken", anchor="w")
        self.status.pack(fill="x", side="bottom")

    def _refresh_info(self):
        p = self.profile
        self.lbl_name.config(text="姓名：%s" % (p.get("姓名") or "（未填写）"))
        self.lbl_dept.config(text="部门：%s" % (p.get("部门") or "（未填写）"))
        self.lbl_post.config(text="职务：%s" % (p.get("职务") or "（未填写）"))
        last = p.get("上次采集时间") or "无"
        up = p.get("最后上传时间") or "无"
        self.lbl_last.config(text="上次采集：%s    最后上传：%s" % (last, up))

    def _append(self, text):
        self.txt.config(state="normal")
        self.txt.insert("end", time.strftime("%H:%M:%S  ") + text + "\n")
        self.txt.see("end")
        self.txt.config(state="disabled")

    def _set_status(self, text):
        self.status.config(text=text)

    def _busy(self, on):
        self.busy = on
        state = "disabled" if on else "normal"
        for b in (self.btn_collect, self.btn_update, self.btn_edit):
            b.config(state=state)
        self.pb.start(12) if on else self.pb.stop()

    # ---------------------------------------------------------------- 动作
    def _require_profile(self):
        if profile_store.is_first_time(self.profile):
            messagebox.showwarning(TITLE, "请先填写姓名和部门。")
            self.on_edit_profile()
            return False
        return True

    def on_collect(self):
        if self.busy or not self._require_profile():
            return
        self._busy(True)
        self._append("开始采集，AIDA64 读取硬件信息约需 30 秒，请稍候…")
        self._set_status("采集中…")
        threading.Thread(target=self._worker_collect, daemon=True).start()

    def on_quick_update(self):
        if self.busy or not self._require_profile():
            return
        rec = self.profile.get("上次记录") or {}
        if not rec:
            messagebox.showinfo(TITLE, "还没有采集过，请先点【采集并上传】。")
            return
        if not messagebox.askyesno(TITLE, "本月人员/设备没有变化，直接用上次采集的数据回传？\n"
                                           "（设备有变动请改用【采集并上传】）"):
            return
        self._busy(True)
        self._append("一键更新：回传上次采集数据…")
        rec2 = dict(rec)
        rec2["采集时间"] = time.strftime("%Y-%m-%d %H:%M:%S")
        threading.Thread(target=self._worker_upload, args=(rec2,), daemon=True).start()

    def on_show_last(self):
        rec = self.profile.get("上次记录") or {}
        if not rec:
            messagebox.showinfo(TITLE, "还没有采集记录。")
            return
        keys = ("采集时间", "处理器", "主板", "内存", "核显", "独显", "显示器",
                "磁盘1", "磁盘2", "磁盘3", "操作系统", "数据状态", "异常说明")
        body = "\n".join("%s：%s" % (k, rec.get(k, "")) for k in keys if rec.get(k))
        messagebox.showinfo("上次采集数据", body)

    # ---------------------------------------------------------------- 线程
    def _worker_collect(self):
        try:
            rec, meta = hardware.collect()
            self.msgs.put(("log", "采集引擎：%s" % (meta.get("引擎") or "未知")))
            self.msgs.put(("log", "采集完成（%.1fs）：%s / %s" % (
                meta.get("seconds", 0), rec.get("处理器", ""), rec.get("内存", ""))))
            self._worker_upload(rec)
        except Exception as e:                     # noqa: BLE001 - 采集端必须不崩
            config.log("采集失败：%r（引擎=%s）" % (e, hardware.engine_source()))
            self.msgs.put(("log", "采集失败：%s" % e))
            self.msgs.put(("done", "采集失败，请重试或联系 IT"))

    def _worker_upload(self, rec):
        try:
            ok_now, why = config.may_upload(self.profile)
            if not ok_now:
                path = uploader.queue(uploader.build_payload(rec, self.profile),
                                      config.record_filename(rec, self.profile))
                profile_store.touch_after_collect(self.profile, rec, uploaded=False)
                self.msgs.put(("log", "%s，已存本地：%s" % (why, path)))
                self.msgs.put(("done", "已保存到本地，进入采集期后自动上传"))
                return
            ok, info = uploader.upload(rec, self.profile)
            profile_store.touch_after_collect(self.profile, rec, uploaded=ok)
            self.msgs.put(("log", ("上传成功：" if ok else "上传失败：") + info))
            if rec.get("数据状态") == "异常":
                self.msgs.put(("log", "采集有异常：%s" % rec.get("异常说明", "")))
                self.msgs.put(("done", "已上传，但硬件信息不完整，请把日志截图给 IT"))
                return
            self.msgs.put(("done", "上传成功" if ok else "已存本地待传，下次打开自动补传"))
        except Exception as e:                     # noqa: BLE001
            config.log("上传异常：%r" % e)
            self.msgs.put(("done", "上传异常：%s" % e))
        finally:
            self.msgs.put(("refresh", None))

    def _bg_flush(self):
        if uploader.pending_count():
            threading.Thread(target=self._do_flush, daemon=True).start()

    def _do_flush(self):
        ok, fail = uploader.flush_pending(self.profile)
        if ok or fail:
            self.msgs.put(("log", "待传队列补传：成功 %d，失败 %d" % (ok, fail)))

    # ---------------------------------------------------------------- 资料
    def on_edit_profile(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("填写/修改本人资料")
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.resizable(False, False)
        # 3.1：新增必填「入职时间」与只读「设备序列号」（旧版界面仅做字段兼容）
        # 3.5：部门改为只读下拉（缓存部门列表或内置默认，不允许自由输入）
        dept_options = profile_store.department_options(self.profile)
        current_dept = str(self.profile.get("部门") or "").strip()
        if current_dept and current_dept not in dept_options:
            dept_options.insert(0, current_dept)
        fields = [("姓名", "姓名"), ("部门", "部门"), ("职务", "职务"),
                  ("入职时间", "入职时间"), ("共享路径", "共享路径")]
        entries = {}
        for i, (key, label) in enumerate(fields):
            ttk.Label(dlg, text=label).grid(row=i, column=0, sticky="e", padx=8, pady=6)
            if key == "部门":
                widget = ttk.Combobox(dlg, width=36, values=dept_options,
                                      state="readonly")
                if current_dept:
                    widget.set(current_dept)
                widget.grid(row=i, column=1, sticky="w", padx=8, pady=6)
            else:
                widget = ttk.Entry(dlg, width=38)
                widget.insert(0, self.profile.get(key, ""))
                widget.grid(row=i, column=1, sticky="w", padx=8, pady=6)
            entries[key] = widget

        serial_row = len(fields)
        serial_state = {"value": str(self.profile.get("设备序列号", "") or "")}
        serial_var = tk.StringVar(value=serial_state["value"] or "读取中…")
        ttk.Label(dlg, text="设备序列号").grid(row=serial_row, column=0,
                                              sticky="e", padx=8, pady=6)
        ttk.Entry(dlg, width=38, textvariable=serial_var,
                  state="readonly").grid(row=serial_row, column=1,
                                         sticky="w", padx=8, pady=6)

        def _read_serial():
            try:
                value = serial_number.read_serial()
            except Exception:                       # noqa: BLE001
                value = ""
            if value:
                serial_state["value"] = value
            try:
                dlg.after(0, lambda: serial_var.set(
                    serial_state["value"] or "未读取到"))
            except tk.TclError:
                pass

        threading.Thread(target=_read_serial, daemon=True).start()
        ttk.Label(dlg, text="入职时间格式 YYYY-MM-DD；首次填写后会自动记住。",
                  foreground="#666").grid(row=serial_row + 1, column=0,
                                          columnspan=2, pady=(2, 4))

        def _ok():
            name = entries["姓名"].get().strip()
            dept = entries["部门"].get().strip()
            if not name or not dept:
                messagebox.showwarning(TITLE, "姓名和部门必填。", parent=dlg)
                return
            onboard = profile_store.normalize_date(entries["入职时间"].get())
            if entries["入职时间"].get().strip() and not onboard:
                messagebox.showwarning(TITLE, "入职时间格式应为 YYYY-MM-DD，"
                                              "例如 2026-11-16。", parent=dlg)
                return
            for k in entries:
                self.profile[k] = entries[k].get().strip()
            self.profile["入职时间"] = onboard
            self.profile["设备序列号"] = serial_state["value"]
            profile_store.save(self.profile)
            self._refresh_info()
            self._append("资料已保存：%s / %s" % (dept, name))
            dlg.destroy()

        btns = ttk.Frame(dlg)
        btns.grid(row=serial_row + 2, column=0, columnspan=2, pady=8)
        ttk.Button(btns, text="保存", command=_ok).pack(side="left", padx=6)
        ttk.Button(btns, text="取消", command=dlg.destroy).pack(side="left", padx=6)
        dlg.wait_window()

    # ---------------------------------------------------------------- 轮询
    def _poll(self):
        try:
            while True:
                kind, payload = self.msgs.get_nowait()
                if kind == "log":
                    self._append(payload)
                elif kind == "done":
                    self._busy(False)
                    self._set_status(payload)
                    if payload.startswith("上传成功") or payload.startswith("已保存"):
                        messagebox.showinfo(TITLE, payload)
                elif kind == "refresh":
                    self._refresh_info()
        except queue.Empty:
            pass
        self.root.after(200, self._poll)
