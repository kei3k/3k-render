import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import os
import subprocess
import threading
import sys
from PIL import Image, ImageTk, ImageDraw, ImageFont, ImageEnhance
try:
    from moviepy.editor import VideoFileClip
except ImportError:
    pass 

import textwrap
from pathlib import Path
CONFIG_PATH = 'config.json'
PRESETS_PATH = 'presets.json'

class AutoEditLauncher:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Auto-Edit Tool - Launcher")
        self.root.geometry("900x900") # Increased size for layout editor
        
        # Load Config
        self.config = self.load_config()
        self.presets = self.load_presets()
        
        # Variables
        self.video_path = tk.StringVar(value=self.config.get('paths', {}).get('input_dir', 'input/'))
        self.music_path = tk.StringVar()
        self.lyrics_path = tk.StringVar()
        
        self.use_auto_lyrics = tk.BooleanVar(value=self.config.get('auto_lyric_recognition', False))
        self.use_auto_lyrics = tk.BooleanVar(value=self.config.get('auto_lyric_recognition', False))
        
        # Check if opened in save-only mode
        self.save_only = "--save-only" in sys.argv
        
        self.shorts_mode = tk.StringVar(value=self.config.get('shorts_settings', {}).get('mode', 'blur'))
        self.gpu_enabled = tk.BooleanVar(value=self.config.get('video_settings', {}).get('hardware_acceleration', {}).get('enabled', False))
        
        # Color Grading Variables
        cg = self.config.get('color_grading', {})
        self.brightness = tk.DoubleVar(value=cg.get('brightness', 1.0))
        self.contrast = tk.DoubleVar(value=cg.get('contrast', 1.0))
        self.saturation = tk.DoubleVar(value=cg.get('saturation', 1.0))
        self.render_threads = tk.IntVar(value=self.config.get('video_settings', {}).get('threads', 4))
        
        # Color Presets
        self.color_presets = {
            "Natural": {"brightness": 1.0, "contrast": 1.0, "saturation": 1.0},
            "Cinematic": {"brightness": 0.95, "contrast": 1.2, "saturation": 0.9},
            "Vibrant": {"brightness": 1.05, "contrast": 1.1, "saturation": 1.4},
            "Anime": {"brightness": 1.1, "contrast": 1.3, "saturation": 1.5},
            "Vintage": {"brightness": 0.9, "contrast": 1.1, "saturation": 0.7},
            "Dark/Moody": {"brightness": 0.85, "contrast": 1.25, "saturation": 0.85},
            "Bright/Clean": {"brightness": 1.15, "contrast": 1.0, "saturation": 1.1}
        }
        
        # Cache for video preview bg
        self.cached_bg_image = None
        self.cached_video_path = None
        
        self.video_path.trace("w", self.trigger_bg_update)

        self._build_ui()
        
    def load_config(self):
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, 'r') as f:
                return json.load(f)
        return {}
    
    def load_presets(self):
        if os.path.exists(PRESETS_PATH):
            with open(PRESETS_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def save_presets(self):
        with open(PRESETS_PATH, 'w', encoding='utf-8') as f:
            json.dump(self.presets, f, indent=2, ensure_ascii=False)
    
    def save_current_as_preset(self):
        from tkinter import simpledialog
        name = simpledialog.askstring("Save Preset", "Enter preset name:")
        if name:
            # Save current layout settings as preset
            self.save_config()  # First save current config
            self.presets[name] = {
                'layout_settings': self.config.get('layout_settings', {}),
                'color_grading': self.config.get('color_grading', {})
            }
            self.save_presets()
            self._update_preset_menu()
            messagebox.showinfo("Saved", f"Preset '{name}' saved!")

    def save_as_channel_preset(self):
        """Export current UI settings as a channel-specific preset file.
        Saves to presets/{channel_id}.json with full render parameters."""
        from tkinter import simpledialog
        channel_id = simpledialog.askstring("Channel Preset",
            "Enter channel ID (e.g. riot-track-lab):")
        if not channel_id:
            return
        
        # Sanitize channel_id
        channel_id = channel_id.strip().lower().replace(' ', '-')
        if not channel_id:
            return
        
        # Ensure latest values are captured from UI
        self.save_config()
        
        layout = self.config.get('layout_settings', {})
        cg = self.config.get('color_grading', {})
        
        # Extract summary fields from YouTube tab (primary mode)
        yt_lyrics = layout.get('youtube', {}).get('lyrics', {})
        yt_wave = layout.get('youtube', {}).get('waveform', {})
        
        # Validate font path
        font_path = yt_lyrics.get('font', 'arial.ttf')
        if font_path and not os.path.exists(font_path):
            font_path = 'arial.ttf'
        
        preset_data = {
            'accounts': self.config.get('accounts', []),
            'lyrics_position': {
                'x_percent': yt_lyrics.get('x_percent', 0.5),
                'y_percent': yt_lyrics.get('y_percent', 0.9)
            },
            'waveform_style': yt_wave.get('style', 'Spectrum'),
            'color_theme': {
                'primary': yt_lyrics.get('color', '#CCFF00'),
                'gradient_end': yt_lyrics.get('color_end', '#FF5722')
            },
            'font_path': font_path,
            'layout_settings': layout,
            'color_grading': cg
        }
        
        # Save to presets/ folder
        presets_dir = Path(__file__).parent / "presets"
        try:
            presets_dir.mkdir(exist_ok=True)
            preset_file = presets_dir / f"{channel_id}.json"
            
            with open(preset_file, 'w', encoding='utf-8') as f:
                json.dump(preset_data, f, indent=2, ensure_ascii=False)
            
            messagebox.showinfo("Saved",
                f"Channel preset saved!\n\n"
                f"File: {preset_file}\n\n"
                f"Use --preset {channel_id} to apply.")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save channel preset: {e}")
    
    def load_preset(self, name):
        if name in self.presets:
            preset = self.presets[name]
            # Apply preset to config
            self.config['layout_settings'] = preset.get('layout_settings', {})
            self.config['color_grading'] = preset.get('color_grading', {})
            self.save_config()
            # Reload UI values
            cg = self.config.get('color_grading', {})
            self.brightness.set(cg.get('brightness', 1.0))
            self.contrast.set(cg.get('contrast', 1.0))
            self.saturation.set(cg.get('saturation', 1.0))
            # Reload tabs
            self._reload_tab_values(self.tab_shorts, 'shorts')
            self._reload_tab_values(self.tab_yt, 'youtube')
            self.update_preview_canvas()
            messagebox.showinfo("Loaded", f"Preset '{name}' loaded!")
    
    def _reload_tab_values(self, tab, mode):
        cfg = self.config.get('layout_settings', {}).get(mode, {})
        wv = cfg.get('waveform', {})
        lv = cfg.get('lyrics', {})
        tab.vars['wave_style'].set(wv.get('style', 'None'))
        tab.vars['wave_color'].set(wv.get('color', 'white'))
        tab.vars['wave_color_end'].set(wv.get('color_end', ''))
        tab.vars['wave_y'].set(wv.get('y_percent', 0.8))
        tab.vars['wave_x'].set(wv.get('x_percent', 0.5))
        tab.vars['wave_h'].set(wv.get('height', 150))
        tab.vars['wave_amp'].set(wv.get('amplitude', 1.0))
        tab.vars['lyric_font'].set(lv.get('font', 'arial.ttf'))
        tab.vars['lyric_color'].set(lv.get('color', 'white'))
        tab.vars['lyric_color_end'].set(lv.get('color_end', ''))
        tab.vars['lyric_y'].set(lv.get('y_percent', 0.9))
        tab.vars['lyric_x'].set(lv.get('x_percent', 0.5))
        tab.vars['lyric_size'].set(lv.get('fontsize', 40))
        tab.vars['lyric_box_w'].set(lv.get('box_width', 0.9))
        tab.vars['lyric_box_h'].set(lv.get('box_height', 0.2))
        tab.vars['font_scale'].set(lv.get('font_scale', 1.0))

    def save_config(self):
        # Save Global Vars
        self.config['auto_lyric_recognition'] = self.use_auto_lyrics.get()
        self.config['video_settings']['hardware_acceleration']['enabled'] = self.gpu_enabled.get()
        
        # Save file paths
        if 'paths' not in self.config:
            self.config['paths'] = {}
        self.config['paths']['video_source'] = self.video_path.get()
        self.config['paths']['music_file'] = self.music_path.get()
        self.config['paths']['lyrics_file'] = self.lyrics_path.get()
        
        if 'shorts_settings' not in self.config: self.config['shorts_settings'] = {}
        self.config['shorts_settings']['mode'] = self.shorts_mode.get()
        
        # Color Grading
        self.config['color_grading'] = {
            'brightness': self.brightness.get(),
            'contrast': self.contrast.get(),
            'saturation': self.saturation.get()
        }
        self.config['video_settings']['threads'] = self.render_threads.get()
        
        # Save Tab Specifics
        # Shorts
        s_vars = self.tab_shorts.vars
        s_style = s_vars['wave_style'].get()
        self.config['layout_settings']['shorts']['waveform']['style'] = s_style
        self.config['layout_settings']['shorts']['waveform']['enabled'] = (s_style != 'None')
        self.config['layout_settings']['shorts']['waveform']['color'] = s_vars['wave_color'].get()
        self.config['layout_settings']['shorts']['waveform']['color_end'] = s_vars['wave_color_end'].get()
        self.config['layout_settings']['shorts']['waveform']['y_percent'] = s_vars['wave_y'].get()
        self.config['layout_settings']['shorts']['waveform']['x_percent'] = s_vars['wave_x'].get()
        self.config['layout_settings']['shorts']['waveform']['height'] = s_vars['wave_h'].get()
        self.config['layout_settings']['shorts']['waveform']['amplitude'] = s_vars['wave_amp'].get()
        
        self.config['layout_settings']['shorts']['lyrics']['font'] = s_vars['lyric_font'].get()
        self.config['layout_settings']['shorts']['lyrics']['color'] = s_vars['lyric_color'].get()
        self.config['layout_settings']['shorts']['lyrics']['color_end'] = s_vars['lyric_color_end'].get()
        self.config['layout_settings']['shorts']['lyrics']['y_percent'] = s_vars['lyric_y'].get()
        self.config['layout_settings']['shorts']['lyrics']['x_percent'] = s_vars['lyric_x'].get()
        self.config['layout_settings']['shorts']['lyrics']['fontsize'] = s_vars['lyric_size'].get()
        self.config['layout_settings']['shorts']['lyrics']['box_width'] = s_vars['lyric_box_w'].get()
        self.config['layout_settings']['shorts']['lyrics']['box_height'] = s_vars['lyric_box_h'].get()
        self.config['layout_settings']['shorts']['lyrics']['font_scale'] = s_vars['font_scale'].get()
        
        # YouTube
        y_vars = self.tab_yt.vars
        y_style = y_vars['wave_style'].get()
        self.config['layout_settings']['youtube']['waveform']['style'] = y_style
        self.config['layout_settings']['youtube']['waveform']['enabled'] = (y_style != 'None')
        self.config['layout_settings']['youtube']['waveform']['color'] = y_vars['wave_color'].get()
        self.config['layout_settings']['youtube']['waveform']['color_end'] = y_vars['wave_color_end'].get()
        self.config['layout_settings']['youtube']['waveform']['y_percent'] = y_vars['wave_y'].get()
        self.config['layout_settings']['youtube']['waveform']['x_percent'] = y_vars['wave_x'].get()
        self.config['layout_settings']['youtube']['waveform']['height'] = y_vars['wave_h'].get()
        self.config['layout_settings']['youtube']['waveform']['amplitude'] = y_vars['wave_amp'].get()
        
        self.config['layout_settings']['youtube']['lyrics']['font'] = y_vars['lyric_font'].get()
        self.config['layout_settings']['youtube']['lyrics']['color'] = y_vars['lyric_color'].get()
        self.config['layout_settings']['youtube']['lyrics']['color_end'] = y_vars['lyric_color_end'].get()
        self.config['layout_settings']['youtube']['lyrics']['y_percent'] = y_vars['lyric_y'].get()
        self.config['layout_settings']['youtube']['lyrics']['x_percent'] = y_vars['lyric_x'].get()
        self.config['layout_settings']['youtube']['lyrics']['fontsize'] = y_vars['lyric_size'].get()
        self.config['layout_settings']['youtube']['lyrics']['box_width'] = y_vars['lyric_box_w'].get()
        self.config['layout_settings']['youtube']['lyrics']['box_height'] = y_vars['lyric_box_h'].get()
        self.config['layout_settings']['youtube']['lyrics']['font_scale'] = y_vars['font_scale'].get()
        
        with open(CONFIG_PATH, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def _update_preset_menu(self):
        if hasattr(self, 'preset_menu'):
            preset_names = list(self.presets.keys())
            self.preset_menu['values'] = preset_names if preset_names else ["(No presets saved)"]
            self.preset_var.set("-- Select Preset --")
    
    def _delete_preset(self):
        name = self.preset_var.get()
        if name and name in self.presets:
            if messagebox.askyesno("Delete Preset", f"Delete preset '{name}'?"):
                del self.presets[name]
                self.save_presets()
                self._update_preset_menu()
                messagebox.showinfo("Deleted", f"Preset '{name}' deleted.")
    
    def _apply_color_preset(self):
        preset_name = self.color_preset_var.get()
        if preset_name in self.color_presets:
            preset = self.color_presets[preset_name]
            self.brightness.set(preset['brightness'])
            self.contrast.set(preset['contrast'])
            self.saturation.set(preset['saturation'])
            self.update_preview_canvas()

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Presets Frame ---
        lf_presets = ttk.LabelFrame(main_frame, text="Presets", padding="5")
        lf_presets.pack(fill=tk.X, pady=2)
        
        f_preset_btns = ttk.Frame(lf_presets)
        f_preset_btns.pack(fill=tk.X)
        
        ttk.Button(f_preset_btns, text="💾 Save Current as Preset", command=self.save_current_as_preset).pack(side=tk.LEFT, padx=5)
        ttk.Button(f_preset_btns, text="📺 Save as Channel Preset", command=self.save_as_channel_preset).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(f_preset_btns, text="Load:").pack(side=tk.LEFT, padx=(20, 5))
        self.preset_var = tk.StringVar(value="-- Select Preset --")
        self.preset_menu = ttk.Combobox(f_preset_btns, textvariable=self.preset_var, state="readonly", width=25)
        self.preset_menu.pack(side=tk.LEFT, padx=5)
        self.preset_menu.bind("<<ComboboxSelected>>", lambda e: self.load_preset(self.preset_var.get()))
        self._update_preset_menu()
        
        ttk.Button(f_preset_btns, text="🗑️ Delete", command=self._delete_preset).pack(side=tk.LEFT, padx=5)

        # --- Top: Inputs ---
        lbl_frame_inputs = ttk.LabelFrame(main_frame, text="Input Files", padding="5")
        lbl_frame_inputs.pack(fill=tk.X, pady=2)
        
        self._create_file_picker(lbl_frame_inputs, "Video Source:", self.video_path, is_dir=False, file_types=[("Video", "*.mp4 *.mov *.avi")])
        self._create_file_picker(lbl_frame_inputs, "Music File:", self.music_path, file_types=[("Audio", "*.mp3 *.wav")])
        
        # Lyrics & Auto
        f_lyr = ttk.Frame(lbl_frame_inputs)
        f_lyr.pack(fill=tk.X)
        self._create_file_picker_internal(f_lyr, "Lyrics JSON:", self.lyrics_path, file_types=[("JSON", "*.json")])
        ttk.Checkbutton(f_lyr, text="Auto-Recognize Lyrics (AI)", variable=self.use_auto_lyrics, command=self.toggle_lyrics_input).pack(side=tk.RIGHT, padx=10)
        
        # Lyrics Offset Slider


        # --- GPU ---
        ttk.Checkbutton(main_frame, text="Enable GPU Acceleration", variable=self.gpu_enabled).pack(anchor='w', padx=10, pady=2)
        
        # --- Color Grading Frame ---
        lf_color = ttk.LabelFrame(main_frame, text="Video Color Adjustments", padding="5")
        lf_color.pack(fill=tk.X, pady=5, padx=5)
        
        # Color Preset Dropdown
        f_preset = ttk.Frame(lf_color)
        f_preset.pack(fill=tk.X, pady=2)
        ttk.Label(f_preset, text="Style Preset:", width=12).pack(side=tk.LEFT)
        self.color_preset_var = tk.StringVar(value="Natural")
        preset_combo = ttk.Combobox(f_preset, textvariable=self.color_preset_var, 
                                     values=list(self.color_presets.keys()), state="readonly", width=15)
        preset_combo.pack(side=tk.LEFT, padx=5)
        preset_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_color_preset())
        
        # Brightness
        f_br = ttk.Frame(lf_color)
        f_br.pack(fill=tk.X, pady=2)
        ttk.Label(f_br, text="Brightness:", width=12).pack(side=tk.LEFT)
        ttk.Scale(f_br, from_=0.5, to=2.0, variable=self.brightness, command=lambda e: self.update_preview_canvas()).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(f_br, textvariable=self.brightness, width=5).pack(side=tk.LEFT)
        
        # Contrast
        f_ct = ttk.Frame(lf_color)
        f_ct.pack(fill=tk.X, pady=2)
        ttk.Label(f_ct, text="Contrast:", width=12).pack(side=tk.LEFT)
        ttk.Scale(f_ct, from_=0.5, to=2.0, variable=self.contrast, command=lambda e: self.update_preview_canvas()).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(f_ct, textvariable=self.contrast, width=5).pack(side=tk.LEFT)
        
        # Saturation
        f_sat = ttk.Frame(lf_color)
        f_sat.pack(fill=tk.X, pady=2)
        ttk.Label(f_sat, text="Saturation:", width=12).pack(side=tk.LEFT)
        ttk.Scale(f_sat, from_=0.0, to=2.0, variable=self.saturation, command=lambda e: self.update_preview_canvas()).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(f_sat, textvariable=self.saturation, width=5).pack(side=tk.LEFT)
        
        # Render Threads
        f_thr = ttk.Frame(lf_color)
        f_thr.pack(fill=tk.X, pady=2)
        ttk.Label(f_thr, text="Render Threads:", width=12).pack(side=tk.LEFT)
        ttk.Scale(f_thr, from_=1, to=16, variable=self.render_threads).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(f_thr, textvariable=self.render_threads, width=5).pack(side=tk.LEFT)

        # --- Run Button (at top, always visible) ---
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=5)
        if self.save_only:
            btn = ttk.Button(btn_frame, text="💾 Save Settings", command=self.save_and_exit)
        else:
            btn = ttk.Button(btn_frame, text="▶ START RENDERING", command=self.run_process)
        btn.pack(side=tk.LEFT, ipadx=20, ipady=5)
        self.status_lbl = ttk.Label(btn_frame, text="Ready", foreground="blue")
        self.status_lbl.pack(side=tk.LEFT, padx=20)

        # --- Layout Editor (Tabs) ---
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Tab 1: Shorts (9:16)
        self.tab_shorts = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_shorts, text="Shorts (9:16)")
        self._build_layout_tab(self.tab_shorts, "shorts")
        
        # Tab 2: YouTube (16:9)
        self.tab_yt = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_yt, text="YouTube (16:9)")
        self._build_layout_tab(self.tab_yt, "youtube")
        
        self.toggle_lyrics_input()

    def _build_layout_tab(self, parent, mode):
        # Config holders
        if 'layout_settings' not in self.config: self.config['layout_settings'] = {}
        if mode not in self.config['layout_settings']: 
            self.config['layout_settings'][mode] = {
                "waveform": {"enabled": False, "y_percent": 0.8, "x_percent": 0.5, "height": 100, "color": "white", "color_end": "", "amplitude": 1.0},
                "lyrics": {"y_percent": 0.9, "x_percent": 0.5, "fontsize": 40, "color": "white", "color_end": "", "font": "arial.ttf", "box_width": 0.9, "box_height": 0.2}
            }
        
        cfg = self.config['layout_settings'][mode]
        
        # Fallback to Text Overlay global if missing in layout settings
        default_font = cfg['lyrics'].get('font') or self.config.get('text_overlay', {}).get('font', 'arial.ttf')
        default_col = cfg['lyrics'].get('color') or self.config.get('text_overlay', {}).get('color', 'white')

        # Variables
        current_style = cfg['waveform'].get('style', 'None')
        if cfg['waveform'].get('enabled', False) and current_style == 'None':
             current_style = 'Waveform'
             
        parent.vars = {
            'wave_style': tk.StringVar(value=current_style),
            'wave_color': tk.StringVar(value=cfg['waveform'].get('color', 'white')),
            'wave_color_end': tk.StringVar(value=cfg['waveform'].get('color_end', '')),
            'wave_y': tk.DoubleVar(value=cfg['waveform'].get('y_percent', 0.8)),
            'wave_x': tk.DoubleVar(value=cfg['waveform'].get('x_percent', 0.5)),
            'wave_h': tk.IntVar(value=cfg['waveform'].get('height', 150)),
            'wave_amp': tk.DoubleVar(value=cfg['waveform'].get('amplitude', 1.0)),
            
            'lyric_font': tk.StringVar(value=default_font),
            'lyric_color': tk.StringVar(value=default_col),
            'lyric_color_end': tk.StringVar(value=cfg['lyrics'].get('color_end', '')),
            'lyric_y': tk.DoubleVar(value=cfg['lyrics'].get('y_percent', 0.9)),
            'lyric_x': tk.DoubleVar(value=cfg['lyrics'].get('x_percent', 0.5)),
            'lyric_size': tk.IntVar(value=cfg['lyrics'].get('fontsize', 40)),
            'lyric_box_w': tk.DoubleVar(value=cfg['lyrics'].get('box_width', 0.9)),
            'lyric_box_h': tk.DoubleVar(value=cfg['lyrics'].get('box_height', 0.2)),
            'font_scale': tk.DoubleVar(value=cfg['lyrics'].get('font_scale', 1.0))
        }
        
        # Trace for updates
        for var in parent.vars.values():
            var.trace("w", lambda *args: self.update_preview_canvas(parent, mode))

        # Controls Frame with Scrollbar
        ctrl_container = ttk.Frame(parent)
        ctrl_container.pack(side=tk.LEFT, fill=tk.Y)
        
        # Create canvas with scrollbar for controls
        ctrl_canvas = tk.Canvas(ctrl_container, width=280, highlightthickness=0)
        scrollbar = ttk.Scrollbar(ctrl_container, orient="vertical", command=ctrl_canvas.yview)
        ctrl_frame = ttk.Frame(ctrl_canvas, padding=5)
        
        ctrl_frame.bind("<Configure>", lambda e: ctrl_canvas.configure(scrollregion=ctrl_canvas.bbox("all")))
        ctrl_canvas.create_window((0, 0), window=ctrl_frame, anchor="nw")
        ctrl_canvas.configure(yscrollcommand=scrollbar.set)
        
        # Mouse wheel scroll
        def on_mousewheel(event):
            ctrl_canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        ctrl_canvas.bind_all("<MouseWheel>", on_mousewheel)
        
        ctrl_canvas.pack(side=tk.LEFT, fill=tk.Y, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Waveform Controls
        lf_wave = ttk.LabelFrame(ctrl_frame, text="Waveform / Visualizer")
        lf_wave.pack(fill=tk.X, pady=5)
        
        ttk.Label(lf_wave, text="Style:").pack(anchor='w')
        ttk.Combobox(lf_wave, textvariable=parent.vars['wave_style'], values=["None", "Waveform", "Spectrum"], state="readonly").pack(fill=tk.X, pady=(0, 5))
        
        f_wcol = ttk.Frame(lf_wave)
        f_wcol.pack(fill=tk.X, pady=2)
        ttk.Label(f_wcol, text="Color (Start):").pack(side=tk.LEFT)
        ttk.Entry(f_wcol, textvariable=parent.vars['wave_color'], width=8).pack(side=tk.LEFT, padx=5)
        ttk.Button(f_wcol, text="🎨", width=3, command=lambda: self.pick_color(parent.vars['wave_color'])).pack(side=tk.LEFT)
        
        ttk.Label(f_wcol, text="End:").pack(side=tk.LEFT)
        ttk.Entry(f_wcol, textvariable=parent.vars['wave_color_end'], width=8).pack(side=tk.LEFT, padx=5)
        ttk.Button(f_wcol, text="🎨", width=3, command=lambda: self.pick_color(parent.vars['wave_color_end'])).pack(side=tk.LEFT)
        
        # X/Y Grid
        f_wpos = ttk.Frame(lf_wave)
        f_wpos.pack(fill=tk.X)
        
        ttk.Label(f_wpos, text="Pos X (L/R):").pack(anchor='w')
        ttk.Scale(f_wpos, from_=0.0, to=1.0, variable=parent.vars['wave_x']).pack(fill=tk.X)
        
        ttk.Label(f_wpos, text="Pos Y (U/D):").pack(anchor='w')
        ttk.Scale(f_wpos, from_=0.0, to=1.0, variable=parent.vars['wave_y']).pack(fill=tk.X)
        
        ttk.Label(lf_wave, text="Height:").pack(anchor='w')
        ttk.Scale(lf_wave, from_=50, to=500, variable=parent.vars['wave_h']).pack(fill=tk.X)
        
        ttk.Label(lf_wave, text="Amplitude (Volume Scale):").pack(anchor='w')
        ttk.Scale(lf_wave, from_=0.1, to=3.0, variable=parent.vars['wave_amp']).pack(fill=tk.X)
        
        # Lyric Controls
        lf_lyric = ttk.LabelFrame(ctrl_frame, text="Lyrics Style")
        lf_lyric.pack(fill=tk.X, pady=5)
        
        # Font Picker
        self._create_file_picker(lf_lyric, "Font:", parent.vars['lyric_font'], file_types=[("Font", "*.ttf *.otf")])
        
        # Color
        f_lcol = ttk.Frame(lf_lyric)
        f_lcol.pack(fill=tk.X, pady=2)
        ttk.Label(f_lcol, text="Color (Start):").pack(side=tk.LEFT)
        ttk.Entry(f_lcol, textvariable=parent.vars['lyric_color'], width=8).pack(side=tk.LEFT, padx=5)
        ttk.Button(f_lcol, text="🎨", width=3, command=lambda: self.pick_color(parent.vars['lyric_color'])).pack(side=tk.LEFT)
        
        ttk.Label(f_lcol, text="End:").pack(side=tk.LEFT)
        ttk.Entry(f_lcol, textvariable=parent.vars['lyric_color_end'], width=8).pack(side=tk.LEFT, padx=5)
        ttk.Button(f_lcol, text="🎨", width=3, command=lambda: self.pick_color(parent.vars['lyric_color_end'])).pack(side=tk.LEFT)
        
        f_lpos = ttk.Frame(lf_lyric)
        f_lpos.pack(fill=tk.X)
        
        ttk.Label(f_lpos, text="Pos X (L/R):").pack(anchor='w')
        ttk.Scale(f_lpos, from_=0.0, to=1.0, variable=parent.vars['lyric_x']).pack(fill=tk.X)
        
        ttk.Label(f_lpos, text="Pos Y (U/D):").pack(anchor='w')
        ttk.Scale(f_lpos, from_=0.0, to=1.0, variable=parent.vars['lyric_y']).pack(fill=tk.X)
        
        ttk.Label(lf_lyric, text="Font Size:").pack(anchor='w')
        ttk.Scale(lf_lyric, from_=10, to=200, variable=parent.vars['lyric_size']).pack(fill=tk.X)
        
        # Lyric Box Dimensions
        ttk.Label(lf_lyric, text="Text Box Width (%):").pack(anchor='w')
        ttk.Scale(lf_lyric, from_=0.1, to=1.0, variable=parent.vars['lyric_box_w']).pack(fill=tk.X)
        
        ttk.Label(lf_lyric, text="Text Box Height (%):").pack(anchor='w')
        ttk.Scale(lf_lyric, from_=0.05, to=0.5, variable=parent.vars['lyric_box_h']).pack(fill=tk.X)
        
        ttk.Label(lf_lyric, text="Font Scale (0.5x - 2x):").pack(anchor='w')
        ttk.Scale(lf_lyric, from_=0.5, to=2.0, variable=parent.vars['font_scale']).pack(fill=tk.X)

        if mode == 'shorts':
            ttk.Label(ctrl_frame, text="BG Mode:").pack(anchor='w', pady=(10,0))
            ttk.OptionMenu(ctrl_frame, self.shorts_mode, self.shorts_mode.get(), "blur", "pad", "crop").pack()

        # Canvas Frame
        canvas_frame = ttk.Frame(parent)
        canvas_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Aspect Ratio
        ar_w, ar_h = (9, 16) if mode == 'shorts' else (16, 9)
        base_h = 450
        c_w = int(base_h * (ar_w / ar_h))
        c_h = base_h
        
        parent.canvas = tk.Canvas(canvas_frame, width=c_w, height=c_h, bg="#111", cursor="crosshair")
        parent.canvas.pack()
        parent.canvas_dims = (c_w, c_h)
        
        # --- Interactive Drag/Resize for Lyric Box ---
        parent.drag_data = {'dragging': False, 'resizing': False, 'start_x': 0, 'start_y': 0, 'edge': None}
        
        def on_canvas_click(event):
            w, h = parent.canvas_dims
            lx = parent.vars['lyric_x'].get() * w
            ly = parent.vars['lyric_y'].get() * h
            box_w = parent.vars['lyric_box_w'].get() * w
            box_h = parent.vars['lyric_box_h'].get() * h
            
            # Box boundaries
            x1, y1 = lx - box_w/2, ly - box_h/2
            x2, y2 = lx + box_w/2, ly + box_h/2
            
            # Check if clicking on edge (resize) or inside (drag)
            margin = 10
            if abs(event.x - x2) < margin and y1 < event.y < y2:
                parent.drag_data['resizing'] = True
                parent.drag_data['edge'] = 'right'
            elif abs(event.y - y2) < margin and x1 < event.x < x2:
                parent.drag_data['resizing'] = True
                parent.drag_data['edge'] = 'bottom'
            elif abs(event.x - x2) < margin and abs(event.y - y2) < margin:
                parent.drag_data['resizing'] = True
                parent.drag_data['edge'] = 'corner'
            elif x1 < event.x < x2 and y1 < event.y < y2:
                parent.drag_data['dragging'] = True
            
            parent.drag_data['start_x'] = event.x
            parent.drag_data['start_y'] = event.y
        
        def on_canvas_drag(event):
            w, h = parent.canvas_dims
            dx = event.x - parent.drag_data['start_x']
            dy = event.y - parent.drag_data['start_y']
            
            if parent.drag_data['dragging']:
                # Move the box
                new_x = parent.vars['lyric_x'].get() + (dx / w)
                new_y = parent.vars['lyric_y'].get() + (dy / h)
                new_x = max(0.1, min(0.9, new_x))
                new_y = max(0.1, min(0.9, new_y))
                parent.vars['lyric_x'].set(new_x)
                parent.vars['lyric_y'].set(new_y)
            
            elif parent.drag_data['resizing']:
                edge = parent.drag_data['edge']
                if edge == 'right' or edge == 'corner':
                    new_w = parent.vars['lyric_box_w'].get() + (dx / w)
                    new_w = max(0.1, min(1.0, new_w))
                    parent.vars['lyric_box_w'].set(new_w)
                if edge == 'bottom' or edge == 'corner':
                    new_h = parent.vars['lyric_box_h'].get() + (dy / h)
                    new_h = max(0.05, min(0.5, new_h))
                    parent.vars['lyric_box_h'].set(new_h)
            
            parent.drag_data['start_x'] = event.x
            parent.drag_data['start_y'] = event.y
        
        def on_canvas_release(event):
            parent.drag_data['dragging'] = False
            parent.drag_data['resizing'] = False
            parent.drag_data['edge'] = None
        
        parent.canvas.bind("<Button-1>", on_canvas_click)
        parent.canvas.bind("<B1-Motion>", on_canvas_drag)
        parent.canvas.bind("<ButtonRelease-1>", on_canvas_release)
        
        # Video Preview Import Button
        def import_preview_video():
            vpath = filedialog.askopenfilename(filetypes=[("Video", "*.mp4 *.mov *.avi *.mkv")])
            if vpath:
                self.video_path.set(vpath)
                self._load_bg_from_video()
        
        ttk.Button(canvas_frame, text="📁 Import Preview Video", command=import_preview_video).pack(pady=5)
        
        # Instructions
        ttk.Label(canvas_frame, text="💡 Click & drag box to move. Drag edges/corner to resize.", foreground="gray").pack()
        
        # Initial Draw
        self.root.after(500, lambda: self.update_preview_canvas(parent, mode))

    def update_preview_canvas(self, tab=None, mode=None):
        if tab is None:
            # If called without specific tab, update all existing tabs
            if hasattr(self, 'tab_shorts'): self.update_preview_canvas(self.tab_shorts, "shorts")
            if hasattr(self, 'tab_yt'): self.update_preview_canvas(self.tab_yt, "youtube")
            return

        w, h = tab.canvas_dims
        img = Image.new('RGB', (w, h), (20, 20, 20))
        
        if self.cached_bg_image:
            bg = self.cached_bg_image.copy()
            bg = bg.resize((w, h))
            
            # Apply Color Grading to Preview
            try:
                bg = ImageEnhance.Brightness(bg).enhance(self.brightness.get())
                bg = ImageEnhance.Contrast(bg).enhance(self.contrast.get())
                bg = ImageEnhance.Color(bg).enhance(self.saturation.get())
            except: pass
            
            img.paste(bg)
        
        draw = ImageDraw.Draw(img)
        
        # Waveform
        style = tab.vars['wave_style'].get()
        if style != 'None':
            # Sanitize color - handle invalid color codes
            def sanitize_color(c):
                if not c or not isinstance(c, str):
                    return "white"
                c = c.strip()
                if not c:
                    return "white"
                # Handle hex colors
                if c.startswith('#'):
                    # Ensure valid hex format
                    c = c.replace(' ', '').replace('$', '#')
                    if len(c) == 4:  # #RGB -> #RRGGBB
                        c = '#' + c[1]*2 + c[2]*2 + c[3]*2
                    if len(c) != 7:
                        return "white"
                return c
            
            w_color = sanitize_color(tab.vars['wave_color'].get())
            w_color_end = tab.vars['wave_color_end'].get()
            wy = int(tab.vars['wave_y'].get() * h)
            wx = int(tab.vars['wave_x'].get() * w)
            wh = int(tab.vars['wave_h'].get() * (h/1080 if mode=='shorts' else h/1080))
            amp = tab.vars['wave_amp'].get()
            
            # Draw boundary approximated
            # NOTE: Backend generates Full Width waveform by default.
            # But here we show it centered at WX.
            # If backend generates full width, X slider essentially 'shifts' it
            # But to simulate visually what user expects:
            # Let's assume user wants a centered visualization.
            
            # Simple simulation: Draw centered at WX
            # Width of drawing currently = w (full width)
            # If we want to simulate shift, we shift coordinates.
            
            shift_x = wx - (w / 2) # Amount to shift from center
            
            # For preview, we just draw lines shifted
            
            try:
                # Bounding box ref
                draw.rectangle([0 + shift_x, wy, w + shift_x, wy+wh], outline="gray", width=1)
            except: pass
            
            if style == 'Waveform':
                import math
                points = []
                mid_y = wy + wh/2
                amplitude = (wh/2) * amp
                steps = 50
                for i in range(steps):
                    px = (i / steps) * w
                    px += shift_x # Shift
                    py = mid_y + math.sin(i * 0.5) * amplitude
                    points.append((px, py))
                if len(points) > 1:
                    try: draw.line(points, fill=w_color, width=2) # Use start color for preview
                    except: draw.line(points, fill="white", width=2)
                    
            elif style == 'Spectrum':
                n_bars = 10
                gap = 5
                bar_w = (w - (gap * (n_bars + 1))) / n_bars
                cx = gap + shift_x
                cx = gap + shift_x
                for i in range(n_bars):
                    bh = ((wh * 0.3) + (wh * 0.6 * (abs(i - n_bars/2) / (n_bars/2)))) * amp
                    if bh > wh: bh = wh
                    try: draw.rectangle([cx, wy+wh-bh, cx+bar_w, wy+wh], fill=w_color)
                    except: draw.rectangle([cx, wy+wh-bh, cx+bar_w, wy+wh], fill="white")
                    cx += bar_w + gap

        # Lyrics
        ly = int(tab.vars['lyric_y'].get() * h)
        lx = int(tab.vars['lyric_x'].get() * w)
        # Lyric Box Dimensions
        box_w_pct = tab.vars['lyric_box_w'].get()
        box_h_pct = tab.vars['lyric_box_h'].get()
        box_w_px = int(w * box_w_pct)
        box_h_px = int(h * box_h_pct)
        
        # Auto-calculate font size based on box height
        # Font size = percentage of box height, multiplied by user scale
        font_scale = tab.vars['font_scale'].get()
        auto_fs = int(box_h_px * 0.35 * font_scale)
        if auto_fs < 8: auto_fs = 8
        if auto_fs > 150: auto_fs = 150
        
        fs = auto_fs
        
        f_path = tab.vars['lyric_font'].get()
        try:
            if os.path.exists(f_path): font = ImageFont.truetype(f_path, fs)
            else: font = ImageFont.truetype("arial.ttf", fs)
        except: font = ImageFont.load_default()
        
        # Sanitize lyric color
        def sanitize_color(c):
            if not c or not isinstance(c, str):
                return "white"
            c = c.strip()
            if not c:
                return "white"
            # Handle hex colors - fix common mistakes
            c = c.replace('$', '#').replace(' ', '')
            if c.startswith('#'):
                if len(c) == 4:  # #RGB -> #RRGGBB
                    c = '#' + c[1]*2 + c[2]*2 + c[3]*2
                if len(c) != 7:
                    return "white"
                # Validate hex characters
                try:
                    int(c[1:], 16)
                except:
                    return "white"
            return c
        
        color = sanitize_color(tab.vars['lyric_color'].get())
        text = "This is a subtitle that might be very long so we want to see if it wraps correctly in the preview window / Mẫu chữ này dài để test xuống dòng"
        
        # Wrapping for Preview using box width - clip text to fit in box
        avg_char_w = draw.textlength("a", font=font) if fs > 0 else 10
        if avg_char_w <= 0: avg_char_w = 10
        approx_chars = max(5, int(box_w_px / avg_char_w))
        wrapped_lines = textwrap.wrap(text, width=approx_chars)
        
        # Limit lines to fit in box height
        line_height = fs * 1.2
        max_lines = max(1, int(box_h_px / line_height))
        wrapped_lines = wrapped_lines[:max_lines]
        
        wrapped_text = "\n".join(wrapped_lines)
        
        try: 
            # Draw Lyric Box Frame (the designated area)
            box_x1 = lx - box_w_px / 2
            box_y1 = ly - box_h_px / 2
            box_x2 = lx + box_w_px / 2
            box_y2 = ly + box_h_px / 2
            
            # Draw box outline (dashed style simulated)
            draw.rectangle([box_x1, box_y1, box_x2, box_y2], outline="cyan", width=2)
            
            # Get size of wrapped text
            left, top, right, bottom = draw.multiline_textbbox((0, 0), wrapped_text, font=font, align='center')
            tw, th = right - left, bottom - top
            
            # anchor="mm" means lx, ly is center
            # Calculate actual box coords for drawing rectangle
            box_x1 = lx - tw/2 - 10
            box_y1 = ly - th/2 - 10
            box_x2 = lx + tw/2 + 10
            box_y2 = ly + th/2 + 10
            
            # Draw dashed red box (simulated with points or gray rect outline)
            draw.rectangle([box_x1, box_y1, box_x2, box_y2], outline="red", width=2)
            
            draw.multiline_text((lx, ly), wrapped_text, font=font, fill=color, align="center", anchor="mm")
        except: 
             draw.text((lx, ly), text, font=font, fill="white", anchor="mm")
        
        tab.tk_img = ImageTk.PhotoImage(img)
        tab.canvas.create_image(0, 0, image=tab.tk_img, anchor="nw")

    def toggle_lyrics_input(self):
        state = 'disabled' if self.use_auto_lyrics.get() else 'normal'
        if hasattr(self, 'ent_lyrics'):
            self.ent_lyrics.config(state=state)
        if hasattr(self, 'btn_browse_lyrics'):
            self.btn_browse_lyrics.config(state=state)

    def trigger_bg_update(self, *args):
        # Debounce/Delay to avoid freezing on typing
        self.root.after(800, self._load_bg_from_video)

    def _load_bg_from_video(self):
        v_path = self.video_path.get()
        if not os.path.isfile(v_path):
            return
            
        if v_path == self.cached_video_path and self.cached_bg_image:
            return

        try:
            # Grab frame at 5s or 10%
            clip = VideoFileClip(v_path)
            t = min(5, clip.duration / 2)
            frame = clip.get_frame(t) # Numpy array
            clip.reader.close()
            if clip.audio: clip.audio.reader.close_proc()
            del clip
            
            # Convert to PIL
            img = Image.fromarray(frame)
            
            self.cached_bg_image = img
            self.cached_video_path = v_path
            
            self.update_preview_canvas()
            
        except Exception as e:
            print(f"Failed to load video preview: {e}")

    def browse_file(self, variable, types):
        res = filedialog.askopenfilename(filetypes=types)
        if res: variable.set(res)
    
    def _create_file_picker(self, parent, label, variable, is_dir=False, file_types=None):
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=2)
        ttk.Label(frame, text=label, width=20).pack(side=tk.LEFT)
        ttk.Entry(frame, textvariable=variable).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        def browse():
            if is_dir:
                res = filedialog.askdirectory()
            else:
                res = filedialog.askopenfilename(filetypes=file_types)
            if res:
                variable.set(res)
        
        ttk.Button(frame, text="Browse", command=browse).pack(side=tk.LEFT)

    def _create_file_picker_internal(self, parent, label, variable, is_dir=False, file_types=None):
        # Dedicated one for Lyrics to expose references
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=2)
        ttk.Label(frame, text=label, width=20).pack(side=tk.LEFT)
        self.ent_lyrics = ttk.Entry(frame, textvariable=variable)
        self.ent_lyrics.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        def browse():
            res = filedialog.askopenfilename(filetypes=file_types)
            if res: variable.set(res)

        self.btn_browse_lyrics = ttk.Button(frame, text="Browse", command=browse)
        self.btn_browse_lyrics.pack(side=tk.LEFT)

    def run_process(self):
        # 1. Validation
        if not self.music_path.get():
            messagebox.showerror("Error", "Please select a Music file!")
            return
            
        # 2. Save Config
        try:
            self.save_config()
        except Exception as e:
            messagebox.showerror("Config Error", f"Could not save settings: {e}")
            return
            
        # 3. Build Command
        cmd = [
            sys.executable, "main.py",
            "--video", self.video_path.get(),
            "--music", self.music_path.get()
        ]
        
        # Only pass --lyrics if NOT using auto lyrics
        if not self.use_auto_lyrics.get() and self.lyrics_path.get():
            cmd.extend(["--lyrics", self.lyrics_path.get()])
            
        # 4. Execute
        self.status_lbl.config(text="Running... Please check the terminal window for progress.", foreground="green")
        # Disable button?
        
        def run_thread():
            try:
                subprocess.run(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE)
                self.root.after(0, lambda: self.status_lbl.config(text="Completed! Check output folder.", foreground="green"))
            except Exception as e:
                self.root.after(0, lambda: self.status_lbl.config(text=f"Error: {e}", foreground="red"))
                
        threading.Thread(target=run_thread, daemon=True).start()

    def save_and_exit(self):
        try:
            self.save_config()
            self.root.destroy()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save settings: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except:
        pass
    app = AutoEditLauncher(root)
    root.mainloop()
