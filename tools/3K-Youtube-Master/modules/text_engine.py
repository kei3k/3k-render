import json
import logging
from pathlib import Path
from moviepy.editor import CompositeVideoClip, VideoClip

class TextOverlayEngine:
    """
    Handles parsing lyrics and creating synchronized text overlays for videos.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def parse_lyrics(self, lyrics_file: str) -> list[dict]:
        """
        Parse lyrics from a JSON file.
        Expected format: [{"text": "...", "start": 0.0, "end": 2.0}, ...]
        
        Args:
            lyrics_file (str): Path to json file.
            
        Returns:
            list[dict]: List of lyric segments.
        """
        path = Path(lyrics_file)
        if not path.exists():
            raise FileNotFoundError(f"Lyrics file not found: {lyrics_file}")
            
        self.logger.info(f"Parsing lyrics from {lyrics_file}")
        with open(path, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)
                return data
            except json.JSONDecodeError as e:
                self.logger.error(f"Invalid JSON in lyrics file: {e}")
                raise

    def create_text_clips(self, lyrics_list: list[dict], config: dict, video_size: tuple) -> list[VideoClip]:
        """
        Create a list of ImageClip objects synchronized to the lyrics using PIL directly.
        This avoids the need for ImageMagick.
        """
        from PIL import Image, ImageDraw, ImageFont
        import textwrap
        from moviepy.editor import ImageClip
        import numpy as np
        
        clips = []
        w, h = video_size
        
        fontsize = config.get('fontsize', 60)
        color = config.get('color', 'white')
        font_name = config.get('font', 'arial.ttf')
        position_method = config.get('position', 'center')
        
        # Auto-scale font based on box dimensions if provided
        box_width_pct = config.get('box_width', 0.9)
        box_height_pct = config.get('box_height', 0.2)
        font_scale = config.get('font_scale', 1.0)
        box_h_px = int(h * box_height_pct)
        
        # Auto-calculate font size: ~35% of box height, with user scale
        auto_fontsize = int(box_h_px * 0.35 * font_scale)
        if auto_fontsize > 10:  # Only use auto if reasonable
            fontsize = auto_fontsize
        
        # Try to load font, fallback to default
        try:
            font = ImageFont.truetype(font_name, fontsize)
        except IOError:
            # Try generic names if on windows
            try:
                font = ImageFont.truetype("arial.ttf", fontsize)
            except:
                font = ImageFont.load_default()
                self.logger.warning("Could not load requested font or Arial. Using default bitmap font.")

        for item in lyrics_list:
            text = item.get('text', '')
            start = float(item.get('start', 0))
            end = float(item.get('end', start + 2.0))
            duration = end - start
            
            if duration <= 0 or not text:
                continue

            try:
                # Create a transparent image
                img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
                draw = ImageDraw.Draw(img)
                
                # --- Text Wrapping Logic ---
                # Use box_width from config if available, otherwise default to 90%
                box_width_pct = config.get('box_width', 0.9)
                max_width = int(w * box_width_pct)
                avg_char_width = draw.textlength("a", font=font)
                approx_chars = int(max_width / avg_char_width) if avg_char_width > 0 else 30
                
                # Wrap
                wrapped_lines = textwrap.wrap(text, width=approx_chars)
                wrapped_text = "\n".join(wrapped_lines)
                
                # Get text size of wrapped block
                left, top, right, bottom = draw.multiline_textbbox((0, 0), wrapped_text, font=font, align='center')
                text_w = right - left
                text_h = bottom - top
                
                # Calculate position
                # position can be tuple (x, y) or string method name
                position_value = config.get('position', 'center')
                
                if isinstance(position_value, (tuple, list)) and len(position_value) == 2:
                    # Direct pixel coordinates from layout
                    x = position_value[0] - text_w / 2
                    y = position_value[1] - text_h / 2
                elif position_value == 'bottom':
                    x = (w - text_w) / 2
                    y = h - text_h - 150
                elif position_value == 'bottom_bar':
                    x = (w - text_w) / 2
                    # Logic for padding mode in Shorts. 
                    video_content_bottom = (h / 2) + ( (w * 9/16) / 2 )
                    available_space_center = video_content_bottom + (h - video_content_bottom) / 2
                    y = available_space_center - (text_h / 2)
                else:
                    # Center default
                    x = (w - text_w) / 2
                    y = (h - text_h) / 2

                # Draw text (simple without advanced effects for now to ensure stability)
                # Stroke simulation (draw text multiple times locally)
                # Gradient Setup
                color_end = config.get('color_end', '')
                
                # Draw text
                # Stroke
                stroke_width = config.get('stroke_width', 0)
                stroke_color = config.get('stroke_color', 'black')
                
                if stroke_width > 0:
                    for dx in range(-stroke_width, stroke_width + 1):
                        for dy in range(-stroke_width, stroke_width + 1):
                            draw.multiline_text((x + dx, y + dy), wrapped_text, font=font, fill=stroke_color, align='center')

                if color_end and color_end != color:
                    # Gradient Text
                    self.logger.info(f"Drawing gradient text: {color} -> {color_end}")
                    # 1. Create Mask of Text
                    # We need a fresh mask image just for the text shape
                    # To avoid stroking the gradient, we should draw text locally
                    text_mask = Image.new('L', (w, h), 0)
                    tm_draw = ImageDraw.Draw(text_mask)
                    tm_draw.multiline_text((x, y), wrapped_text, font=font, fill=255, align='center')
                    
                    # 2. Create Gradient
                    # Simple Vertical Gradient
                    base_grad = Image.new('RGBA', (w, h), color)
                    end_grad = Image.new('RGBA', (w, h), color_end)
                    
                    # Gradient mask (vertical)
                    grad_mask = Image.new('L', (w, h))
                    gm_draw = ImageDraw.Draw(grad_mask)
                    # We only need gradient over the text height really, but full screen is easy
                    for ly in range(h):
                        val = int(255 * (ly / h))
                        gm_draw.line([(0, ly), (w, ly)], fill=val)
                        
                    gradient_layer = Image.composite(end_grad, base_grad, grad_mask)
                    
                    # 3. Paste Gradient using Text Mask
                    img.paste(gradient_layer, (0,0), mask=text_mask)
                else:
                    # Log color being used
                    self.logger.info(f"Drawing text with color: {color}")
                    draw.multiline_text((x, y), wrapped_text, font=font, fill=color, align='center')
                
                # Convert RGBA to RGB for MoviePy compatibility
                img_np = np.array(img)
                # Keep only RGB channels
                img_rgb = img_np[:, :, :3]
                # Create alpha mask
                img_alpha = img_np[:, :, 3] / 255.0
                
                # Create ImageClip with RGB
                txt_clip = ImageClip(img_rgb)
                # Set mask from alpha channel
                mask_clip = ImageClip(img_alpha, ismask=True)
                txt_clip = txt_clip.set_mask(mask_clip)
                txt_clip = txt_clip.set_start(start).set_duration(duration).set_position('center')
                
                # Add basic fade effect
                txt_clip = txt_clip.crossfadein(0.2).crossfadeout(0.2)
                
                clips.append(txt_clip)
                
            except Exception as e:
                self.logger.warning(f"Failed to create text clip for '{text}': {e}")
                
        return clips

    def apply_text_to_video(self, video_clip, text_clips: list) -> CompositeVideoClip:
        """
        Overlay text clips onto the video.
        
        Args:
            video_clip (VideoFileClip): Base video.
            text_clips (list): Text overlays.
            
        Returns:
            CompositeVideoClip: Final composition.
        """
        self.logger.info(f"Overlaying {len(text_clips)} text segments.")
        # Combine video with all text clips
        final = CompositeVideoClip([video_clip] + text_clips)
        return final

    def sync_lyrics_to_beats(self, lyrics: list[dict], beat_times: list[float]) -> list[dict]:
        """
        Optional: Adjust lyric start/end times to snap to nearest beats.
        Only snaps if the nearest beat is within MAX_SNAP_DISTANCE, otherwise keeps original timing.
        
        Args:
            lyrics (list): Original lyrics.
            beat_times (list): Detected beat timestamps.
            
        Returns:
            list: Retimed lyrics.
        """
        import numpy as np
        
        MAX_SNAP_DISTANCE = 0.5  # Only snap if beat is within 0.5 seconds
        
        if not beat_times or len(beat_times) == 0:
            return lyrics
            
        beat_arr = np.array(beat_times)
        
        for item in lyrics:
            start = item['start']
            end = item['end']
            
            # Find nearest beat to start
            idx_start = (np.abs(beat_arr - start)).argmin()
            nearest_start = beat_arr[idx_start]
            
            # Only snap if within MAX_SNAP_DISTANCE
            if abs(nearest_start - start) <= MAX_SNAP_DISTANCE:
                new_start = nearest_start
            else:
                new_start = start  # Keep original timing
            
            # Find nearest beat to end
            idx_end = (np.abs(beat_arr - end)).argmin()
            nearest_end = beat_arr[idx_end]
            
            if abs(nearest_end - end) <= MAX_SNAP_DISTANCE:
                new_end = nearest_end
            else:
                new_end = end  # Keep original timing
            
            # Ensure duration > 0.5s
            if new_end - new_start < 0.5:
                new_end = new_start + 0.5
            
            item['start'] = float(new_start)
            item['end'] = float(new_end)
            
        return lyrics
