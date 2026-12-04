import logging
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from googlekeepflow.keep_http import USAGE_LOG_NAME, ApiUsage
from googlekeepflow.keep_logging import LOG_BACKUP_COUNT, LOG_MAX_BYTES, SafeRotatingFileHandler
from googlekeepflow.worker_common import (
    WORKER_LOG_BACKUP_COUNT,
    WORKER_LOG_MAX_BYTES,
    worker_log_handler,
)
import googlekeepflow.worker_setup_webview as worker_setup_webview


class WorkerLogRotationTests(unittest.TestCase):
    def test_all_log_limits_are_20kb(self):
        self.assertEqual(LOG_MAX_BYTES, 20 * 1024)
        self.assertEqual(WORKER_LOG_MAX_BYTES, 20 * 1024)
        self.assertEqual(LOG_BACKUP_COUNT, 1)
        self.assertEqual(WORKER_LOG_BACKUP_COUNT, 1)

        with tempfile.TemporaryDirectory() as tmp:
            handler = worker_log_handler(Path(tmp))
            self.assertIsInstance(handler, SafeRotatingFileHandler)
            self.assertEqual(handler.maxBytes, 20 * 1024)
            self.assertEqual(handler.backupCount, 1)
            self.assertIsNone(handler.stream)

        setup_handlers = [
            h for h in worker_setup_webview.logger.handlers
            if isinstance(h, SafeRotatingFileHandler)
        ]
        self.assertTrue(setup_handlers)
        self.assertEqual(setup_handlers[0].maxBytes, 20 * 1024)
        self.assertEqual(setup_handlers[0].backupCount, 1)

    def test_rotates_at_20kb_and_closes_stream_after_emit(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "log_worker.log"
            backup_file = Path(tmp) / "log_worker.log.1"
            handler = SafeRotatingFileHandler(str(log_file))
            handler.setFormatter(logging.Formatter("%(message)s"))

            logger = logging.getLogger(f"test_worker_log_rotate_{id(self)}")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            logger.addHandler(handler)
            try:
                for i in range(260):
                    logger.info("entry-%03d-%s", i, "x" * 100)
                    self.assertIsNone(handler.stream)
            finally:
                logger.removeHandler(handler)

            self.assertTrue(log_file.exists())
            self.assertTrue(backup_file.exists())
            self.assertLess(log_file.stat().st_size, LOG_MAX_BYTES)
            self.assertLess(backup_file.stat().st_size, LOG_MAX_BYTES)

    def test_two_independent_handlers_rotate_without_lock_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "log_worker.log"
            backup_file = Path(tmp) / "log_worker.log.1"
            h1 = SafeRotatingFileHandler(str(log_file))
            h2 = SafeRotatingFileHandler(str(log_file))
            for h in (h1, h2):
                h.setFormatter(logging.Formatter("%(message)s"))

            l1 = logging.getLogger(f"test_worker_multi_1_{id(self)}")
            l2 = logging.getLogger(f"test_worker_multi_2_{id(self)}")
            for lg, h in ((l1, h1), (l2, h2)):
                lg.setLevel(logging.INFO)
                lg.propagate = False
                lg.addHandler(h)

            try:
                for i in range(140):
                    l1.info("w1-%03d-%s", i, "a" * 100)
                    l2.info("w2-%03d-%s", i, "b" * 100)
            finally:
                l1.removeHandler(h1)
                l2.removeHandler(h2)

            self.assertTrue(log_file.exists())
            self.assertTrue(backup_file.exists())
            self.assertLess(log_file.stat().st_size, LOG_MAX_BYTES)
            self.assertLess(backup_file.stat().st_size, LOG_MAX_BYTES)

    def test_rollover_permission_error_preserves_existing_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "log_worker.log"
            backup_file = Path(tmp) / "log_worker.log.1"
            log_file.write_text("x" * LOG_MAX_BYTES, encoding="utf-8")
            backup_file.write_text("previous-backup", encoding="utf-8")
            handler = SafeRotatingFileHandler(str(log_file))
            handler.setFormatter(logging.Formatter("%(message)s"))

            logger = logging.getLogger(f"test_worker_perm_{id(self)}")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            logger.addHandler(handler)
            try:
                with mock.patch("googlekeepflow.keep_logging.os.replace", side_effect=PermissionError("locked")):
                    logger.info("still-written")
            finally:
                logger.removeHandler(handler)

            self.assertIsNone(handler.stream)
            self.assertEqual(backup_file.read_text(encoding="utf-8"), "previous-backup")
            self.assertIn("still-written", log_file.read_text(encoding="utf-8"))

    def test_api_usage_log_rotates_at_20kb(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / USAGE_LOG_NAME
            backup_file = Path(tmp) / f"{USAGE_LOG_NAME}.1"
            log_file.write_text("x" * (LOG_MAX_BYTES - 10), encoding="utf-8")

            usage = ApiUsage()
            usage.enable(tmp, "keep_list_refresh")
            usage.add("requests", 2)
            usage.flush()

            self.assertTrue(backup_file.exists())
            self.assertEqual(backup_file.stat().st_size, LOG_MAX_BYTES - 10)
            self.assertTrue(log_file.exists())
            self.assertLess(log_file.stat().st_size, LOG_MAX_BYTES)
            self.assertIn('"keep_list_refresh"', log_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
