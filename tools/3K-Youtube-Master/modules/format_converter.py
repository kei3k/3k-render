from moviepy.editor import VideoFileClip, ColorClip, CompositeVideoClip
import logging

class FormatConverter:
    """
    Handles format conversion for YouTube (16:9) and Shorts (9:16).
    """

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def create_youtube_version(self, video_clip: VideoFileClip) -> VideoFileClip:
        """
        Ensure video is 16:9 (1920x1080).
        If already landscape, simple resize. If portrait, adds blurred background.
        
        Args:
            video_clip: Input video.
            
        Returns:
            VideoFileClip: 1920x1080 clip.
        """
        target_size = (1920, 1080)
        self.logger.info("Creating YouTube 16:9 version.")
        
        w, h = video_clip.size
        # Simple resize for this tool's scope (assuming inputs are mostly correct aspect)
        # Detailed logic: if mismatch, we can crop or pad.
        # Here we just implement crop to ratio logic via VideoProcessor's helper logic if needed,
        # but locally we'll simply resize if close, or crop center.
        
        # Strategy: Center Crop to 16:9 then Resize
        target_ratio = 16/9
        current_ratio = w / h
        
        if abs(current_ratio - target_ratio) > 0.1:
            # Crop to aspect first
            if current_ratio > target_ratio:
                new_w = h * target_ratio
                video_clip = video_clip.crop(x1=(w/2 - new_w/2), width=new_w, height=h)
            else:
                new_h = w / target_ratio
                video_clip = video_clip.crop(y1=(h/2 - new_h/2), width=w, height=new_h)
                
        return video_clip.resize(target_size)

    def create_shorts_version(self, video_clip: VideoFileClip, mode='pad', log_padding_color=(0,0,0)) -> VideoFileClip:
        """
        Create a 9:16 (1080x1920) version for Shorts.
        
        Args:
            video_clip: Input video.
            mode (str): 'crop' to fill screen, 'pad' to keep aspect ratio with bars.
            log_padding_color (tuple): RGB color for padding (default black).
            
        Returns:
            VideoFileClip: 1080x1920 clip.
        """
        target_size = (1080, 1920)
        self.logger.info(f"Creating Shorts 9:16 version (Mode: {mode}).")
        
        w, h = video_clip.size
        
        if mode == 'pad':
            # ... (existing pad logic) ...
            # 1. Resize main clip to fit width of 1080
            ratio = 1080 / w
            new_h = int(h * ratio)
            resized_clip = video_clip.resize(width=1080)
            
            # 2. Create background
            bg_clip = ColorClip(size=target_size, color=log_padding_color, duration=video_clip.duration)
            
            # 3. Composite
            final = CompositeVideoClip([bg_clip, resized_clip.set_position("center")])
            return final

        elif mode == 'blur':
            # Blur Background Implementation
            # 1. Create Background: Resize directly to target size (1080x1920)
            #    This avoids creating huge intermediate frames (e.g. 3413x1920 for 16:9 input)
            bg_clip = video_clip.resize(target_size)
            
            # Apply blur via resize trick (fast pixelated blur effect)
            bg_clip = bg_clip.resize(0.05).resize(1/0.05)
            # Ideally we use an actual blur if performance allows, but for "Auto" tool speed is key.
            # Let's try to add a dark overlay on top of blur to make text readable
            dark_layer = ColorClip(size=target_size, color=(0,0,0), duration=video_clip.duration).set_opacity(0.4)
            
            # 2. Foreground: Same as pad mode (fit width 1080)
            fg_clip = video_clip.resize(width=1080)
            
            # 3. Composite
            final = CompositeVideoClip([bg_clip, dark_layer, fg_clip.set_position("center")])
            return final

        else:
            # Crop Implementation
            target_ratio = 9/16
            current_ratio = w / h
            
            # Crop logic
            if current_ratio > target_ratio:
                # Too wide, crop width
                new_w = h * target_ratio
                video_clip = video_clip.crop(x1=(w/2 - new_w/2), width=new_w, height=h)
            else:
                # Too tall, crop height
                new_h = w / target_ratio
                video_clip = video_clip.crop(y1=(h/2 - new_h/2), width=w, height=new_h)
                
            return video_clip.resize(target_size)

    def apply_shorts_template(self, shorts_clip: VideoFileClip, template_config: dict = None) -> VideoFileClip:
        """
        Add a 'safe zone' overlay or header/footer templates for Shorts.
        
        Args:
            shorts_clip: 9:16 video.
            template_config: Config for template (optional).
            
        Returns:
            CompositeVideoClip: Video with template.
        """
        # Example: Add a slight gradient at bottom for text readability?
        # For now, just return as-is or add a simple watermark if requested
        return shorts_clip
