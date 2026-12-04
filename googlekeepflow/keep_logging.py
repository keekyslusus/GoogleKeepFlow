from logging.handlers import RotatingFileHandler
import os
from pathlib import Path


LOG_MAX_BYTES = 20 * 1024
LOG_BACKUP_COUNT = 1


def rotate_file(path, backup_count=LOG_BACKUP_COUNT):
    if backup_count <= 0:
        return
    file_path = Path(path)
    for index in range(backup_count - 1, 0, -1):
        src = Path(f"{file_path}.{index}")
        dst = Path(f"{file_path}.{index + 1}")
        if src.exists():
            os.replace(src, dst)
    if file_path.exists():
        os.replace(file_path, Path(f"{file_path}.1"))


def rotate_file_if_needed(path, incoming_bytes, max_bytes=LOG_MAX_BYTES, backup_count=LOG_BACKUP_COUNT):
    if max_bytes <= 0 or backup_count <= 0:
        return
    file_path = Path(path)
    try:
        if not file_path.is_file():
            return
        current_size = file_path.stat().st_size
        if current_size <= 0 or current_size + incoming_bytes < max_bytes:
            return
        rotate_file(file_path, backup_count=backup_count)
    except OSError:
        pass


class SafeRotatingFileHandler(RotatingFileHandler):
    def __init__(
        self,
        filename,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    ):
        super().__init__(
            filename,
            maxBytes=maxBytes,
            backupCount=backupCount,
            encoding=encoding,
            delay=True,
        )

    def shouldRollover(self, record):
        if self.maxBytes <= 0:
            return False
        if not os.path.exists(self.baseFilename) or not os.path.isfile(self.baseFilename):
            return False
        try:
            current_size = os.path.getsize(self.baseFilename)
        except OSError:
            return False
        if current_size <= 0:
            return False
        msg = f"{self.format(record)}\n"
        encoded_len = len(msg.encode(self.encoding or "utf-8", errors="replace"))
        return current_size + encoded_len >= self.maxBytes

    def doRollover(self):
        if self.stream:
            try:
                self.stream.close()
            except OSError:
                pass
            self.stream = None
        try:
            rotate_file(self.baseFilename, backup_count=self.backupCount)
        except OSError:
            pass

    def emit(self, record):
        try:
            super().emit(record)
        finally:
            if self.stream:
                try:
                    self.stream.close()
                except OSError:
                    pass
                self.stream = None
