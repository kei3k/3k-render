"""
Trending Worker - Wrapper để gọi 3K-yt-trending tool
Tìm video trending và download audio gốc
"""
import os
import sys
import json
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from base_worker import BaseWorker

class TrendingWorker(BaseWorker):
    def __init__(self, settings: dict):
        super().__init__("TrendingWorker", settings)
        self.tool_path = Path(settings['paths']['trending_tool'])
        self.output_path = self.tool_path / "output" / "downloads"
    
    def execute(self, task: dict) -> dict:
        """
        Execute trending search and download task
        
        task = {
            'channel_id': 'riot-track-lab',  # Channel config to use
            'query': 'punk rock trending',    # Optional: custom search query
            'count': 5,                       # Number of videos to find
            'auto_download': True             # Whether to download audio
        }
        """
        channel_id = task.get('channel_id', 'default')
        query = task.get('query')
        count = task.get('count', 5)
        auto_download = task.get('auto_download', True)
        
        self.logger.info(f"Starting trending search for: {channel_id}")
        self.logger.info(f"Query: {query or 'Using channel config'}")
        self.logger.info(f"Count: {count}")
        
        try:
            # Ensure output directory exists
            self.output_path.mkdir(parents=True, exist_ok=True)
            
            # Method 1: Call via npm/tsx (TypeScript)
            # Check if tsx is available
            result = self._run_tsx_command(channel_id, query, count, auto_download)
            
            if result.get('success'):
                return result
            
            # Method 2: Fallback - use yt-dlp directly with manual search
            self.logger.info("Falling back to direct yt-dlp download...")
            return self._direct_download(query or channel_id, count)
            
        except Exception as e:
            self.logger.error(f"Trending worker error: {e}")
            return {'success': False, 'error': str(e)}
    
    def _run_tsx_command(self, channel_id: str, query: str, count: int, auto_download: bool) -> dict:
        """Run the TypeScript tool via tsx"""
        try:
            # Build command
            cmd = ['npx', 'tsx', 'src/index.ts']
            
            if query:
                cmd.extend(['--query', query])
            else:
                cmd.extend(['--channel', channel_id])
            
            cmd.extend(['--count', str(count)])
            
            if auto_download:
                cmd.append('--download')
            
            self.logger.info(f"Running: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd,
                cwd=str(self.tool_path),
                capture_output=True,
                text=True,
                timeout=300,
                shell=True
            )
            
            if result.returncode == 0:
                # Parse output to find downloaded files
                downloads = list(self.output_path.glob("*.mp3"))
                downloads.sort(key=lambda x: x.stat().st_mtime, reverse=True)
                
                # Get the most recent downloads
                recent_downloads = downloads[:count]
                
                return {
                    'success': True,
                    'files': [str(f) for f in recent_downloads],
                    'count': len(recent_downloads),
                    'stdout': result.stdout
                }
            else:
                self.logger.warning(f"tsx command failed: {result.stderr}")
                return {'success': False, 'error': result.stderr}
                
        except subprocess.TimeoutExpired:
            return {'success': False, 'error': 'Command timed out'}
        except Exception as e:
            self.logger.warning(f"tsx method failed: {e}")
            return {'success': False, 'error': str(e)}
    
    def _direct_download(self, search_term: str, count: int) -> dict:
        """Direct download using yt-dlp with search"""
        try:
            # Use yt-dlp to search and download
            output_template = str(self.output_path / "%(title)s_%(id)s.%(ext)s")
            
            cmd = [
                'yt-dlp',
                f'ytsearch{count}:{search_term}',
                '-x',                          # Extract audio
                '--audio-format', 'mp3',
                '--audio-quality', '0',
                '-o', output_template,
                '--no-playlist',
                '--max-downloads', str(count)
            ]
            
            self.logger.info(f"Direct download: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600  # 10 minutes for multiple downloads
            )
            
            # Find downloaded files
            downloads = list(self.output_path.glob("*.mp3"))
            downloads.sort(key=lambda x: x.stat().st_mtime, reverse=True)
            recent = downloads[:count]
            
            return {
                'success': len(recent) > 0,
                'files': [str(f) for f in recent],
                'count': len(recent),
                'method': 'direct_yt-dlp'
            }
            
        except Exception as e:
            self.logger.error(f"Direct download failed: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_suggestions(self, channel_id: str) -> list:
        """Get video suggestions from cache"""
        suggestions_path = self.tool_path / "output" / "suggestions"
        
        suggestions = []
        for file in suggestions_path.glob(f"{channel_id}*.json"):
            with open(file) as f:
                data = json.load(f)
                suggestions.extend(data.get('videos', []))
        
        return suggestions
    
    def list_downloads(self) -> list:
        """List all downloaded audio files"""
        files = list(self.output_path.glob("*.mp3"))
        return [
            {
                'path': str(f),
                'name': f.stem,
                'size': f.stat().st_size,
                'modified': f.stat().st_mtime
            }
            for f in sorted(files, key=lambda x: x.stat().st_mtime, reverse=True)
        ]


if __name__ == "__main__":
    import json
    
    with open(Path(__file__).parent.parent / "config" / "settings.json") as f:
        settings = json.load(f)
    
    worker = TrendingWorker(settings)
    
    # Test: search and download punk rock trending
    result = worker.execute({
        'query': 'punk rock trending music 2024',
        'count': 3,
        'auto_download': True
    })
    
    print(f"Result: {json.dumps(result, indent=2)}")
    
    # List downloads
    print("\nDownloaded files:")
    for f in worker.list_downloads()[:5]:
        print(f"  - {f['name']}")
