# -*- coding: utf-8 -*-
"""
图片选取规则引擎
职责：按需求文档的规则，从文件夹图片列表中选取 7 张图片并分配到 7 个位置

核心规则：
  位置1：固定选含"主图"的命名图
  位置2：固定选数字命名图的第一张（1 或 1-）
  位置3~6：放中文命名图（不含主图），按优先级 + ABCD规则
  位置7：从数字命名图第2张开始补入

所有规则参数来自 config.py（KEYWORD_PRIORITY_MAP / IMAGE_RULES / MAIN_IMAGE_KEYWORD）
"""
from config import IMAGE_RULES, MAIN_IMAGE_KEYWORD, UNKNOWN_PRIORITY
from .namer import classify_image, sort_by_priority_and_tail


class ImageSelector:
    """
    图片选取规则引擎
    接收图片列表 -> 校验 -> 分类 -> 选取 -> 返回7个位置的结果
    """

    def __init__(self, images: list[dict]):
        self.raw_images = images
        self.target_positions = IMAGE_RULES["target_positions"]
        self.chinese_slots = IMAGE_RULES["chinese_slots"]
        self.digit_start_slot = IMAGE_RULES["digit_start_slot"]
        self.abcd_rule = IMAGE_RULES["abcd_rule"]
        self._classified = []
        self._chinese_images = []
        self._digit_images = []

    def _classify(self):
        """对所有图片进行分类"""
        self._classified = []
        self._chinese_images = []
        self._digit_images = []

        for img in self.raw_images:
            cls = classify_image(img["filename_stem"])
            entry = {**img, "classify": cls}
            self._classified.append(entry)

            if cls["is_chinese"]:
                self._chinese_images.append(entry)
            if cls["is_digit"]:
                self._digit_images.append(entry)

        # 数字命名图按 number 升序，has_dash 优先（True > False）
        self._digit_images.sort(key=lambda x: (
            x["classify"]["digit_number"],
            not x["classify"]["digit_has_dash"],
        ))

        # 中文命名图按优先级排序
        self._chinese_images.sort(key=lambda x: (
            x["classify"]["priority"],
            x["classify"]["tail_number"],
        ))

    def select(self) -> dict:
        """
        执行选取，返回 target_positions 个位置的结果

        返回:
            {
                "success": bool,
                "positions": {1: "path", 2: "path", ...},
                "position_files": {1: "filename", ...},
                "summary": str,
                "detail_log": list[str],
            }
        """
        self._classify()
        detail_log = []
        positions = {}
        position_files = {}
        target = self.target_positions

        # 检查是否有主图
        main_images = [x for x in self._chinese_images if x["classify"]["is_main"]]
        if not main_images:
            return self._make_fail_result(f"未找到含'{MAIN_IMAGE_KEYWORD}'的命名图", detail_log)

        # === 位置1：固定选主图 ===
        selected_main = main_images[0]
        positions[1] = selected_main["filepath"]
        position_files[1] = selected_main["filename"]
        detail_log.append(f"位置1 -> {selected_main['filename']}（{MAIN_IMAGE_KEYWORD}）")

        # === 位置2：固定选数字命名图第1张 ===
        if not self._digit_images:
            return self._make_fail_result("没有数字命名图用于位置2", detail_log)

        first_digit = self._digit_images[0]
        positions[self.digit_start_slot] = first_digit["filepath"]
        position_files[self.digit_start_slot] = first_digit["filename"]
        detail_log.append(f"位置{self.digit_start_slot} -> {first_digit['filename']}（数字命名第1张）")

        used_paths = {positions[1], positions[self.digit_start_slot]}

        # === 中文命名图（不含主图）放入配置的 slots ===
        chinese_no_main = [x for x in self._chinese_images
                           if not x["classify"]["is_main"]
                           and x["filepath"] not in used_paths]
        chinese_no_main = sort_by_priority_and_tail(chinese_no_main)
        detail_log.append(f"中文命名图（不含主图）共 {len(chinese_no_main)} 张，按优先级排序")

        slot_map = self._apply_abcd_rule(len(chinese_no_main))
        if slot_map:
            case_label = self._abcd_case_label(len(chinese_no_main))
            detail_log.append(f"ABCD规则 -> {case_label}：中文命名图放入位置 {slot_map}")

        for idx, slot in enumerate(slot_map):
            if idx >= len(chinese_no_main):
                break
            img = chinese_no_main[idx]
            positions[slot] = img["filepath"]
            position_files[slot] = img["filename"]
            used_paths.add(img["filepath"])
            detail_log.append(f"位置{slot} -> {img['filename']}（中文命名，优先级={img['classify']['priority']}）")

        # === 补满剩余位置：从数字命名图第2张开始 ===
        all_slots = list(range(1, target + 1))
        remaining_slots = [s for s in all_slots if s not in positions]
        digit_remaining = [x for x in self._digit_images if x["filepath"] not in used_paths]

        detail_log.append(f"剩余位置: {remaining_slots}，可用数字命名图: {len(digit_remaining)} 张")

        for slot in remaining_slots:
            if not digit_remaining:
                detail_log.append(f"位置{slot} -> 无可用图片补入！")
                continue
            img = digit_remaining.pop(0)
            positions[slot] = img["filepath"]
            position_files[slot] = img["filename"]
            used_paths.add(img["filepath"])
            detail_log.append(f"位置{slot} -> {img['filename']}（数字命名补入）")

        # === 检查是否全部填满 ===
        if len(positions) < target:
            return self._make_fail_result(
                f"图片不足{target}张（仅选取到{len(positions)}张）", detail_log
            )

        summary_lines = [f"  位置{s}：{position_files.get(s, '（空）')}" for s in all_slots]
        summary = f"选取完成（{target}张）：\n" + "\n".join(summary_lines)

        return {
            "success": True,
            "positions": positions,
            "position_files": position_files,
            "summary": summary,
            "detail_log": detail_log,
        }

    def _apply_abcd_rule(self, count: int) -> list[int]:
        """
        根据中文命名图数量，应用 ABCD 规则确定放入哪些位置

        参数:
            count: 中文命名图（不含主图）数量

        返回:
            list[int]: 要放入的位置列表
        """
        if count >= 4:
            return self.abcd_rule["4+"]
        return list(self.abcd_rule.get(count, []))

    @staticmethod
    def _abcd_case_label(count: int) -> str:
        """返回 ABCD 规则的文字标签"""
        mapping = {1: "情况A", 2: "情况B", 3: "情况C"}
        label = mapping.get(count, "情况D" if count >= 4 else "?")
        return f"{label}：{count}张中文图"

    def _make_fail_result(self, reason: str, detail_log: list[str]) -> dict:
        """构造失败结果"""
        detail_log.append(f"选取失败：{reason}")
        return {
            "success": False,
            "positions": {},
            "position_files": {},
            "summary": f"选取失败：{reason}",
            "detail_log": detail_log,
        }
