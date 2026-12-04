from functools import cached_property
import logging
import os
from pathlib import Path

from flox import Flox

from googlekeepflow.keep_logging import LOG_BACKUP_COUNT, LOG_MAX_BYTES, SafeRotatingFileHandler


PLUGIN_DIR = Path(__file__).resolve().parent.parent


class KeepFloxPlugin(Flox):
    @cached_property
    def plugindir(self):
        return str(PLUGIN_DIR)

    @cached_property
    def logger(self):
        logger = logging.getLogger("")
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            try:
                handler.close()
            except OSError:
                pass
        log_handler = SafeRotatingFileHandler(
            os.path.join(self.plugindir, "plugin.log"),
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(log_handler)
        logger.setLevel(logging.WARNING)
        return logger

    @cached_property
    def settings(self):
        if getattr(self, "_settings", None):
            return self._settings
        settings_dir = os.path.dirname(self.settings_path)
        if settings_dir:
            os.makedirs(settings_dir, exist_ok=True)
        return super().settings
