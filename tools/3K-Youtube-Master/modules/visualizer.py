import numpy as np
import librosa
from moviepy.editor import VideoClip
from PIL import Image, ImageDraw, ImageFilter, ImageColor

class AudioVisualizer:
    def __init__(self, audio_path, sample_rate=22050):
        """
        Initialize with audio file.
        """
        self.audio_path = audio_path
        self.sr = sample_rate
        # Load audio efficiently (mono)
        self.y, _ = librosa.load(audio_path, sr=self.sr, mono=True)
        
    def create_waveform_clip(self, duration, size=(1080, 200), color=(255, 255, 255), color_end=None, thickness=2, amplitude_scale=1.0):
        """
        Create a dynamic waveform video clip.
        
        Args:
            duration (float): Length of clip.
            size (tuple): Width, Height of the visualization area.
            color (tuple): RGB color of the wave.
            thickness (int): Line thickness.
            
        Returns:
            VideoClip: Transparent video clip with waveform.
        """
        w, h = size
        
        # Ensure color is tuple
        if isinstance(color, str):
            try: color = ImageColor.getrgb(color)
            except: color = (255, 255, 255) # Fallback
        
        # Pre-normalization for better visuals
        # Normalize audio to -1..1 range if not already, then scale to height
        max_val = np.max(np.abs(self.y))
        if max_val == 0: max_val = 1
        norm_y = self.y / max_val
        
        # Speed optimization: Extract window size based on frame rate (approx 30fps)
        # We want to show a window of ~0.1s or 0.2s of audio per frame to start
        window_duration = 0.15 
        window_samples = int(window_duration * self.sr)
        
        # Pre-calculate Gradient if needed
        gradient_img = None
        if color_end:
            gradient_img = self._create_gradient(size, color, color_end)
        
        def make_frame(t):
            # 1. Create transparent image
            img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            
            # 2. Get samples at time t
            # We treat t as the center or start of the window? Center is usually better for 'current' feel
            center_idx = int(t * self.sr)
            start_idx = center_idx - (window_samples // 2)
            end_idx = center_idx + (window_samples // 2)
            
            # Boundary checks
            pad_left = 0
            pad_right = 0
            
            if start_idx < 0:
                pad_left = abs(start_idx)
                start_idx = 0
            
            if end_idx > len(norm_y):
                pad_right = end_idx - len(norm_y)
                end_idx = len(norm_y)
                
            chunk = norm_y[start_idx:end_idx]
            
            # If padding needed (start/end of song)
            if pad_left > 0:
                chunk = np.pad(chunk, (pad_left, 0), 'constant')
            if pad_right > 0:
                chunk = np.pad(chunk, (0, pad_right), 'constant')
                
            # 3. Draw Waveform
            # We map samples (len=window_samples) to Width (w)
            # x coordinates: 0 to w
            # y coordinates: h/2 - sample * h/2
            
            # Resample chunk to width pixels to avoid drawing thousands of points per frame
            # Simple decimation or interpolation.
            # Decimation is faster.
            step = max(1, len(chunk) // w)
            reduced_chunk = chunk[::step]
            
            # Adjust to match width exactly if rounding errors
            points = []
            mid_h = h / 2
            scale_h = (h / 2 * 0.9) * amplitude_scale
            
            for i, samp in enumerate(reduced_chunk):
                x = (i / len(reduced_chunk)) * w
                y = mid_h - (samp * scale_h)
                points.append((x, y))
                
            if len(points) > 1:
                if gradient_img:
                     # Draw WHITE on transparent mask
                    mask = Image.new('L', (w, h), 0)
                    draw_mask = ImageDraw.Draw(mask)
                    draw_mask.line(points, fill=255, width=thickness)
                    
                    # Composite: Paste gradient using mask
                    # Create blank RGBA
                    res = Image.new('RGBA', (w, h), (0,0,0,0))
                    res.paste(gradient_img, (0,0), mask=mask)
                    img = res
                else:
                    draw.line(points, fill=color + (255,), width=thickness) # Add Alpha 255
            
            # Convert RGBA to RGB + use alpha as mask
            img_array = np.array(img)
            rgb = img_array[:, :, :3]
            alpha = img_array[:, :, 3] / 255.0  # Normalize to 0-1
            return rgb, alpha

        def make_frame_rgb(t):
            result = make_frame(t)
            return result[0]
        
        def make_frame_mask(t):
            result = make_frame(t)
            return result[1]

        clip = VideoClip(make_frame_rgb, duration=duration)
        mask_clip = VideoClip(make_frame_mask, duration=duration, ismask=True)
        clip = clip.set_mask(mask_clip)
        return clip

    def _create_gradient(self, size, c1, c2):
        from PIL import ImageDraw
        base = Image.new('RGBA', size, (0,0,0,0))
        top = Image.new('RGBA', size, c1)
        bottom = Image.new('RGBA', size, c2)
        
        # Linear Gradient Mask (Vertical)
        mask = Image.new('L', size)
        d = ImageDraw.Draw(mask)
        for y in range(size[1]):
            val = int(255 * (y / size[1]))
            d.line([(0, y), (size[0], y)], fill=val)
            
        return Image.composite(bottom, top, mask)

    def create_spectrum_clip(self, duration, size=(1080, 200), color=(255, 255, 255), color_end=None, n_bars=30, amplitude_scale=1.0):
        """
        Create a frequency spectrum (bar chart) visualization.
        """
        w, h = size
        
        # Ensure color is tuple
        if isinstance(color, str):
            try: color = ImageColor.getrgb(color)
            except: color = (255, 255, 255)
            
        # Compute FFT
        # We need a frame-wise spectrogram
        # Hop length determines frame rate. video fps=30 -> hop ~ sr/30
        fps = 30
        hop_length = int(self.sr / fps)
        
        # STFT
        D = librosa.stft(self.y, n_fft=2048, hop_length=hop_length)
        S_db = librosa.amplitude_to_db(np.abs(D), ref=np.max)
        
        # S_db shape: (freq_bins, frames)
        # We need to map freq_bins to n_bars
        # Usually we focus on lower frequencies for visual impact (0-5kHz)
        
        # Rescale S_db from [-80, 0] to [0, 1] approximately
        norm_S = (S_db + 80) / 80
        norm_S[norm_S < 0] = 0
        
        gradient_img = None
        if color_end:
            gradient_img = self._create_gradient(size, color, color_end)
        
        def make_frame(t):
            img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            
            # Find column index for time t
            frame_idx = int(t * fps)
            if frame_idx >= norm_S.shape[1]:
                frame_idx = norm_S.shape[1] - 1
            if frame_idx < 0: frame_idx = 0
            
            col = norm_S[:, frame_idx]
            
            # Reduce frequency bins to n_bars
            # Simple approach: Average chunks
            # We focus on the bottom half of frequencies (audio usually mostly < 11kHz)
            effective_len = len(col) // 2
            chunk_size = effective_len // n_bars
            
            bar_vals = []
            for i in range(n_bars):
                start = i * chunk_size
                end = start + chunk_size
                val = np.mean(col[start:end])
                bar_vals.append(val)
                
            # Draw bars
            # Spacing
            gap = max(1, w * 0.05)
            bar_w = (w - (gap * (n_bars + 1))) / n_bars
            if bar_w < 1: bar_w = 1  # Minimum bar width
            
            ctr_x = gap
            for val in bar_vals:
                # Height mapping
                # val is 0..1 typically, sometimes slightly >1
                bar_h = val * h * 1.5 * amplitude_scale # boost height
                if bar_h > h: bar_h = h
                if bar_h < 1: bar_h = 1  # Minimum height
                
                # Bottom aligned
                x1 = int(ctr_x)
                x2 = int(ctr_x + bar_w)
                y1 = int(h - bar_h)
                y2 = int(h)
                
                # Ensure valid rectangle
                if x2 <= x1: x2 = x1 + 1
                if y2 <= y1: y2 = y1 + 1
                
                # Color with alpha
                if gradient_img:
                     # We must draw all bars to a mask first, then composite ONCE at end of frame
                     # So we defer drawing loops? Or just draw to a single mask instance
                     # Re-structure loop: We need one mask for the whole frame
                     pass 
                else:
                     draw.rectangle([x1, y1, x2, y2], fill=color + (255,))
                
                ctr_x += bar_w + gap
            
            # Gradient Apply (if enabled) in one go
            if gradient_img:
                # 1. Create Mask
                mask = Image.new('L', (w, h), 0)
                d_mask = ImageDraw.Draw(mask)
                
                # Re-run loop to draw clean bars on mask (Logic dup, optimization opportunity later)
                # Quick fix: Copy logic
                cx = gap
                for val in bar_vals:
                    bh = val * h * 1.5
                    if bh > h: bh = h
                    if bh < 0: bh = 0
                    draw_rect = [cx, h - bh, cx + bar_w, h]
                    d_mask.rectangle(draw_rect, fill=255)
                    cx += bar_w + gap
                    
                res = Image.new('RGBA', (w, h), (0,0,0,0))
                res.paste(gradient_img, (0,0), mask=mask)
                img = res
                
            # Convert RGBA to RGB + use alpha channel as mask for MoviePy
            img_array = np.array(img)
            rgb = img_array[:, :, :3]
            alpha = img_array[:, :, 3] / 255.0  # Normalize to 0-1
            return rgb, alpha

        def make_frame_rgb(t):
            result = make_frame(t)
            return result[0]
        
        def make_frame_mask(t):
            result = make_frame(t)
            return result[1]

        clip = VideoClip(make_frame_rgb, duration=duration)
        mask_clip = VideoClip(make_frame_mask, duration=duration, ismask=True)
        clip = clip.set_mask(mask_clip)
        return clip
