"""
File Lock Module - Thread-safe & multi-host file locking.
Dùng cho central_schedule.json trên Google Drive shared folder.
"""
import os
import time
import json
import logging

logger = logging.getLogger(__name__)


class FileLock:
    """
    Simple cross-platform file lock sử dụng lock file.
    Hỗ trợ Google Drive / Network Drive paths.
    """
    
    def __init__(self, file_path: str, timeout: float = 10.0, poll_interval: float = 0.2):
        self.file_path = os.path.abspath(file_path)
        self.lock_path = self.file_path + ".lock"
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._lock_fd = None
    
    def acquire(self) -> bool:
        """Acquire lock. Returns True if successful, False if timeout."""
        start = time.time()
        while True:
            try:
                # Attempt to create lock file exclusively
                self._lock_fd = os.open(
                    self.lock_path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY
                )
                # Write PID and timestamp for debugging
                info = f"{os.getpid()}|{time.time()}"
                os.write(self._lock_fd, info.encode())
                return True
            except FileExistsError:
                # Lock exists — check if stale (older than 60s)
                try:
                    age = time.time() - os.path.getmtime(self.lock_path)
                    if age > 60:
                        logger.warning(f"Stale lock detected ({age:.0f}s old), removing...")
                        self._force_release()
                        continue
                except: pass
                
                if time.time() - start >= self.timeout:
                    logger.error(f"Lock timeout ({self.timeout}s) for {self.file_path}")
                    return False
                time.sleep(self.poll_interval)
            except Exception as e:
                logger.error(f"Lock error: {e}")
                return False
    
    def release(self):
        """Release the lock."""
        try:
            if self._lock_fd is not None:
                os.close(self._lock_fd)
                self._lock_fd = None
        except: pass
        try:
            if os.path.exists(self.lock_path):
                os.remove(self.lock_path)
        except: pass
    
    def _force_release(self):
        """Force remove stale lock file."""
        try:
            os.remove(self.lock_path)
        except: pass
    
    def __enter__(self):
        if not self.acquire():
            raise TimeoutError(f"Could not acquire lock for {self.file_path}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False


class SafeJSONFile:
    """
    Thread-safe JSON file reader/writer with file locking.
    Designed for central_schedule.json on Google Drive.
    """
    
    def __init__(self, file_path: str, default_data: dict = None):
        self.file_path = os.path.abspath(file_path)
        self.lock = FileLock(self.file_path)
        self.default_data = default_data or {}
    
    def read(self) -> dict:
        """Read JSON file (no lock needed for reading)."""
        if not os.path.exists(self.file_path):
            return dict(self.default_data)
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            logger.warning(f"Corrupted JSON, returning default: {self.file_path}")
            return dict(self.default_data)
    
    def write(self, data: dict):
        """Write JSON file with file lock."""
        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        with self.lock:
            # Write to temp file first, then rename (atomic on same filesystem)
            tmp_path = self.file_path + ".tmp"
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2, default=str)
            # Replace original
            if os.path.exists(self.file_path):
                os.replace(tmp_path, self.file_path)
            else:
                os.rename(tmp_path, self.file_path)
    
    def update(self, updater_fn):
        """
        Read-modify-write with lock.
        updater_fn receives current data, should return modified data.
        """
        with self.lock:
            data = self.read()
            data = updater_fn(data)
            tmp_path = self.file_path + ".tmp"
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2, default=str)
            if os.path.exists(self.file_path):
                os.replace(tmp_path, self.file_path)
            else:
                os.rename(tmp_path, self.file_path)
            return data
