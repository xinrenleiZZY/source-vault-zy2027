# 测试调试工具

本目录包含用于测试和调试 NAS 连接、图片读取、命名分类、图片选取等功能的脚本。

## 脚本列表

| 脚本 | 功能 | 使用方式 |
|------|------|---------|
| `test_nas_access.py` | 测试 NAS 连接、列出根目录所有文件夹 | `python test_nas_access.py` |
| `test_search_asin.py` | 测试按 ASIN 搜索文件夹逻辑（含日志输出） | `python test_search_asin.py B0XXXXX` |
| `test_list_images.py` | 测试读取 ASIN 文件夹内所有图片 | `python test_list_images.py B0XXXXX` |
| `test_selector.py` | 用模拟数据测试图片选取规则 | `python test_selector.py` |
| `test_namer.py` | 测试图片命名分类器（输入文件名看分类结果） | `python test_namer.py` |
