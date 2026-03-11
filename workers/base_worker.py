"""
Base Worker - Parent class cho tất cả workers
"""
import os
import json
import subprocess
import logging
from datetime import datetime
from pathlib import Path

class BaseWorker:
    def __init__(self, name: str, settings: dict):
        self.name = name
        self.settings = settings
        self.logger = self._setup_logger()
    
    def _setup_logger(self):
        logger = logging.getLogger(self.name)
        logger.setLevel(logging.INFO)
        
        # Log to file
        log_dir = Path(__file__).parent.parent / "logs"
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / f"{datetime.now().strftime('%Y-%m-%d')}.log"
        
        handler = logging.FileHandler(log_file, encoding='utf-8')
        handler.setFormatter(logging.Formatter(
            '%(asctime)s [%(name)s] %(levelname)s: %(message)s'
        ))
        logger.addHandler(handler)
        
        # Also log to console
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter('[%(name)s] %(message)s'))
        logger.addHandler(console)
        
        return logger
    
    def run_command(self, cmd: list, cwd: str = None, timeout: int = None) -> dict:
        """Run a shell command and return result"""
        timeout = timeout or self.settings.get('defaults', {}).get('timeout_seconds', 300)
        
        self.logger.info(f"Running: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=True
            )
            
            return {
                'success': result.returncode == 0,
                'stdout': result.stdout,
                'stderr': result.stderr,
                'returncode': result.returncode
            }
        except subprocess.TimeoutExpired:
            self.logger.error(f"Command timed out after {timeout}s")
            return {'success': False, 'error': 'timeout'}
        except Exception as e:
            self.logger.error(f"Command failed: {e}")
            return {'success': False, 'error': str(e)}
    
    def run_python_script(self, script_path: str, args: list = None, cwd: str = None) -> dict:
        """Run a Python script"""
        cmd = ['python', script_path] + (args or [])
        return self.run_command(cmd, cwd=cwd)
    
    def execute(self, task: dict) -> dict:
        """Override in subclass"""
        raise NotImplementedError("Subclass must implement execute()")
