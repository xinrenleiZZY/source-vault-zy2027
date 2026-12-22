"""日志工具测试：文件落盘 + 控制台 Tee"""

import os
import logging
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from utils import log_util


class TestLogUtil(unittest.TestCase):
    def test_setup_logger_has_file_handler(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = os.path.join(tmp, "run.log")
            logger = log_util.setup_logger("test_log_util", log_file=log_file)
            logger.info("hello log")
            for h in logger.handlers:
                if isinstance(h, logging.FileHandler):
                    h.flush()
                    h.close()  # Windows 下需先释放文件句柄才能读取
            with open(log_file, encoding="utf-8") as f:
                content = f.read()
            self.assertIn("hello log", content)

    def test_tee_writes_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = os.path.join(tmp, "tee.log")
            tee = log_util._Tee(sys.stdout, log_file)
            tee.write("hello tee\n")
            with open(log_file, encoding="utf-8") as f:
                self.assertIn("hello tee", f.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
