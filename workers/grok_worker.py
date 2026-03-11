"""
Grok Worker - Wrapper để gọi 3K Auto Grok tool
Chuyển ảnh thành video bằng Grok
"""
import os
import sys
import time
import glob
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from base_worker import BaseWorker

class GrokWorker(BaseWorker):
    def __init__(self, settings: dict):
        super().__init__("GrokWorker", settings)
        self.tool_path = Path(settings['paths']['grok_tool'])
    
    def execute(self, task: dict) -> dict:
        """
        Execute Grok image-to-video task
        
        task = {
            'image_path': 'path/to/image.png',  # hoặc folder chứa nhiều ảnh
            'prompt': 'camera zoom in slowly...',
            'output_dir': 'path/to/output',
            'profile': '1'  # Chrome profile to use
        }
        """
        image_path = task.get('image_path')
        prompt = task.get('prompt', 'cinematic camera movement, slow zoom')
        output_dir = task.get('output_dir')
        profile = task.get('profile', '1')
        
        self.logger.info(f"Starting Grok video generation")
        self.logger.info(f"Image: {image_path}")
        self.logger.info(f"Prompt: {prompt}")
        
        try:
            # Add tool to path
            sys.path.insert(0, str(self.tool_path))
            from browser_setup import get_driver
            
            os.makedirs(output_dir, exist_ok=True)
            
            # Setup Chrome profile path
            profile_path = self.tool_path / "Profiles" / profile
            
            # Initialize browser
            driver = get_driver(str(profile_path))
            
            # Navigate to Grok imagine
            driver.get("https://grok.com/imagine")
            time.sleep(3)
            
            # Handle image input
            if os.path.isdir(image_path):
                images = glob.glob(os.path.join(image_path, "*.png")) + \
                         glob.glob(os.path.join(image_path, "*.jpg"))
            else:
                images = [image_path]
            
            generated_videos = []
            
            for img in images:
                self.logger.info(f"Processing: {img}")
                
                # Upload image (find upload button and send keys)
                try:
                    from selenium.webdriver.common.by import By
                    from selenium.webdriver.support.ui import WebDriverWait
                    from selenium.webdriver.support import expected_conditions as EC
                    
                    # Wait for page load
                    WebDriverWait(driver, 30).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body"))
                    )
                    
                    # Find file input and upload
                    file_inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
                    if file_inputs:
                        file_inputs[0].send_keys(os.path.abspath(img))
                        time.sleep(2)
                    
                    # Enter prompt
                    text_areas = driver.find_elements(By.TAG_NAME, "textarea")
                    if text_areas:
                        text_areas[0].clear()
                        text_areas[0].send_keys(prompt)
                        time.sleep(1)
                    
                    # Click generate button
                    buttons = driver.find_elements(By.TAG_NAME, "button")
                    for btn in buttons:
                        if "generate" in btn.text.lower() or "create" in btn.text.lower():
                            btn.click()
                            break
                    
                    # Wait for generation (this could take a while)
                    self.logger.info("Waiting for video generation...")
                    time.sleep(60)  # Grok takes time
                    
                    # Download result
                    # (This part needs customization based on actual Grok UI)
                    video_name = Path(img).stem + "_video.mp4"
                    video_path = os.path.join(output_dir, video_name)
                    
                    # Try to find download button
                    download_btns = driver.find_elements(By.XPATH, "//*[contains(text(), 'Download')]")
                    if download_btns:
                        download_btns[0].click()
                        time.sleep(5)
                        generated_videos.append(video_path)
                    
                except Exception as e:
                    self.logger.error(f"Error processing {img}: {e}")
                    continue
            
            driver.quit()
            
            return {
                'success': len(generated_videos) > 0,
                'videos': generated_videos,
                'count': len(generated_videos)
            }
            
        except Exception as e:
            self.logger.error(f"Grok worker error: {e}")
            return {'success': False, 'error': str(e)}


if __name__ == "__main__":
    import json
    
    with open(Path(__file__).parent.parent / "config" / "settings.json") as f:
        settings = json.load(f)
    
    worker = GrokWorker(settings)
    
    result = worker.execute({
        'image_path': r'D:\K\3K-Orchestrator\test\cover.png',
        'prompt': 'cinematic slow zoom, particles floating',
        'output_dir': r'D:\K\3K-Orchestrator\output\riot-track-lab',
        'profile': '1'
    })
    
    print(f"Result: {result}")
