import copy
import json
import logging
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
import numpy as np
import PIL.Image
import scipy.signal
import scipy.signal.windows

# Monkey patch scipy.signal.hann for librosa compatibility
if not hasattr(scipy.signal, 'hann'):
    scipy.signal.hann = scipy.signal.windows.hann

# Monkey patch ANTIALIAS for newer Pillow versions
if not hasattr(PIL.Image, 'ANTIALIAS'):
    PIL.Image.ANTIALIAS = PIL.Image.LANCZOS

from moviepy.editor import AudioFileClip


from modules.beat_analyzer import BeatAnalyzer
from modules.video_processor import VideoProcessor
from modules.text_engine import TextOverlayEngine
from modules.format_converter import FormatConverter
from modules.youtube_uploader import YouTubeUploader
from modules.visualizer import AudioVisualizer
try:
    from modules.audio_transcriber_whisper import AudioTranscriber
except ImportError:
    AudioTranscriber = None

# Setup logging with UTF-8 support for special characters in filenames
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("process.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

class AutoYouTubeEditor:
    def __init__(self, config_path='config.json', preset_id=None):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.load_config(config_path)
        
        # Apply channel-specific preset if provided
        self.active_preset_id = preset_id
        if preset_id:
            self.apply_preset(preset_id)
        
        # Initialize modules
        self.video_proc = VideoProcessor()
        self.text_engine = TextOverlayEngine()
        self.fmt_converter = FormatConverter()
        self.uploader = YouTubeUploader()
        
        # Initialize Whisper lazily or on demand if configured? 
        # Better to init on demand to save VRAM if not used.
        self.transcriber = None
        
        # Create output dirs
        os.makedirs(self.config['paths']['output_dir'], exist_ok=True)
        os.makedirs(self.config['paths']['temp_dir'], exist_ok=True)

    def load_config(self, path):
        with open(path, 'r') as f:
            self.config = json.load(f)
        self.logger.info("Configuration loaded.")

    def apply_preset(self, preset_id):
        """Load a channel preset by ID and merge into current config.
        Preset file: presets/{preset_id}.json
        Falls back gracefully if preset not found or malformed.
        When preset contains 'accounts', it fully overrides config.json accounts.
        """
        presets_dir = Path(__file__).parent / "presets"
        preset_file = presets_dir / f"{preset_id}.json"
        
        if not preset_file.exists():
            self.logger.warning(f"Preset '{preset_id}' not found at {preset_file}, using defaults")
            return
        
        try:
            with open(preset_file, 'r', encoding='utf-8') as f:
                preset = json.load(f)
            self.logger.info(f"Loaded channel preset: {preset_id}")
        except (json.JSONDecodeError, OSError) as e:
            self.logger.error(f"Failed to load preset '{preset_id}': {e}, using defaults")
            return
        
        # Keep a copy of default config for font-path fallback
        default_config = copy.deepcopy(self.config)

        # Deep-merge preset into config
        # Note: arrays (like 'accounts') are replaced entirely, not merged element-by-element
        self._deep_merge(self.config, preset)

        # Post-merge safety: validate font paths & sanitize colors
        self._validate_font_paths(self.config, default_config)
        self._sanitize_all_colors(self.config)

        # Validate account credentials paths
        tool_root = Path(__file__).parent
        for acc in self.config.get('accounts', []):
            for key in ('credentials_file', 'token_file'):
                fpath = acc.get(key, '')
                if not fpath:
                    continue
                # Resolve relative paths against tool root
                resolved = Path(fpath) if os.path.isabs(fpath) else tool_root / fpath
                if not resolved.exists():
                    self.logger.warning(f"Account {key} not found: {resolved}")
                else:
                    # Store resolved absolute path for uploader
                    acc[key] = str(resolved)

        overridden_keys = list(preset.keys())
        self.logger.info(f"Preset '{preset_id}' overrode top-level keys: {overridden_keys}")

    @staticmethod
    def _deep_merge(base, override):
        """Recursively merge *override* dict into *base* dict (in-place).
        Only keys present in override are touched."""
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                AutoYouTubeEditor._deep_merge(base[key], value)
            else:
                base[key] = value

    def _validate_font_paths(self, cfg, default_cfg, _path=''):
        """Walk the config tree. For every key named 'font' whose value is
        a string that looks like a file path, verify the file exists.
        If it doesn't, fall back to the matching key in *default_cfg*."""
        if isinstance(cfg, dict):
            for key in cfg:
                current_path = f"{_path}.{key}" if _path else key
                if key == 'font' and isinstance(cfg[key], str):
                    font_path = cfg[key]
                    # Only check filesystem paths (skip bare font names like 'arial.ttf')
                    if os.sep in font_path or '/' in font_path:
                        if not os.path.exists(font_path):
                            fallback = self._get_nested(default_cfg, current_path)
                            self.logger.warning(
                                f"Font not found: {font_path} (at config key '{current_path}'). "
                                f"Falling back to default: {fallback}"
                            )
                            cfg[key] = fallback if fallback else 'arial.ttf'
                elif isinstance(cfg[key], dict):
                    default_sub = self._get_nested(default_cfg, current_path)
                    if not isinstance(default_sub, dict):
                        default_sub = {}
                    self._validate_font_paths(cfg[key], default_cfg, current_path)

    @staticmethod
    def _get_nested(d, dotted_path):
        """Retrieve a value from a nested dict using a dotted key path."""
        keys = dotted_path.split('.')
        for k in keys:
            if isinstance(d, dict) and k in d:
                d = d[k]
            else:
                return None
        return d

    def _sanitize_all_colors(self, cfg):
        """Walk the config tree and sanitize any color hex strings.
        Handles: extra whitespace, missing #, tabs, etc."""
        color_keys = {'color', 'color_end', 'stroke_color', 'highlight_color'}
        if isinstance(cfg, dict):
            for key in cfg:
                if key in color_keys and isinstance(cfg[key], str):
                    cfg[key] = self._sanitize_hex_color(cfg[key])
                elif isinstance(cfg[key], dict):
                    self._sanitize_all_colors(cfg[key])

    @staticmethod
    def _sanitize_hex_color(raw):
        """Clean a hex color string: strip whitespace/tabs, ensure single #
        prefix, validate 3- or 6-digit hex.  Falls back to 'white' on junk.
        Also passes through named CSS colors (e.g. 'white', 'black') as-is."""
        if not raw or not isinstance(raw, str):
            return raw  # empty or non-string — leave as-is
        cleaned = raw.strip().replace('\t', '')
        if not cleaned:
            return ''
        # If it contains a '#', extract the first valid hex group
        if '#' in cleaned:
            match = re.search(r'#([0-9A-Fa-f]{3,6})', cleaned)
            if match:
                return '#' + match.group(1)[:6]
            return 'white'  # had # but no valid hex digits
        # No '#' — could be a named color (white, black, yellow…) or bare hex
        if re.fullmatch(r'[0-9A-Fa-f]{3,6}', cleaned):
            return '#' + cleaned[:6]  # bare hex without #
        return cleaned  # assume named CSS color

    def _save_config_snapshot(self, out_dir, timestamp):
        """Save a copy of the merged config used for this render."""
        snapshot_path = os.path.join(out_dir, f'config_used_{timestamp}.json')
        try:
            with open(snapshot_path, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Config snapshot saved: {snapshot_path}")
        except OSError as e:
            self.logger.warning(f"Could not save config snapshot: {e}")

    def process_video(self, 
                     video_source, 
                     music_file, 
                     lyrics_file,
                     intro_file=None,
                     outro_file=None,
                     thumbnail_file=None,
                     progress_callback=None):
        
        def _progress(stage, pct):
            if progress_callback:
                try: progress_callback(stage, pct)
                except: pass
        
        start_time = datetime.now()
        self.logger.info("Starting video processing pipeline...")
        _progress("Analyzing audio...", 0.0)
        
        # 1. Analyze Audio
        try:
            # Handle music file path - if not absolute, check if it's in input/
            if not os.path.exists(music_file):
                 # Try finding in input folder if just filename given
                 potential_path = os.path.join(self.config['paths']['input_dir'], music_file)
                 if os.path.exists(potential_path):
                     music_file = potential_path
            
            beat_analyzer = BeatAnalyzer(music_file)
            beat_info = beat_analyzer.get_tempo_profile()
            self.logger.info(f"BPM Detected: {beat_info['bpm']}")
        except Exception as e:
            self.logger.error(f"Audio analysis failed: {e}")
            raise

        # 2. Process Video
        # Determine inputs
        clips_list = []
        
        # Check if video_source is a directory or a pattern, or a single file
        if os.path.isdir(video_source):
            # It's a directory, scan for videos
            self.logger.info(f"Scanning directory {video_source} for video files...")
            valid_exts = ('.mp4', '.mov', '.avi', '.mkv')
            for f in sorted(os.listdir(video_source)):
                if f.lower().endswith(valid_exts):
                    # Avoid picking intro/outro/output if they are in same dir
                    if f in ['intro.mp4', 'outro.mp4'] or f.startswith('output_'):
                        continue
                    clips_list.append(os.path.join(video_source, f))
        elif os.path.exists(video_source):
             clips_list.append(video_source)
        else:
             # Try assuming it acts as a folder path if file not found, or user passed "input"
             # If exact file not found, let's look in input dir for *any* mp4s
             default_input = self.config['paths']['input_dir']
             self.logger.info(f"Video source '{video_source}' not found as file. Scanning default input dir '{default_input}'...")
             if os.path.exists(default_input):
                 valid_exts = ('.mp4', '.mov', '.avi', '.mkv')
                 for f in sorted(os.listdir(default_input)):
                    if f.lower().endswith(valid_exts):
                        if f in ['intro.mp4', 'outro.mp4'] or f.startswith('output_'):
                            continue
                        clips_list.append(os.path.join(default_input, f))

        if not clips_list:
             raise FileNotFoundError(f"No video files found in source: {video_source}")

        # Video Loop Mode: only use first N clips for faster rendering
        loop_cfg = self.config.get('video_loop', {})
        if loop_cfg.get('enabled', False) and len(clips_list) > 1:
            max_clips = loop_cfg.get('max_clips', 1)
            clips_list = clips_list[:max_clips]
            self.logger.info(f"Loop mode ON: using {len(clips_list)} clip(s), will loop to match audio duration")

        self.logger.info(f"Processing {len(clips_list)} video clip(s).")
        
        # Initialize resources (set to None for cleanup safety)
        loaded_clips = []
        main_video = None
        audio = None
        master_clip = None
        
        try:
            # =============================================================
            # STAGE 1: BUILD MASTER CLIP
            # Load → Concat → Sync Audio → Mix Audio → Color Grade → Intro/Outro
            # NO text overlay or waveform here — those are per-variant.
            # =============================================================
            self.logger.info("=== STAGE 1: Building Master Clip ===")
            _progress("Loading clips...", 0.05)
            
            # Load all clips
            loaded_clips = [self.video_proc.load_video(f) for f in clips_list]
            
            # Concatenate source clips into one main track
            if len(loaded_clips) > 1:
                main_video = self.video_proc.concatenate_clips(loaded_clips)
            else:
                main_video = loaded_clips[0]
    
            audio = AudioFileClip(music_file)
            
            # Sync video to audio duration
            synced_video = self.video_proc.sync_video_to_audio(main_video, audio.duration, beat_info)
            
            # Set Audio — with optional mixing of original video audio
            audio_mix_cfg = self.config.get('video_settings', {}).get('audio_mix', {})
            if audio_mix_cfg.get('keep_original_audio', False):
                orig_vol = audio_mix_cfg.get('original_volume', 0.15)
                music_vol = audio_mix_cfg.get('music_volume', 1.0)
                self.logger.info(f"Mixing audio: original_vol={orig_vol}, music_vol={music_vol}")
                synced_video = self.video_proc.mix_audio(synced_video, audio, orig_vol, music_vol)
            else:
                synced_video = self.video_proc.set_audio(synced_video, audio)
            
            # Color Grading
            synced_video = self.video_proc.add_color_grading(synced_video, self.config.get('color_grading', {}))
            
            # Intro/Outro concatenation
            final_clips_chain = []
            if intro_file and os.path.exists(intro_file):
                final_clips_chain.append(self.video_proc.load_video(intro_file))
            
            final_clips_chain.append(synced_video)
            
            if outro_file and os.path.exists(outro_file):
                final_clips_chain.append(self.video_proc.load_video(outro_file))
                
            master_clip = self.video_proc.concatenate_clips(final_clips_chain) if len(final_clips_chain) > 1 else synced_video
            
            self.logger.info(f"Master clip ready: {master_clip.duration:.1f}s, {master_clip.size}")
            _progress("Master clip ready", 0.15)
            
            # --- Shared resources for both branches ---
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_dir = self.config['paths']['output_dir']
            hw_cfg = self.config.get('video_settings', {}).get('hardware_acceleration', {})
            render_threads = self.config.get('video_settings', {}).get('threads', 4)
            
            # Parse lyrics (shared by both branches)
            lyrics_data = []
            if lyrics_file and os.path.exists(lyrics_file):
                raw_lyrics = self.text_engine.parse_lyrics(lyrics_file)
                lyrics_data = self.text_engine.sync_lyrics_to_beats(raw_lyrics, beat_info['beat_times'])
            elif self.config.get('auto_lyric_recognition', False):
                self.logger.info("Auto-Recognizing Lyrics...")
                if not self.transcriber:
                    if AudioTranscriber:
                        whisper_cfg = self.config.get('whisper', {})
                        w_model = whisper_cfg.get('model_size', 'base')
                        w_lang = whisper_cfg.get('language', 'auto')
                        self.transcriber = AudioTranscriber(model_size=w_model, language=w_lang)
                    else:
                        self.logger.error("AudioTranscriber module not found (openai-whisper missing?)")
                
                if self.transcriber:
                    try:
                        raw_lyrics = self.transcriber.transcribe(music_file)
                        lyrics_data = self.text_engine.sync_lyrics_to_beats(raw_lyrics, beat_info['beat_times'])
                    except Exception as e:
                        self.logger.error(f"Auto Lyric Recognition failed: {e}")

            layout_cfg = self.config.get('layout_settings', {})
            
            # =============================================================
            # STAGE 2: YOUTUBE BRANCH (16:9)
            # master_clip → format → text overlay → waveform → export
            # =============================================================
            self.logger.info("=== STAGE 2: YouTube Branch (16:9) ===")
            _progress("YouTube: Formatting...", 0.20)
            yt_video_base = self.fmt_converter.create_youtube_version(master_clip)
            yt_layout = layout_cfg.get('youtube', {})
            
            # 1. Text Overlay
            yt_final = yt_video_base
            if lyrics_data:
                for i, lyric in enumerate(lyrics_data[:3]):
                    self.logger.info(f"Lyric #{i+1}: start={lyric.get('start'):.2f}s, end={lyric.get('end'):.2f}s, text='{lyric.get('text', '')[:30]}...'")
                
                yt_txt_cfg = self.config['text_overlay'].copy()
                if 'lyrics' in yt_layout:
                    lyric_cfg = yt_layout['lyrics']
                    yt_txt_cfg['fontsize'] = lyric_cfg.get('fontsize', yt_txt_cfg.get('fontsize', 60))
                    if 'font' in lyric_cfg: yt_txt_cfg['font'] = lyric_cfg['font']
                    
                    # Sanitize color
                    raw_color = lyric_cfg.get('color', 'white')
                    if isinstance(raw_color, str):
                        raw_color = raw_color.replace('\t', '').replace(' ', '').split('#')[1] if '#' in raw_color else raw_color
                        raw_color = '#' + raw_color[:6] if raw_color else 'white'
                    yt_txt_cfg['color'] = raw_color
                    self.logger.info(f"YouTube lyrics color: {raw_color}")
                    
                    if 'color_end' in lyric_cfg: 
                        raw_end = lyric_cfg['color_end']
                        if isinstance(raw_end, str) and raw_end:
                            raw_end = raw_end.replace('\t', '').replace(' ', '').split('#')[1] if '#' in raw_end else raw_end
                            raw_end = '#' + raw_end[:6] if raw_end else ''
                        yt_txt_cfg['color_end'] = raw_end
                    
                    yt_txt_cfg['box_width'] = lyric_cfg.get('box_width', 0.9)
                    yt_txt_cfg['box_height'] = lyric_cfg.get('box_height', 0.2)
                    yt_txt_cfg['font_scale'] = lyric_cfg.get('font_scale', 1.0)
                    
                    y_pct = lyric_cfg.get('y_percent', 0.9)
                    x_pct = lyric_cfg.get('x_percent', 0.5)
                    x_pos = int(yt_video_base.w * x_pct)
                    y_pos = int(yt_video_base.h * y_pct)
                    yt_txt_cfg['position'] = (x_pos, y_pos)
                
                text_clips = self.text_engine.create_text_clips(lyrics_data, yt_txt_cfg, yt_video_base.size)
                yt_final = self.text_engine.apply_text_to_video(yt_video_base, text_clips)

            # 2. Waveform Overlay
            yt_wave_cfg = yt_layout.get('waveform', {})
            self.logger.info(f"YouTube waveform enabled: {yt_wave_cfg.get('enabled', False)}")
            if yt_wave_cfg.get('enabled', False):
                try:
                    self.logger.info("Generating YouTube Visualizer...")
                    viz = AudioVisualizer(music_file)
                    w_h = yt_wave_cfg.get('height', 150)
                    
                    # Sanitize color
                    raw_color = yt_wave_cfg.get('color', 'white')
                    if isinstance(raw_color, str):
                        raw_color = raw_color.replace('\t', '').replace(' ', '')
                        if '#' in raw_color:
                            parts = raw_color.split('#')
                            for p in parts:
                                if p and len(p) >= 6:
                                    raw_color = '#' + p[:6]
                                    break
                    w_color = raw_color if raw_color else 'white'
                    if isinstance(raw_color, list): w_color = tuple(raw_color)
                    self.logger.info(f"YouTube waveform color: {w_color}")

                    style = yt_wave_cfg.get('style', 'Waveform')
                    if style == 'Spectrum':
                        self.logger.info(f"Creating Spectrum clip: duration={yt_final.duration}, size=({yt_final.w}, {w_h})")
                        
                        raw_color_end = yt_wave_cfg.get('color_end', '')
                        if isinstance(raw_color_end, str) and raw_color_end:
                            raw_color_end = raw_color_end.replace('\t', '').replace(' ', '')
                            if '#' in raw_color_end:
                                parts = raw_color_end.split('#')
                                for p in parts:
                                    if p and len(p) >= 6:
                                        raw_color_end = '#' + p[:6]
                                        break
                        w_color_end = raw_color_end if raw_color_end else None
                        self.logger.info(f"Waveform color_end: {w_color_end}")
                        
                        wave_clip = viz.create_spectrum_clip(
                            duration=yt_final.duration,
                            size=(yt_final.w, w_h),
                            color=w_color,
                            color_end=w_color_end,
                            amplitude_scale=yt_wave_cfg.get('amplitude', 1.0)
                        )
                    else:
                        self.logger.info(f"Creating Waveform clip: duration={yt_final.duration}, size=({yt_final.w}, {w_h})")
                        wave_clip = viz.create_waveform_clip(
                            duration=yt_final.duration,
                            size=(yt_final.w, w_h),
                            color=w_color,
                            color_end=yt_wave_cfg.get('color_end'),
                            amplitude_scale=yt_wave_cfg.get('amplitude', 1.0)
                        )
                    
                    wy_pct = yt_wave_cfg.get('y_percent', 0.8)
                    wx_pct = yt_wave_cfg.get('x_percent', 0.5)
                    wx_pos = int(yt_final.w * wx_pct - yt_final.w / 2)
                    wy_pos = int(yt_final.h * wy_pct - w_h / 2)
                    w_pos = (wx_pos, wy_pos)
                    self.logger.info(f"Waveform position: {w_pos}")
                    
                    from moviepy.editor import CompositeVideoClip
                    yt_final = CompositeVideoClip([yt_final, wave_clip.set_position(w_pos)], 
                                                   size=yt_final.size, bg_color=None)
                    self.logger.info("Waveform successfully composited onto YouTube video")
                except Exception as e:
                    self.logger.error(f"YouTube Visualizer Error: {e}")
                    import traceback
                    self.logger.error(traceback.format_exc())

            yt_path = os.path.join(out_dir, f"output_youtube_{timestamp}.mp4")
            _progress("YouTube: Rendering...", 0.35)
            self.video_proc.export_video(yt_final, yt_path, 
                                       bitrate=self.config['video_settings']['bitrate'],
                                       hw_config=hw_cfg,
                                       threads=render_threads,
                                       progress_callback=lambda pct: _progress(f"YouTube: Rendering {pct:.0%}", 0.35 + pct * 0.35))
            
            # --- Cleanup YouTube branch to free RAM before Shorts ---
            self.logger.info("Cleaning up YouTube branch clips to free RAM...")
            try:
                yt_final.close()
                yt_video_base.close()
            except Exception:
                pass
            
            # =============================================================
            # STAGE 3: SHORTS BRANCH (9:16)
            # master_clip → format → text overlay → waveform → export
            # =============================================================
            self.logger.info("=== STAGE 3: Shorts Branch (9:16) ===")
            _progress("Shorts: Formatting...", 0.72)
            shorts_cfg = self.config.get('shorts_settings', {})
            shorts_layout = layout_cfg.get('shorts', {})
            
            mode = shorts_cfg.get('mode', 'pad')
            pad_color = tuple(shorts_cfg.get('pad_color', [0,0,0]))
            
            shorts_video_base = self.fmt_converter.create_shorts_version(master_clip, mode=mode, log_padding_color=pad_color)
            
            # 1. Text Overlay
            shorts_final = shorts_video_base
            if lyrics_data and shorts_cfg.get('text_overlay_enabled', True):
                s_txt_cfg = shorts_cfg.get('text_overlay', self.config['text_overlay']).copy()
                
                if 'lyrics' in shorts_layout:
                    lyric_cfg = shorts_layout['lyrics']
                    s_txt_cfg['fontsize'] = lyric_cfg.get('fontsize', s_txt_cfg.get('fontsize', 50))
                    if 'font' in lyric_cfg: s_txt_cfg['font'] = lyric_cfg['font']
                    if 'color' in lyric_cfg: s_txt_cfg['color'] = lyric_cfg['color']
                    if 'color_end' in lyric_cfg: s_txt_cfg['color_end'] = lyric_cfg['color_end']
                    
                    s_txt_cfg['box_width'] = lyric_cfg.get('box_width', 0.9)
                    s_txt_cfg['box_height'] = lyric_cfg.get('box_height', 0.2)
                    s_txt_cfg['font_scale'] = lyric_cfg.get('font_scale', 1.0)
                    
                    y_pct = lyric_cfg.get('y_percent', 0.85)
                    x_pct = lyric_cfg.get('x_percent', 0.5)
                    x_pos = int(shorts_video_base.w * x_pct)
                    y_pos = int(shorts_video_base.h * y_pct)
                    s_txt_cfg['position'] = (x_pos, y_pos)

                text_clips_s = self.text_engine.create_text_clips(lyrics_data, s_txt_cfg, shorts_video_base.size)
                shorts_final = self.text_engine.apply_text_to_video(shorts_video_base, text_clips_s)

            # 2. Waveform Overlay
            s_wave_cfg = shorts_layout.get('waveform', {})
            if s_wave_cfg.get('enabled', False):
                self.logger.info("Generating Shorts Visualizer...")
                try:
                    viz = AudioVisualizer(music_file)
                    w_h = s_wave_cfg.get('height', 150)
                    
                    raw_color = s_wave_cfg.get('color', 'white')
                    w_color = raw_color
                    if isinstance(raw_color, list): w_color = tuple(raw_color)

                    style = s_wave_cfg.get('style', 'Waveform')
                    if style == 'Spectrum':
                        wave_clip = viz.create_spectrum_clip(
                            duration=shorts_final.duration,
                            size=(shorts_final.w, w_h),
                            color=w_color,
                            color_end=s_wave_cfg.get('color_end'),
                            amplitude_scale=s_wave_cfg.get('amplitude', 1.0)
                        )
                    else:
                        wave_clip = viz.create_waveform_clip(
                            duration=shorts_final.duration,
                            size=(shorts_final.w, w_h),
                            color=w_color,
                            color_end=s_wave_cfg.get('color_end'),
                            amplitude_scale=s_wave_cfg.get('amplitude', 1.0)
                        )
                    
                    wy_pct = s_wave_cfg.get('y_percent', 0.75)
                    wx_pct = s_wave_cfg.get('x_percent', 0.5)
                    wx_pos = int(shorts_final.w * wx_pct) - (shorts_final.w // 2)
                    wave_pos = (wx_pos, shorts_final.h * wy_pct)
                    
                    from moviepy.editor import CompositeVideoClip
                    shorts_final = CompositeVideoClip([shorts_final, wave_clip.set_position(wave_pos)])
                    
                except Exception as e:
                    self.logger.error(f"Shorts Visualizer Error: {e}")

            shorts_path = os.path.join(out_dir, f"output_shorts_{timestamp}.mp4")
            _progress("Shorts: Rendering...", 0.75)
            self.video_proc.export_video(shorts_final, shorts_path, 
                                       bitrate=self.config['video_settings']['bitrate'],
                                       hw_config=hw_cfg,
                                       threads=render_threads,
                                       progress_callback=lambda pct: _progress(f"Shorts: Rendering {pct:.0%}", 0.75 + pct * 0.20))
            
            # --- Cleanup Shorts branch ---
            self.logger.info("Cleaning up Shorts branch clips...")
            try:
                shorts_final.close()
                shorts_video_base.close()
            except Exception:
                pass
            
            # Save process log
            log_data = {
                'timestamp': timestamp,
                'duration': (datetime.now() - start_time).seconds,
                'bpm': beat_info['bpm'],
                'preset': self.active_preset_id,
                'files': {
                    'youtube': yt_path,
                    'shorts': shorts_path
                }
            }
            with open(os.path.join(out_dir, 'process_log.json'), 'w') as f:
                json.dump(log_data, f, indent=2)

            # Save a copy of the merged config used for this render
            self._save_config_snapshot(out_dir, timestamp)
            
            _progress("Done!", 1.0)
            return yt_path, shorts_path
            
        finally:
            # Final cleanup of master resources
            self.logger.info("Cleaning up master resources...")
            if audio:
                audio.close()
            for clip in loaded_clips:
                try:
                    clip.close()
                except Exception:
                    pass
            if master_clip:
                try:
                    master_clip.close()
                except Exception:
                    pass

    def run_full_pipeline(self, **kwargs):
        """Run processing and upload."""
        yt_path, shorts_path = self.process_video(**kwargs)
        
        # Prepare Metadata
        now_str = datetime.now().strftime("%Y-%m-%d")
        
        # Simple metadata template filling
        meta = self.config['accounts'][0].copy() # Default to first account for metadata template
        meta['title'] = meta['title'].format(date=now_str)
        meta['privacy_status'] = meta['privacy_status'] # Ensure this is passed
        
        # Upload
        self.uploader.upload_to_multiple_accounts(
            yt_path, 
            meta, 
            self.config['accounts']
        )
        
        # TODO: Shorts specific metadata/upload if needed separately?
        if kwargs.get('upload_shorts', False):
             meta_shorts = meta.copy()
             meta_shorts['title'] = meta_shorts['title'] + " #Shorts"
             self.uploader.upload_to_multiple_accounts(
                shorts_path, 
                meta_shorts, 
                self.config['accounts']
            )

if __name__ == "__main__":
    # Example Usage CLI
    import argparse
    import sys
    parser = argparse.ArgumentParser(description="AutoYouTubeEditor CLI")
    parser.add_argument('--video', required=False, default="input", help="Input video file or directory")
    parser.add_argument('--music', '--audio', required=False, help="Input music file", dest='music')
    parser.add_argument('--lyrics', help="Input lyrics JSON")
    parser.add_argument('--intro', help="Intro video")
    parser.add_argument('--outro', help="Outro video")
    parser.add_argument('--thumb', help="Thumbnail image")
    parser.add_argument('--preset', help="Channel preset ID (e.g. riot-track-lab)")
    parser.add_argument('--upload-only', help="Upload existing video file", type=str)
    parser.add_argument('--shorts', action='store_true', help="Is this a shorts video?")
    
    args = parser.parse_args()
    
    editor = AutoYouTubeEditor()
    
    # Apply channel preset if specified
    if args.preset:
        editor.apply_preset(args.preset)
    
    if args.upload_only:
        print(f"Starting Upload Only for: {args.upload_only}")
        # Prepare Metadata
        now_str = datetime.now().strftime("%Y-%m-%d")
        meta = editor.config['accounts'][0].copy()
        meta['title'] = meta['title'].format(date=now_str)
        if args.shorts:
            meta['title'] += " #Shorts"
            
        editor.uploader.upload_to_multiple_accounts(
            args.upload_only, 
            meta, 
            editor.config['accounts']
        )
        print("Upload Complete.")
    else:
        if not args.music:
            print("Error: --music is required for full processing.")
            sys.exit(1)
        editor.process_video(
            video_source=args.video,
            music_file=args.music,
            lyrics_file=args.lyrics,
            intro_file=args.intro,
            outro_file=args.outro,
            thumbnail_file=args.thumb
        )
        print("Processing Complete.")
