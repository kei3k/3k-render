"""
Suno Worker - Wrapper để gọi 3K Sunoty
Remix audio với Suno AI
"""
import os
import sys
import time
import shutil
import glob
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from base_worker import BaseWorker

class SunoWorker(BaseWorker):
    def __init__(self, settings: dict):
        super().__init__("SunoWorker", settings)
        self.tool_path = Path(settings['paths']['suno_tool'])
        self.chrome_profile = settings.get('suno', {}).get('chrome_profile', 'Default')
        
        # Add suno tool to path
        sys.path.insert(0, str(self.tool_path))
    
    def execute(self, task: dict) -> dict:
        """
        Execute Suno remix task
        
        task = {
            'audio_path': '/path/to/source.mp3',
            'style': 'punk rock, energetic',
            'prompt': 'Remix this song with punk rock style',  # Optional
            'count': 3,
            'output_dir': '/path/to/output'
        }
        """
        audio_path = task.get('audio_path')
        style = task.get('style', '')
        prompt = task.get('prompt', f"Cover this song in {style} style")
        count = task.get('count', 3)
        output_dir = task.get('output_dir')
        
        self.logger.info(f"Starting Suno remix: {audio_path}")
        self.logger.info(f"Style: {style}, Prompt: {prompt[:50]}..., Count: {count}")
        
        if not audio_path or not os.path.exists(audio_path):
            return {'success': False, 'error': f'Audio file not found: {audio_path}'}
        
        try:
            # Import Suno automation
            from selenium_suno import SunoBrowserAutomation
            
            # Chrome profile path
            user_data_dir = self.settings.get('suno', {}).get('user_data_dir')
            
            self.logger.info("Initializing Suno browser...")
            suno = SunoBrowserAutomation(headless=False, user_data_dir=user_data_dir)
            
            results = []
            
            try:
                # Navigate to Suno
                self.logger.info("Navigating to Suno...")
                suno.navigate_to_suno()
                time.sleep(3)
                
                # Wait for login (if needed)
                self.logger.info("Checking login status...")
                if not suno.wait_for_login(timeout=60):
                    return {'success': False, 'error': 'Login required - please login manually'}
                
                # Generate remixes
                for i in range(count):
                    self.logger.info(f"Generating remix {i+1}/{count}...")
                    
                    result = suno.generate_remix(
                        prompt=f"{prompt} - Version {i+1}",
                        audio_path=audio_path,
                        title=f"Remix v{i+1}",
                        style=style,
                        wait_for_generation=True,
                        max_wait=600
                    )
                    
                    if result.get('status') == 'error':
                        self.logger.warning(f"Remix {i+1} failed: {result.get('error')}")
                    else:
                        results.append(result)
                        self.logger.info(f"Remix {i+1} submitted successfully")
                    
                    # Wait between generations
                    if i < count - 1:
                        time.sleep(5)
                
                # Download generated songs
                if results:
                    self.logger.info("Downloading generated songs...")
                    songs = suno.get_latest_songs(count=count)
                    
                    # Create output directory
                    if output_dir:
                        os.makedirs(output_dir, exist_ok=True)
                        
                        downloaded_files = []
                        for song in songs:
                            if suno.download_song_files(song, output_dir):
                                downloaded_files.append(song.get('title', 'Unknown'))
                        
                        # Find downloaded mp3 files
                        time.sleep(5)  # Wait for downloads
                        mp3_files = glob.glob(os.path.join(output_dir, "*.mp3"))
                        
                        return {
                            'success': len(mp3_files) > 0,
                            'files': mp3_files,
                            'count': len(mp3_files),
                            'results': results
                        }
                
                return {
                    'success': len(results) > 0,
                    'results': results,
                    'count': len(results)
                }
                
            finally:
                # Close browser
                try:
                    suno.close()
                except:
                    pass
                    
        except Exception as e:
            self.logger.error(f"Suno worker error: {e}")
            return {'success': False, 'error': str(e)}
    
    def download_only(self, count: int = 3, output_dir: str = None) -> dict:
        """
        Download mode - only download latest songs without generating new ones
        """
        try:
            from selenium_suno import SunoBrowserAutomation
            
            user_data_dir = self.settings.get('suno', {}).get('user_data_dir')
            suno = SunoBrowserAutomation(headless=False, user_data_dir=user_data_dir)
            
            try:
                suno.navigate_to_suno()
                time.sleep(3)
                
                if not suno.wait_for_login(timeout=30):
                    return {'success': False, 'error': 'Login required'}
                
                songs = suno.get_latest_songs(count=count)
                
                if output_dir:
                    os.makedirs(output_dir, exist_ok=True)
                    
                    for song in songs:
                        suno.download_song_files(song, output_dir)
                    
                    time.sleep(5)
                    mp3_files = glob.glob(os.path.join(output_dir, "*.mp3"))
                    
                    return {
                        'success': len(mp3_files) > 0,
                        'files': mp3_files,
                        'count': len(mp3_files)
                    }
                
                return {'success': True, 'songs': [s.get('title') for s in songs]}
                
            finally:
                try:
                    suno.close()
                except:
                    pass
                    
        except Exception as e:
            self.logger.error(f"Download error: {e}")
            return {'success': False, 'error': str(e)}


if __name__ == "__main__":
    import json
    
    with open(Path(__file__).parent.parent / "config" / "settings.json") as f:
        settings = json.load(f)
    
    worker = SunoWorker(settings)
    
    # Test download only
    result = worker.download_only(count=2, output_dir="./test_output")
    print(f"Result: {json.dumps(result, indent=2, default=str)}")
