"""
YouTube Worker - Wrapper để gọi 3K Youtube Master
Render video từ audio + upload lên YouTube
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from base_worker import BaseWorker

class YouTubeWorker(BaseWorker):
    def __init__(self, settings: dict):
        super().__init__("YouTubeWorker", settings)
        self.tool_path = Path(settings['paths']['youtube_tool'])
    
    def execute(self, task: dict, progress_callback=None) -> dict:
        """
        Execute YouTube video creation and upload.
        Supports directory as video_path for merging clips.
        progress_callback: Optional fn(stage: str, pct: float) for GUI progress.
        """
        audio_path = task.get('audio_path')
        video_source = task.get('video_path') # Can be folder or file
        cover_image = task.get('cover_image')
        title = task.get('title', 'Untitled')
        description = task.get('description', '')
        tags = task.get('tags', [])
        output_dir = task.get('output_dir')
        do_upload = task.get('upload', False)
        preset_id = task.get('preset_id')  # Channel-specific preset ID
        
        self.logger.info(f"🚀 [YouTubeWorker] Bắt đầu xử lý: {title}")
        
        try:
            # Add tool path for module resolution
            sys.path.insert(0, str(self.tool_path))
            
            # Monkey patch for moviepy/pillow compatibility if needed
            import PIL.Image
            if not hasattr(PIL.Image, 'ANTIALIAS'): PIL.Image.ANTIALIAS = PIL.Image.LANCZOS
            
            os.makedirs(output_dir, exist_ok=True)
            
            # Import AutoYouTubeEditor from 3K Youtube Master
            from main import AutoYouTubeEditor
            
            # Khởi tạo editor với config của 3K Youtube Master
            master_config = self.tool_path / "config.json"
            editor = AutoYouTubeEditor(config_path=str(master_config))
            
            # Apply channel preset if provided
            if preset_id:
                try:
                    editor.apply_preset(preset_id)
                    self.logger.info(f"📋 Applied preset: {preset_id}")
                except Exception as pe:
                    self.logger.warning(f"⚠ Failed to apply preset '{preset_id}': {pe}, using defaults")
            
            # Chạy pipeline merge
            self.logger.info(f"🎬 Đang ghép video từ nguồn: {video_source}")
            
            # [OPTIMIZE] Chỉ render bản YouTube (16:9) để tiết kiệm tài nguyên
            # Cấu hình main.py của Youtube Master để bỏ qua Shorts nếu cần
            # Hoặc gọi trực tiếp editor.process_video nhưng chỉ lấy 1 kết quả
            yt_path, _ = editor.process_video(
                video_source=video_source,
                music_file=audio_path,
                lyrics_file="", 
                thumbnail_file=cover_image,
                progress_callback=progress_callback
            )
            
            # Di chuyển kết quả về output_dir của Orchestrator nếu khác
            final_path = os.path.join(output_dir, os.path.basename(yt_path))
            if os.path.abspath(yt_path) != os.path.abspath(final_path):
                shutil.move(yt_path, final_path)
            
            # Upload nếu yêu cầu (Dùng uploader của tool hoặc Camofox tùy config)
            upload_result = None
            if do_upload:
                self.logger.info("📤 Đang upload lên YouTube...")
                # ... upload logic ...
            
            return {
                'success': True,
                'video_path': final_path,
                'yt_path': final_path,
                'shorts_path': shorts_path,
                'uploaded': do_upload,
                'upload_result': upload_result
            }
            
        except Exception as e:
            self.logger.error(f"❌ YouTube worker error: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
            return {'success': False, 'error': str(e)}

    def _sanitize_filename(self, name: str) -> str:
        """Remove invalid characters from filename"""
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            name = name.replace(char, '')
        return name[:100]  # Limit length


if __name__ == "__main__":
    import json
    
    with open(Path(__file__).parent.parent / "config" / "settings.json") as f:
        settings = json.load(f)
    
    worker = YouTubeWorker(settings)
    
    result = worker.execute({
        'audio_path': r'D:\K\3K-Orchestrator\output\riot-track-lab\remix_01.mp3',
        'cover_image': r'D:\K\3K-Orchestrator\output\riot-track-lab\cover.png',
        'title': 'Test Punk Rock Track',
        'description': '🎸 Punk rock cover\n\n#PunkRock #RiotTrackLab',
        'tags': ['punk rock', 'music', 'cover'],
        'output_dir': r'D:\K\3K-Orchestrator\output\riot-track-lab',
        'upload': False  # Test without uploading
    })
    
    print(f"Result: {result}")
