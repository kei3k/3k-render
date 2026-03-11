"""
CapMaster Worker — Inject audio/video vào CapCut Template
Sử dụng pyCapCut thông qua 3K-CapMaster bridge.
"""
import os
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from base_worker import BaseWorker


class CapMasterWorker(BaseWorker):
    def __init__(self, settings: dict):
        super().__init__("CapMasterWorker", settings)
        self.capmaster_path = Path(os.path.dirname(__file__)).parent / "tools" / "3K-CapMaster"

    def execute(self, task: dict, log_callback=None) -> dict:
        """
        Inject audio/video vào CapCut Template, tạo draft mới.

        task keys:
            audio_path: str       — Đường dẫn file nhạc
            template_name: str    — Tên template CapCut
            video_path: str|None  — Đường dẫn video/ảnh nền (optional)
            drafts_dir: str|None  — Đường dẫn CapCut Drafts (optional, auto-detect)
        """
        audio_path = task.get('audio_path')
        template_name = task.get('template_name')
        video_path = task.get('video_path')
        drafts_dir = task.get('drafts_dir')
        auto_lyrics = task.get('auto_lyrics', False)
        lyrics_correction = task.get('lyrics_correction', False)

        if not audio_path or not template_name:
            return {'success': False, 'error': 'Missing audio_path or template_name'}

        def _log(msg, level="info"):
            self.logger.info(msg)
            if log_callback:
                log_callback(msg, level)

        try:
            # Add 3K-CapMaster to path
            sys.path.insert(0, str(self.capmaster_path))
            # Force reload to pick up code changes without restarting
            import importlib
            if 'three_k_bridge_core' in sys.modules:
                importlib.reload(sys.modules['three_k_bridge_core'])
            from three_k_bridge_core import (
                auto_detect_drafts_dir, process_job
            )
            import pycapcut as cc

            # Detect drafts dir
            if not drafts_dir:
                drafts_dir = auto_detect_drafts_dir()
            if not drafts_dir:
                return {'success': False, 'error': 'Không tìm thấy CapCut Drafts folder'}

            _log(f"📁 Drafts: {drafts_dir}")
            _log(f"🎵 Audio: {Path(audio_path).name}")
            _log(f"📋 Template: {template_name}")

            draft_folder = cc.DraftFolder(drafts_dir)

            output_name, success = process_job(
                draft_folder=draft_folder,
                template_name=template_name,
                audio_path=audio_path,
                video_path=video_path,
                auto_lyrics=auto_lyrics,
                lyrics_correction=lyrics_correction,
                gemini_api_key=self.settings.get('gemini_api_key')
            )

            if success:
                _log(f"✅ Draft tạo thành công: {output_name}", "success")
                return {
                    'success': True,
                    'draft_name': output_name,
                    'drafts_dir': drafts_dir
                }
            else:
                return {'success': False, 'error': f'Failed to create draft: {output_name}'}

        except Exception as e:
            self.logger.error(f"❌ CapMaster error: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
            return {'success': False, 'error': str(e)}

    @staticmethod
    def scan_templates(drafts_dir=None):
        """Quét thư mục Drafts, trả về list tên templates."""
        if not drafts_dir:
            sys.path.insert(0, str(Path(os.path.dirname(__file__)).parent / "tools" / "3K-CapMaster"))
            try:
                from three_k_bridge_core import auto_detect_drafts_dir
                drafts_dir = auto_detect_drafts_dir()
            except ImportError:
                pass

        if not drafts_dir or not os.path.isdir(drafts_dir):
            return []

        templates = []
        for item in sorted(os.listdir(drafts_dir)):
            draft_path = os.path.join(drafts_dir, item)
            content_file = os.path.join(draft_path, "draft_content.json")
            if os.path.isdir(draft_path) and os.path.isfile(content_file):
                templates.append(item)
        return templates
