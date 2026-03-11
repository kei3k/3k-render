import os
import logging
import numpy as np
from pathlib import Path
from moviepy.editor import VideoFileClip, concatenate_videoclips, vfx
import moviepy.video.fx.all as vfx_all

class VideoProcessor:
    """
    Handles video processing tasks including loading, concatenating, 
    syncing to audio beats, and applying color grading.
    """

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def load_video(self, file_path: str) -> VideoFileClip:
        """
        Load a video file.

        Args:
            file_path (str): Path to the video file.

        Returns:
            VideoFileClip: Use moviepy VideoFileClip object.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Video file not found: {file_path}")
        
        self.logger.info(f"Loading video: {file_path}")
        return VideoFileClip(str(path))

    def concatenate_clips(self, clips_list: list[VideoFileClip]) -> VideoFileClip:
        """
        Concatenate multiple video clips into one.

        Args:
            clips_list (list): List of VideoFileClip objects.

        Returns:
            VideoFileClip: The concatenated clip.
        """
        self.logger.info(f"Concatenating {len(clips_list)} clips.")
        return concatenate_videoclips(clips_list, method="compose")

    def sync_video_to_audio(self, video_clip: VideoFileClip, audio_duration: float, beat_info: dict) -> VideoFileClip:
        """
        Sync video length and cuts to audio.
        This is a simplified version: it loops or cuts the video to match audio duration perfectly.
        More advanced beat-sync logic (cutting on beats) would go here.

        Args:
            video_clip (VideoFileClip): The source video.
            audio_duration (float): Duration of audio in seconds.
            beat_info (dict): Beat analysis data.

        Returns:
            VideoFileClip: Adjusted video clip.
        """
        video_duration = video_clip.duration
        self.logger.info(f"Syncing video ({video_duration}s) to audio ({audio_duration}s)")

        if video_duration < audio_duration:
            # Loop video to cover audio duration
            loops = int(np.ceil(audio_duration / video_duration))
            # Just loop it; specialized beat-sync looping is complex, doing simple loop for stability
            final_clip = video_clip.loop(duration=audio_duration)
        else:
            # Cut video to match audio
            final_clip = video_clip.subclip(0, audio_duration)
            
        return final_clip

    def adjust_clip_speed(self, clip: VideoFileClip, speed_factor: float) -> VideoFileClip:
        """
        Adjust the speed of a video clip.

        Args:
            clip (VideoFileClip): Source clip.
            speed_factor (float): Factor to multiply speed by (e.g. 2.0 = 2x speed).

        Returns:
            VideoFileClip: Retimed clip.
        """
        return clip.fx(vfx.speedx, speed_factor)

    def set_audio(self, video_clip: VideoFileClip, audio_clip) -> VideoFileClip:
        """
        Attach an audio track to the video.

        Args:
            video_clip (VideoFileClip): Source video.
            audio_clip (AudioFileClip): Source audio.

        Returns:
            VideoFileClip: Video with new audio.
        """
        return video_clip.set_audio(audio_clip)

    def mix_audio(self, video_clip: VideoFileClip, music_clip, original_volume=0.15, music_volume=1.0) -> VideoFileClip:
        """
        Mix video's original audio (reduced volume) with music track.

        Args:
            video_clip (VideoFileClip): Source video with original audio.
            music_clip: Music audio clip.
            original_volume (float): Volume multiplier for original audio (0.0-1.0).
            music_volume (float): Volume multiplier for music (0.0-1.0).

        Returns:
            VideoFileClip: Video with mixed audio.
        """
        from moviepy.editor import CompositeAudioClip

        original_audio = video_clip.audio
        if original_audio is None:
            self.logger.info("No original audio found, using music only.")
            return video_clip.set_audio(music_clip.volumex(music_volume))

        self.logger.info(f"Mixing audio: original_vol={original_volume}, music_vol={music_volume}")
        mixed = CompositeAudioClip([
            original_audio.volumex(original_volume),
            music_clip.volumex(music_volume)
        ])
        return video_clip.set_audio(mixed)

    def add_color_grading(self, video_clip: VideoFileClip, settings: dict) -> VideoFileClip:
        """
        Apply basic color grading (brightness, contrast, saturation).
        
        Args:
            video_clip (VideoFileClip): Input clip.
            settings (dict): config['color_grading']
            
        Returns:
            VideoFileClip: Graded clip.
        """
        clip = video_clip
        
        brightness = settings.get('brightness', 1.0)
        contrast = settings.get('contrast', 1.0)
        saturation = settings.get('saturation', 1.0) # Saturation requires 'color' effect usually or custom fx

        self.logger.info(f"Applying color grading: B={brightness}, C={contrast}")

        # Brightness (color multiplier)
        if brightness != 1.0:
            clip = clip.fx(vfx.colorx, brightness)
            
        # Contrast (luminosity contrast) - MoviePy built-in lum_contrast
        if contrast != 1.0:
            clip = clip.fx(vfx.lum_contrast, lum=0, contrast=contrast, contrast_thr=127)
            
        # Saturation (optimized using fl_image + vectorized numpy)
        if saturation != 1.0:
            sat = saturation  # capture for closure
            def apply_saturation(frame):
                f = frame.astype(np.float32)
                gray = np.dot(f[..., :3], [0.299, 0.587, 0.114])[..., np.newaxis]
                result = gray + sat * (f - gray)
                return np.clip(result, 0, 255).astype(np.uint8)
            clip = clip.fl_image(apply_saturation)
        
        return clip

    def crop_to_aspect_ratio(self, video_clip: VideoFileClip, ratio: float) -> VideoFileClip:
        """
        Center crop video to specific aspect ratio.
        
        Args:
            video_clip (VideoFileClip): Source video.
            ratio (float): width / height.
            
        Returns:
            VideoFileClip: Cropped video.
        """
        w, h = video_clip.size
        current_ratio = w / h
        
        if current_ratio > ratio:
            # Too wide, crop width
            new_w = int(h * ratio)
            x_center = w / 2
            x1 = x_center - new_w / 2
            x2 = x_center + new_w / 2
            return video_clip.crop(x1=x1, y1=0, x2=x2, y2=h)
        else:
            # Too tall, crop height
            new_h = int(w / ratio)
            y_center = h / 2
            y1 = y_center - new_h / 2
            y2 = y_center + new_h / 2
            return video_clip.crop(x1=0, y1=y1, x2=w, y2=y2)

    def export_video(self, video_clip: VideoFileClip, output_path: str, codec='libx264', bitrate='5000k', hw_config=None, threads=4, progress_callback=None):
        """
        Export video to file.
        
        Args:
            video_clip (VideoFileClip): Clip to export.
            output_path (str): Destination path.
            codec (str): Video codec.
            bitrate (str): Target bitrate.
            hw_config (dict): Hardware acceleration config.
            progress_callback: Optional fn(pct: float) with 0.0-1.0 render progress.
        """
        self.logger.info(f"Exporting video to {output_path}...")
        
        # Defaults
        ffmpeg_params = None
        preset = 'medium'
        final_codec = codec
        final_threads = threads if threads else 4
        
        # Apply Hardware Acceleration if enabled
        if hw_config and hw_config.get('enabled', False):
            self.logger.info("Hardware Acceleration Enabled: Using GPU")
            final_codec = hw_config.get('codec', 'h264_nvenc')
            preset = hw_config.get('preset', 'p4')
            ffmpeg_params = ['-rc', 'vbr']

        try:
            # Build logger: use a custom progress logger if callback is provided
            mp_logger = 'bar'
            if progress_callback:
                try:
                    from proglog import ProgressBarLogger
                    total_frames = int(video_clip.duration * video_clip.fps)
                    
                    class _RenderProgressLogger(ProgressBarLogger):
                        """Intercept moviepy progress bar to push % to GUI."""
                        def __init__(self, cb, total):
                            super().__init__()
                            self.cb = cb
                            self.total = max(total, 1)
                            self.last_pct = -1
                        
                        def bars_callback(self, bar, attr, value, old_attr=None):
                            if attr == 'index' and bar in ('t', 'chunk'):
                                pct = min(value / self.total, 1.0)
                                int_pct = int(pct * 100)
                                if int_pct != self.last_pct:
                                    self.last_pct = int_pct
                                    try: self.cb(pct)
                                    except: pass
                    
                    mp_logger = _RenderProgressLogger(progress_callback, total_frames)
                except ImportError:
                    mp_logger = 'bar'
            
            video_clip.write_videofile(
                str(output_path), 
                codec=final_codec, 
                bitrate=bitrate, 
                audio_codec='aac',
                threads=final_threads,
                preset=preset,
                ffmpeg_params=ffmpeg_params,
                logger=mp_logger
            )
            self.logger.info(f"Video export completed: {output_path}")
        except Exception as e:
            self.logger.error(f"Video export FAILED: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
            raise
