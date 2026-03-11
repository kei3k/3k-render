"""
3K Render Orchestrator v3 - Multi-Channel & Multithread
Quản lý render đa kênh, đa luồng chạy ngầm.
"""
import customtkinter as ctk
from tkinter import filedialog, messagebox
import threading
import subprocess
import json
import os
import shutil
import webbrowser
from pathlib import Path
from datetime import datetime
import sys

# Fix Windows console encoding
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# Setup paths
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "workers"))

# Theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

COLORS = {
    'bg_dark': '#0a0a0a',
    'bg_card': '#141414',
    'bg_input': '#1a1a1a',
    'accent': '#10b981',
    'accent_hover': '#34d399',
    'success': '#22c55e',
    'warning': '#f59e0b', 
    'error': '#ef4444',
    'text': '#ffffff',
    'text_dim': '#71717a',
    'border': '#27272a'
}

class RenderTaskCard(ctk.CTkFrame):
    """Card đại diện cho 1 kênh hoặc 1 cụm nhiệm vụ render"""
    def __init__(self, parent, channel_data, styles, on_remove):
        super().__init__(parent, fg_color=COLORS['bg_card'], corner_radius=12, border_width=1, border_color=COLORS['border'])
        
        self.channel_data = channel_data
        self.on_remove = on_remove
        self.input_files = []
        
        # Header: Channel Name & Remove Button
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(10, 5))
        
        ctk.CTkLabel(header, text=f"📺 {channel_data['name']}", font=ctk.CTkFont(size=14, weight="bold"), text_color=COLORS['text']).pack(side="left")
        
        ctk.CTkButton(header, text="✕", width=24, height=24, fg_color="#ef4444", hover_color="#dc2626", command=self._remove).pack(side="right")
        
        # Style Selection
        style_row = ctk.CTkFrame(self, fg_color="transparent")
        style_row.pack(fill="x", padx=12, pady=5)
        
        ctk.CTkLabel(style_row, text="🎨 Style:", font=ctk.CTkFont(size=12), text_color=COLORS['text_dim']).pack(side="left")
        
        self.style_var = ctk.StringVar(value=channel_data.get('style', styles[0]))
        self.style_menu = ctk.CTkOptionMenu(
            style_row, variable=self.style_var, values=styles,
            fg_color=COLORS['bg_input'], button_color=COLORS['border'], width=180, height=28
        )
        self.style_menu.pack(side="right")
        
        # Model Selection for Image Gen
        model_row = ctk.CTkFrame(self, fg_color="transparent")
        model_row.pack(fill="x", padx=12, pady=5)
        
        ctk.CTkLabel(model_row, text="🤖 Image Model:", font=ctk.CTkFont(size=12), text_color=COLORS['text_dim']).pack(side="left")
        
        self.img_model_var = ctk.StringVar(value="gemini-2.5-flash-image")
        self.img_model_menu = ctk.CTkOptionMenu(
            model_row, variable=self.img_model_var, values=["gemini-2.5-flash-image", "gemini-3-pro-image-preview"],
            fg_color=COLORS['bg_input'], button_color=COLORS['border'], width=180, height=28
        )
        self.img_model_menu.pack(side="right")
        
        # Excel/CSV Prompt Import
        excel_row = ctk.CTkFrame(self, fg_color="transparent")
        excel_row.pack(fill="x", padx=12, pady=5)
        
        self.prompt_excel_var = ctk.StringVar(value="")
        self.excel_label = ctk.CTkLabel(
            excel_row, text="(AI auto-prompt)", 
            font=ctk.CTkFont(size=11), text_color=COLORS['text_dim']
        )
        self.excel_label.pack(side="right")
        
        def _browse_prompt_excel():
            path = filedialog.askopenfilename(
                title="Import Prompt Excel/CSV",
                filetypes=[("Excel/CSV", "*.xlsx *.csv"), ("All", "*.*")]
            )
            if path:
                self.prompt_excel_var.set(path)
                self.excel_label.configure(
                    text=os.path.basename(path), text_color=COLORS['accent']
                )
        
        def _clear_prompt_excel():
            self.prompt_excel_var.set("")
            self.excel_label.configure(text="(AI auto-prompt)", text_color=COLORS['text_dim'])
        
        ctk.CTkButton(excel_row, text="X", width=24, height=26,
            fg_color=COLORS['error'], hover_color='#dc2626',
            command=_clear_prompt_excel).pack(side="right", padx=(4, 0))
        ctk.CTkButton(excel_row, text="\U0001f4cb Import Prompts", width=120, height=26,
            fg_color=COLORS['bg_input'], hover_color=COLORS['border'],
            command=_browse_prompt_excel).pack(side="right", padx=(0, 4))
        ctk.CTkLabel(excel_row, text="\U0001f4c4 AMVD Prompts:", font=ctk.CTkFont(size=12), 
                     text_color=COLORS['text_dim']).pack(side="left")
        
        # Auto Grok checkbox
        grok_row = ctk.CTkFrame(self, fg_color="transparent")
        grok_row.pack(fill="x", padx=12, pady=5)
        
        self.auto_grok_var = ctk.BooleanVar(value=True)
        self.auto_grok_cb = ctk.CTkCheckBox(
            grok_row, text="🎥 Auto Grok",
            variable=self.auto_grok_var,
            font=ctk.CTkFont(size=12), text_color=COLORS['text'],
            fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
            width=100
        )
        self.auto_grok_cb.pack(side="left")
        
        # Grok profile dropdown
        grok_profiles = self._scan_grok_profiles()
        self.grok_profile_var = ctk.StringVar(value=grok_profiles[0] if grok_profiles else "1")
        ctk.CTkLabel(grok_row, text="Profile:", font=ctk.CTkFont(size=11), text_color=COLORS['text_dim']).pack(side="left", padx=(10, 2))
        self.grok_profile_menu = ctk.CTkOptionMenu(
            grok_row, variable=self.grok_profile_var,
            values=grok_profiles if grok_profiles else ["1"],
            width=70, height=26,
            fg_color=COLORS['bg_input'], button_color=COLORS['border'],
            font=ctk.CTkFont(size=11)
        )
        self.grok_profile_menu.pack(side="left")
        
        # Super Grok checkbox
        self.super_grok_var = ctk.BooleanVar(value=False)
        self.super_grok_cb = ctk.CTkCheckBox(
            grok_row, text="☆ Super",
            variable=self.super_grok_var,
            font=ctk.CTkFont(size=11), text_color="#fbbf24",
            fg_color="#f59e0b", hover_color="#fbbf24",
            width=70
        )
        self.super_grok_cb.pack(side="left", padx=(8, 0))
        
        # Video Duration dropdown (5s Free / 10s Super)
        ctk.CTkLabel(grok_row, text="Clip:", font=ctk.CTkFont(size=11), text_color=COLORS['text_dim']).pack(side="left", padx=(8, 2))
        self.video_duration_var = ctk.StringVar(value="5s")
        self.video_duration_menu = ctk.CTkOptionMenu(
            grok_row, variable=self.video_duration_var,
            values=["5s", "10s"],
            width=55, height=26,
            fg_color=COLORS['bg_input'], button_color=COLORS['border'],
            font=ctk.CTkFont(size=11)
        )
        self.video_duration_menu.pack(side="left")

        self.auto_upload_var = ctk.BooleanVar(value=False)
        self.auto_upload_cb = ctk.CTkCheckBox(
            grok_row, text="📤 Auto Upload (Duyệt)",
            variable=self.auto_upload_var,
            font=ctk.CTkFont(size=12), text_color=COLORS['text'],
            fg_color="#3b82f6", hover_color="#60a5fa",
            width=150
        )
        self.auto_upload_cb.pack(side="left", padx=10)
        
        # Render Mode: YouTube Master vs CapMaster
        render_mode_row = ctk.CTkFrame(self, fg_color="transparent")
        render_mode_row.pack(fill="x", padx=12, pady=5)
        
        ctk.CTkLabel(render_mode_row, text="🎬 Render Mode:", font=ctk.CTkFont(size=12), text_color=COLORS['text_dim']).pack(side="left")
        
        self.render_mode_var = ctk.StringVar(value="YouTube Master")
        self.render_mode_menu = ctk.CTkOptionMenu(
            render_mode_row, variable=self.render_mode_var,
            values=["YouTube Master", "CapMaster"],
            fg_color=COLORS['bg_input'], button_color=COLORS['border'],
            width=160, height=28,
            command=self._on_render_mode_change
        )
        self.render_mode_menu.pack(side="right")
        
        # CapMaster options (hidden by default)
        self.capmaster_frame = ctk.CTkFrame(self, fg_color=COLORS['bg_input'], corner_radius=8)
        
        capmaster_inner = ctk.CTkFrame(self.capmaster_frame, fg_color="transparent")
        capmaster_inner.pack(fill="x", padx=10, pady=8)
        
        ctk.CTkLabel(capmaster_inner, text="📋 CapCut Template:", font=ctk.CTkFont(size=11), text_color=COLORS['text_dim']).pack(side="left")
        
        capcut_templates = self._scan_capcut_templates()
        self.capmaster_template_var = ctk.StringVar(value=capcut_templates[0] if capcut_templates else "(Chưa có template)")
        self.capmaster_template_menu = ctk.CTkOptionMenu(
            capmaster_inner, variable=self.capmaster_template_var,
            values=capcut_templates if capcut_templates else ["(Chưa có template)"],
            fg_color=COLORS['bg_card'], button_color=COLORS['border'],
            width=220, height=26, font=ctk.CTkFont(size=11)
        )
        self.capmaster_template_menu.pack(side="right")
        
        # Refresh templates button
        ctk.CTkButton(capmaster_inner, text="🔄", width=28, height=26,
                      fg_color=COLORS['bg_card'], hover_color=COLORS['border'],
                      command=self._refresh_capcut_templates).pack(side="right", padx=(0, 4))
        
        # Auto Lyrics row
        capmaster_lyrics_row = ctk.CTkFrame(self.capmaster_frame, fg_color="transparent")
        capmaster_lyrics_row.pack(fill="x", padx=10, pady=(0, 8))
        self.auto_lyrics_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            capmaster_lyrics_row, text="🎤 Auto Lyrics (Whisper)",
            variable=self.auto_lyrics_var,
            font=ctk.CTkFont(size=11), text_color=COLORS['text_dim'],
            fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
            height=24, checkbox_width=18, checkbox_height=18
        ).pack(side="left")
        
        self.lyrics_correction_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            capmaster_lyrics_row, text="🎵 Đối chiếu bài gốc (Gemini)",
            variable=self.lyrics_correction_var,
            font=ctk.CTkFont(size=11), text_color=COLORS['text_dim'],
            fg_color=COLORS['warning'], hover_color='#fbbf24',
            height=24, checkbox_width=18, checkbox_height=18
        ).pack(side="left", padx=(12, 0))
        
        # File Input Area
        input_row = ctk.CTkFrame(self, fg_color="transparent")
        input_row.pack(fill="x", padx=12, pady=5)
        
        self.file_count_label = ctk.CTkLabel(input_row, text="📂 0 files", font=ctk.CTkFont(size=12), text_color=COLORS['text_dim'])
        self.file_count_label.pack(side="left")
        
        ctk.CTkButton(input_row, text="+ Browse MP3", width=100, height=28, fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'], command=self._browse_files).pack(side="right")
        
        # Retry row
        retry_row = ctk.CTkFrame(self, fg_color="transparent")
        retry_row.pack(fill="x", padx=12, pady=2)
        
        self.retry_label = ctk.CTkLabel(retry_row, text="", font=ctk.CTkFont(size=11), text_color=COLORS['warning'])
        self.retry_label.pack(side="left")
        
        self.retry_btn = ctk.CTkButton(retry_row, text="🔄 Retry ảnh lỗi", width=110, height=24, fg_color=COLORS['warning'], hover_color="#d97706", command=self._retry_failed)
        
        # Upload row (Hidden initially)
        self.upload_row = ctk.CTkFrame(self, fg_color="transparent")
        self.upload_btn = ctk.CTkButton(self.upload_row, text="🚀 DUYỆT & UPLOAD", height=32, fg_color="#3b82f6", hover_color="#2563eb", font=ctk.CTkFont(weight="bold"), command=self._do_upload)
        self.upload_btn.pack(fill="x", padx=12, pady=5)
        
        self.last_project_dir = None  # Track project dir cho retry và upload
        self.last_audio_path = None
        
        # Progress & Status
        self.status_label = ctk.CTkLabel(self, text="Status: Ready", font=ctk.CTkFont(size=11), text_color=COLORS['text_dim'])
        self.status_label.pack(fill="x", padx=12, pady=(2, 5), anchor="w")
        
        self.progress = ctk.CTkProgressBar(self, height=6, corner_radius=3)
        self.progress.pack(fill="x", padx=12, pady=(0, 12))
        self.progress.set(0)

    def _browse_files(self):
        files = filedialog.askopenfilenames(title=f"Select MP3 for {self.channel_data['name']}", filetypes=[("Audio files", "*.mp3 *.wav")])
        if files:
            self.input_files = list(files)
            self.file_count_label.configure(text=f"📂 {len(files)} files")
    
    def _scan_grok_profiles(self):
        """Scan available Grok Chrome profiles from the Profiles directory."""
        try:
            profiles_dir = str(ROOT / "tools" / "3K-Auto-Grok" / "Profiles")
            if os.path.exists(profiles_dir):
                profiles = sorted([d for d in os.listdir(profiles_dir) 
                                   if os.path.isdir(os.path.join(profiles_dir, d))])
                if profiles:
                    return profiles
        except: pass
        return ["1"]

    def _on_render_mode_change(self, choice):
        """Toggle CapMaster options visibility."""
        if choice == "CapMaster":
            self.capmaster_frame.pack(fill="x", padx=12, pady=(0, 5), after=self.render_mode_menu.master)
        else:
            self.capmaster_frame.pack_forget()
    
    def _scan_capcut_templates(self):
        """Scan CapCut Drafts folder for available templates."""
        try:
            sys.path.insert(0, str(ROOT / "tools" / "3K-CapMaster"))
            from three_k_bridge_core import auto_detect_drafts_dir, list_available_templates
            drafts_dir = auto_detect_drafts_dir()
            if drafts_dir:
                return list_available_templates(drafts_dir)
        except Exception:
            pass
        return []
    
    def _refresh_capcut_templates(self):
        """Refresh template list from CapCut Drafts."""
        templates = self._scan_capcut_templates()
        if templates:
            self.capmaster_template_menu.configure(values=templates)
            self.capmaster_template_var.set(templates[0])
        else:
            self.capmaster_template_menu.configure(values=["(Chưa có template)"])
            self.capmaster_template_var.set("(Chưa có template)")

    def _remove(self):
        self.on_remove(self)
    
    def _retry_failed(self):
        """Retry ảnh bị lỗi"""
        if not self.last_project_dir:
            return
        self.retry_btn.configure(state="disabled", text="⏳ Đang retry...")
        threading.Thread(target=self._do_retry, daemon=True).start()
    
    def _do_retry(self):
        try:
            from amvd_worker import AMVDWorker
            # Lấy settings từ parent
            orchestrator = self.winfo_toplevel()
            worker = AMVDWorker(orchestrator.settings)
            img_model = self.img_model_var.get()
            result = worker.retry_failed_images(self.last_project_dir, img_model)
            
            if result['failed']:
                self.after(0, lambda: self.retry_label.configure(text=f"⚠ Còn {len(result['failed'])} ảnh lỗi"))
                self.after(0, lambda: self.retry_btn.configure(state="normal", text="🔄 Retry ảnh lỗi"))
            else:
                self.after(0, lambda: self.retry_label.configure(text="✓ Đã retry xong!", text_color=COLORS['success']))
                self.after(0, lambda: self.retry_btn.pack_forget())
        except Exception as e:
            self.after(0, lambda: self.retry_label.configure(text=f"Lỗi retry: {e}"))
            self.after(0, lambda: self.retry_btn.configure(state="normal", text="🔄 Retry ảnh lỗi"))

    def update_status(self, status, progress=None, color=None):
        self.status_label.configure(text=f"Status: {status}")
        if color: self.status_label.configure(text_color=color)
        if progress is not None: self.progress.set(progress)
    
    def show_retry_button(self, failed_count, project_dir):
        """Hiện nút retry khi có ảnh lỗi"""
        self.last_project_dir = project_dir
        self.retry_label.configure(text=f"⚠ {failed_count} ảnh lỗi")
        self.retry_btn.pack(side="right")

    def show_upload_button(self, project_dir, audio_path):
        """Hiện nút Duyệt & Upload sau khi render xong"""
        self.last_project_dir = project_dir
        self.last_audio_path = audio_path
        self.upload_row.pack(fill="x")
        self.update_status("Chờ duyệt upload...", color="#3b82f6")

    def _do_upload(self):
        """Kích hoạt Camofox Worker để upload lên YouTube Studio"""
        if not self.last_project_dir or not self.last_audio_path:
            return
        
        self.upload_btn.configure(state="disabled", text="⏳ Đang upload...")
        orchestrator = self.winfo_toplevel()
        orchestrator.start_camofox_upload(self, self.last_project_dir, self.last_audio_path)

class LogPanel(ctk.CTkFrame):
    """Panel hiển thị logs"""
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS['bg_card'], corner_radius=12)
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(12, 8))
        ctk.CTkLabel(header, text="📋 Activity Log", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        ctk.CTkButton(header, text="Clear", width=50, height=24, fg_color=COLORS['bg_input'], hover_color=COLORS['border'], command=self.clear).pack(side="right")
        self.log_text = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=11), fg_color=COLORS['bg_input'], corner_radius=8)
        self.log_text.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def log(self, msg: str, level: str = "info"):
        ts = datetime.now().strftime("%H:%M:%S")
        prefix = {"info": "●", "success": "✓", "warning": "⚠", "error": "✗"}.get(level, "●")
        self.log_text.insert("end", f"[{ts}] {prefix} {msg}\n")
        self.log_text.see("end")

    def clear(self):
        self.log_text.delete("1.0", "end")

class RenderOrchestrator(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("3K Render Orchestrator v3")
        self.geometry("1400x900")
        self.configure(fg_color=COLORS['bg_dark'])
        
        self.config_path = ROOT / "config"
        self.load_config()
        self.tools_root = ROOT / "tools"
        
        self.styles = [
            "Anime Style", "Art Deco", "Art Nouveau", "Bauhaus", "Biomechanical", "Chibi", 
            "Cinematic Lighting", "Claymation", "Comic Book Style", "Concept Art", "Cyberpunk 2077", 
            "Dark Fantasy", "Double Exposure", "Doodle Art", "Film Noir", "Flat Design", 
            "Glitch Art", "Graffiti", "Impressionism", "Isometric", "Knolling", "Line Art", 
            "Low Poly", "Macro Photography", "Mosaic", "Oil Painting", "Paper Cut", 
            "Photorealistic", "Pixel Art", "Pop Art", "Renaissance Style", "Retro 80s", 
            "Risograph", "Stained Glass", "Steampunk", "Studio Ghibli Style", "Surrealism", 
            "Synthwave", "Ukiyo-e", "Vector Art", "Voxel Art", "Watercolor", "Wes Anderson"
        ]
        
        self.task_cards = []
        self.is_rendering = False
        
        self._build_ui()
        self.log_panel.log("Render Orchestrator v3 started", "success")
        
        # Tự động bật Camofox Server nếu chưa chạy
        threading.Thread(target=self._ensure_camofox_server, daemon=True).start()

    def _ensure_camofox_server(self):
        """Kiểm tra và khởi động Camofox Server tự động."""
        import socket
        try:
            # Kiểm tra port 9377
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                if s.connect_ex(('localhost', 9377)) == 0:
                    self.after(0, lambda: self.log_panel.log("🦊 Camofox Server đã sẵn sàng", "info"))
                    return
            
            # Nếu chưa chạy, bật file bat
            self.after(0, lambda: self.log_panel.log("🚀 Đang khởi động Camofox Server...", "warning"))
            bat_path = str(ROOT / "tools" / "camofox-browser" / "start-with-gui.bat")
            if os.path.exists(bat_path):
                # Dùng 'start' để bật cửa sổ CMD riêng biệt cho user theo dõi
                subprocess.Popen(f'start "Camofox-Server" "{bat_path}"', shell=True)
                self.after(0, lambda: self.log_panel.log("✅ Đã bật Camofox (Xem cửa sổ mới)", "success"))
            else:
                self.after(0, lambda: self.log_panel.log("❌ Không tìm thấy start-with-gui.bat", "error"))
        except Exception as e:
            self.after(0, lambda: self.log_panel.log(f"❌ Lỗi khởi động Camofox: {e}", "error"))

    def load_config(self):
        try:
            with open(self.config_path / "settings.json") as f: self.settings = json.load(f)
            with open(self.config_path / "channels.json") as f: self.channels = json.load(f).get('channels', [])
        except:
            self.settings = {}; self.channels = []

    def _ensure_channel_preset(self, channel_id):
        """Auto-create preset from default.json if channel doesn't have one yet.
        Returns the channel_id for use as --preset arg.
        """
        presets_dir = self.tools_root / "3K-Youtube-Master" / "presets"
        try:
            presets_dir.mkdir(exist_ok=True)
        except Exception as e:
            self.after(0, lambda e=e: self.log_panel.log(f"⚠ Cannot create presets dir: {e}", "warning"))
            return None
        
        preset_file = presets_dir / f"{channel_id}.json"
        default_file = presets_dir / "default.json"
        
        if not preset_file.exists():
            if default_file.exists():
                try:
                    shutil.copy2(str(default_file), str(preset_file))
                    self.after(0, lambda c=channel_id: self.log_panel.log(
                        f"📋 Auto-created preset for '{c}' from default", "info"))
                except Exception as e:
                    self.after(0, lambda e=e: self.log_panel.log(
                        f"⚠ Failed to copy default preset: {e}", "warning"))
                    return None
            else:
                self.after(0, lambda: self.log_panel.log(
                    "⚠ No default.json preset found, using base config", "warning"))
                return None
        
        return channel_id

    def _build_ui(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Left Panel: Task Management
        left = ctk.CTkFrame(main, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True)
        
        header = ctk.CTkFrame(left, fg_color="transparent")
        header.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(header, text="🚀 Render Pipeline - Đa Kênh", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")
        
        self.concurrency_var = ctk.StringVar(value="3")
        ctk.CTkLabel(header, text="Luồng song song:", font=ctk.CTkFont(size=12), text_color=COLORS['text_dim']).pack(side="right", padx=(20, 5))
        ctk.CTkOptionMenu(header, variable=self.concurrency_var, values=["1", "2", "3", "5", "8"], width=60).pack(side="right")

        self.task_scroll = ctk.CTkScrollableFrame(left, fg_color=COLORS['bg_dark'], border_width=1, border_color=COLORS['border'])
        self.task_scroll.pack(fill="both", expand=True, pady=10)
        
        footer = ctk.CTkFrame(left, fg_color="transparent")
        footer.pack(fill="x", pady=(15, 0))
        
        ctk.CTkButton(footer, text="+ Thêm Kênh Render", height=45, fg_color=COLORS['bg_card'], hover_color=COLORS['border'], command=self._add_task_card).pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.master_start_btn = ctk.CTkButton(footer, text="🚀 CHẠY TẤT CẢ (MULTITHREAD)", height=45, fg_color=COLORS['accent'], font=ctk.CTkFont(size=14, weight="bold"), command=self._start_master_render)
        self.master_start_btn.pack(side="left", expand=True, fill="x", padx=(5, 0))
        
        # Right Panel: Logs & Tools
        right = ctk.CTkFrame(main, fg_color="transparent", width=350)
        right.pack(side="right", fill="both", padx=(20, 0))
        right.pack_propagate(False)

        tools_frame = ctk.CTkFrame(right, fg_color=COLORS['bg_card'], corner_radius=12)
        tools_frame.pack(fill="x", pady=(0, 15))
        tools_inner = ctk.CTkFrame(tools_frame, fg_color="transparent")
        tools_inner.pack(fill="x", padx=15, pady=15)
        ctk.CTkLabel(tools_inner, text="🔧 Open Tools", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", pady=(0, 10))
        btns = ctk.CTkFrame(tools_inner, fg_color="transparent")
        btns.pack(fill="x")
        ctk.CTkButton(btns, text="🎨 AMVD", width=75, height=32, fg_color=COLORS['bg_input'], hover_color=COLORS['border'], command=self._open_amvd).pack(side="left", padx=(0, 4))
        ctk.CTkButton(btns, text="🎥 Grok", width=75, height=32, fg_color=COLORS['bg_input'], hover_color=COLORS['border'], command=self._open_grok).pack(side="left", padx=(0, 4))
        ctk.CTkButton(btns, text="📤 Master", width=75, height=32, fg_color=COLORS['bg_input'], hover_color=COLORS['border'], command=self._open_master).pack(side="left", padx=(0, 4))
        ctk.CTkButton(btns, text="⚙️ Config", width=75, height=32, fg_color=COLORS['bg_input'], hover_color=COLORS['border'], command=self._open_config_folder).pack(side="left", padx=(0, 4))
        ctk.CTkButton(btns, text="📅 Schedule", width=85, height=32, fg_color=COLORS['accent'], hover_color='#818cf8', command=self._open_post_manager).pack(side="left")
        
        btns2 = ctk.CTkFrame(tools_inner, fg_color="transparent")
        btns2.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(btns2, text="🎬 CapMaster", width=120, height=32, fg_color="#7c3aed", hover_color="#8b5cf6", font=ctk.CTkFont(size=12, weight="bold"), command=self._open_capmaster_dialog).pack(side="left", padx=(0, 4))
        
        self.log_panel = LogPanel(right)
        self.log_panel.pack(fill="both", expand=True)

    def _add_task_card(self):
        # Lấy danh sách tên kênh từ config
        channel_names = [ch.get('name', ch['id']) for ch in self.channels]
        
        # Nếu chưa load được config, cho nhập tự do
        if not channel_names:
            dialog = ctk.CTkInputDialog(text="Tên kênh:", title="Thêm Kênh")
            name = dialog.get_input()
            if name:
                card = RenderTaskCard(self.task_scroll, {"name": name, "id": name}, self.styles, self._remove_task_card)
                card.pack(fill="x", pady=5)
                self.task_cards.append(card)
            return

        # Popup chọn kênh
        picker = ctk.CTkToplevel(self)
        picker.title("Chọn Kênh Render")
        picker.geometry("400x300")
        picker.configure(fg_color=COLORS['bg_dark'])
        picker.transient(self)
        picker.grab_set()

        ctk.CTkLabel(picker, text="📺 Chọn kênh từ danh sách:", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=20)
        
        selected_ch = ctk.StringVar(value=channel_names[0])
        menu = ctk.CTkOptionMenu(picker, variable=selected_ch, values=channel_names, width=250)
        menu.pack(pady=10)

        def _confirm():
            name = selected_ch.get()
            # Tìm full data của kênh
            ch_data = next((c for c in self.channels if c.get('name', c['id']) == name), {"name": name, "id": name})
            card = RenderTaskCard(self.task_scroll, ch_data, self.styles, self._remove_task_card)
            card.pack(fill="x", pady=5)
            self.task_cards.append(card)
            picker.destroy()

        ctk.CTkButton(picker, text="Xác nhận", fg_color=COLORS['accent'], command=_confirm).pack(pady=30)

    def _remove_task_card(self, card):
        card.destroy()
        self.task_cards.remove(card)

    def _start_master_render(self):
        if self.is_rendering: return
        self.is_rendering = True
        self.master_start_btn.configure(state="disabled", text="⚡ ĐANG RENDER...")
        threading.Thread(target=self._master_worker, args=(int(self.concurrency_var.get()),), daemon=True).start()

    def _master_worker(self, max_threads):
        semaphore = threading.Semaphore(max_threads)
        threads = []
        for card in self.task_cards:
            if not card.input_files: continue
            t = threading.Thread(target=self._single_channel_worker, args=(card, semaphore))
            threads.append(t)
            t.start()
        for t in threads: t.join()
        self.is_rendering = False
        self.after(0, lambda: self.master_start_btn.configure(state="normal", text="🚀 CHẠY TẤT CẢ (MULTITHREAD)"))
        self.after(0, lambda: messagebox.showinfo("Hoàn tất", "Tất cả các luồng render đã hoàn thành!"))

    def _single_channel_worker(self, card, semaphore):
        with semaphore:
            try:
                self.after(0, lambda: card.update_status("Processing...", 0.1, COLORS['warning']))
                from amvd_worker import AMVDWorker
                worker = AMVDWorker(self.settings)
                style = card.style_var.get()
                img_model = card.img_model_var.get()
                auto_grok = card.auto_grok_var.get()
                total = len(card.input_files)
                all_failed = 0
                last_project_dir = None
                
                for i, path in enumerate(card.input_files):
                    self.after(0, lambda p=(i+1)/total, s=f"Vẽ ảnh {i+1}/{total}": card.update_status(s, p))
                    self.after(0, lambda p=path: self.log_panel.log(f"Đang xử lý: {Path(p).stem}", "info"))
                    seg_dur = int(card.video_duration_var.get().replace("s", ""))
                    excel_path = card.prompt_excel_var.get() or None
                    result = worker.process_audio(path, style, img_model=img_model, segment_duration=seg_dur, prompt_excel_path=excel_path)
                    
                    if result and result.get('success'):
                        last_project_dir = result.get('project_dir')
                        self.after(0, lambda d=result: self.log_panel.log(
                            f"✓ Xong: {d.get('segments', 0)} cảnh tại {d.get('project_dir', '')}", "success"
                        ))
                    else:
                        err = result.get('error', 'Unknown') if result else 'No result'
                        self.after(0, lambda e=err: self.log_panel.log(f"✗ Lỗi: {e}", "error"))
                
                # Kiểm tra ảnh lỗi
                if last_project_dir:
                    from pathlib import Path as P
                    failed_file = P(last_project_dir) / "failed_images.json"
                    if failed_file.exists():
                        import json
                        with open(failed_file, "r", encoding="utf-8") as f:
                            failed = json.load(f)
                        if failed:
                            all_failed = len(failed)
                            self.after(0, lambda c=card, n=all_failed, d=last_project_dir: c.show_retry_button(n, d))
                            self.after(0, lambda n=all_failed: self.log_panel.log(f"⚠ {n} ảnh lỗi - nhấn Retry để tạo lại", "warning"))
                
                if all_failed > 0:
                    self.after(0, lambda: card.update_status(f"Ảnh xong ({all_failed} lỗi), đang chờ Grok...", 0.6, COLORS['warning']))
                else:
                    self.after(0, lambda: card.update_status("Ảnh xong! Đang chuyển sang Grok...", 0.6, COLORS['success']))
                
                # ===== PIPELINE: AMVD → GROK =====
                print(f"\n[PIPELINE] ========== CHECK GROK PIPELINE ==========")
                print(f"[PIPELINE] auto_grok = {auto_grok}")
                print(f"[PIPELINE] last_project_dir = {last_project_dir}")
                print(f"[PIPELINE] Condition met = {bool(auto_grok and last_project_dir)}")
                
                if auto_grok and last_project_dir:
                    self.after(0, lambda: self.log_panel.log("🎥 ===== BẮT ĐẦU GROK: Tạo video từ ảnh =====", "info"))
                    self.after(0, lambda: card.update_status("🎥 Grok: Đang tạo video...", 0.65, COLORS['warning']))
                    
                    try:
                        print(f"[PIPELINE] Importing GrokHeadlessWorker...")
                        from grok_headless_worker import GrokHeadlessWorker
                        print(f"[PIPELINE] Import OK!")
                        
                        # Log callback để hiển thị tiến trình Grok trên GUI
                        def grok_log(msg, level="info"):
                            self.after(0, lambda m=msg, l=level: self.log_panel.log(f"🎥 {m}", l))
                        
                        print(f"[PIPELINE] Creating GrokHeadlessWorker...")
                        grok_worker = GrokHeadlessWorker(
                            profile_name=card.grok_profile_var.get(),
                            use_upscale=not card.super_grok_var.get(),
                            log_callback=grok_log,
                            super_mode=card.super_grok_var.get()
                        )
                        print(f"[PIPELINE] Worker created, starting process_project({last_project_dir})...")
                        
                        grok_result = grok_worker.process_project(last_project_dir)
                        print(f"[PIPELINE] Grok result: {grok_result}")
                        
                        grok_success = grok_result.get('success', 0)
                        grok_failed = grok_result.get('failed', 0)
                        grok_videos = grok_result.get('videos', [])
                        
                        if grok_failed == 0:
                            render_mode = card.render_mode_var.get()
                            
                            self.after(0, lambda s=grok_success: card.update_status(
                                f"Grok OK ({s} clips), {render_mode}...", 0.9, COLORS['warning']
                            ))
                            
                            if render_mode == "CapMaster":
                                # ===== STEP 3 (CapMaster): Inject vào CapCut Template =====
                                self.after(0, lambda: self.log_panel.log("🎬 ===== BẮT ĐẦU CAPMASTER: Inject vào CapCut Template =====", "info"))
                                try:
                                    from workers.capmaster_worker import CapMasterWorker
                                    cm_worker = CapMasterWorker(self.settings)
                                    
                                    template_name = card.capmaster_template_var.get()
                                    if not template_name or template_name == "(Chưa có template)":
                                        self.after(0, lambda: card.update_status("❌ Chưa chọn template!", color=COLORS['error']))
                                        self.after(0, lambda: self.log_panel.log("❌ CapMaster: Chưa chọn template CapCut", "error"))
                                    else:
                                        def cm_log(msg, level="info"):
                                            self.after(0, lambda m=msg, l=level: self.log_panel.log(f"🎬 {m}", l))
                                        
                                        cm_result = cm_worker.execute({
                                            'audio_path': path,
                                            'template_name': template_name,
                                            'video_path': str(Path(last_project_dir) / "videos"),
                                            'auto_lyrics': card.auto_lyrics_var.get(),
                                            'lyrics_correction': card.lyrics_correction_var.get(),
                                        }, log_callback=cm_log)
                                        
                                        if cm_result.get('success'):
                                            draft_name = cm_result.get('draft_name')
                                            self.after(0, lambda: card.update_status(
                                                "✓ CapCut Draft Tạo Xong!", 1.0, COLORS['success']
                                            ))
                                            self.after(0, lambda d=draft_name: self.log_panel.log(
                                                f"🎉 CAPCUT DRAFT SẴN SÀNG: {d}", "success"
                                            ))
                                            self.after(0, lambda: self.log_panel.log(
                                                "📌 Mở CapCut 5.9 → tìm draft mới → Export video", "info"
                                            ))
                                        else:
                                            err = cm_result.get('error', 'Unknown')
                                            self.after(0, lambda: card.update_status("CapMaster Error", 0.9, COLORS['error']))
                                            self.after(0, lambda e=err: self.log_panel.log(f"❌ CapMaster lỗi: {e}", "error"))
                                
                                except Exception as cm_err:
                                    print(f"[PIPELINE] CapMaster Error: {cm_err}")
                                    self.after(0, lambda: card.update_status("CapMaster Error", color=COLORS['error']))
                                    self.after(0, lambda e=cm_err: self.log_panel.log(f"❌ CapMaster lỗi: {e}", "error"))
                            
                            else:
                                # ===== STEP 3 (YouTube Master): Ghép clips thành video =====
                                self.after(0, lambda: self.log_panel.log("🎬 ===== BẮT ĐẦU YOUTUBE MASTER: Ghép video final =====", "info"))
                                try:
                                    from workers.youtube_worker import YouTubeWorker
                                    yt_worker = YouTubeWorker(self.settings)
                                    
                                    # Ensure channel preset exists
                                    ch_id = card.channel_data.get('id', 'unknown')
                                    preset_id = self._ensure_channel_preset(ch_id)
                                    
                                    # Metadata cho video final
                                    title = Path(path).stem
                                    output_video_dir = Path(last_project_dir) / "final_output"
                                    
                                    merge_task = {
                                        'audio_path': path,
                                        'video_path': str(Path(last_project_dir) / "videos"),
                                        'title': title,
                                        'description': f"{title} | 3K Punk Rock",
                                        'tags': ["punk", "rock", "3k"],
                                        'output_dir': str(output_video_dir),
                                        'upload': False,
                                        'preset_id': preset_id
                                    }
                                    
                                    # Progress callback: cập nhật GUI khi render
                                    def render_progress(stage, pct, _card=card):
                                        self.after(0, lambda s=stage, p=min(pct, 1.0): _card.update_status(
                                            f"🎬 {s}", 0.9 + p * 0.1, COLORS['warning']
                                        ))
                                    
                                    yt_result = yt_worker.execute(merge_task, progress_callback=render_progress)
                                    
                                    if yt_result.get('success'):
                                        final_video = yt_result.get('video_path')
                                        self.after(0, lambda: card.update_status(
                                            "✓ Video Final Xong!", 1.0, COLORS['success']
                                        ))
                                        self.after(0, lambda f=final_video: self.log_panel.log(
                                            f"🎉 VIDEO FINAL SẴN SÀNG: {os.path.basename(f)}", "success"
                                        ))
                                        
                                        # Chỉ add video final vào DB
                                        try:
                                            from modules.schedule_db import ScheduleDB
                                            db = ScheduleDB()
                                            ch_id = card.channel_data.get('id', 'unknown')
                                            db.add_video(final_video, ch_id, title=title)
                                            self.after(0, lambda: self.log_panel.log(
                                                "📅 Đã thêm video vào Post Manager", "success"
                                            ))
                                        except Exception as db_err:
                                            print(f"[PIPELINE] DB Error: {db_err}")

                                        # Hiện nút upload
                                        if card.auto_upload_var.get():
                                            self.after(0, lambda d=last_project_dir, p=path: card.show_upload_button(d, p))
                                    else:
                                        self.after(0, lambda: card.update_status("Merge Error", 0.9, COLORS['error']))
                                        self.after(0, lambda e=yt_result.get('error'): self.log_panel.log(f"❌ YouTube Master lỗi: {e}", "error"))

                                except Exception as yt_err:
                                    print(f"[PIPELINE] YT Master Error: {yt_err}")
                                    self.after(0, lambda: card.update_status("YT Error", color=COLORS['error']))
                        else:
                            self.after(0, lambda s=grok_success, f=grok_failed: card.update_status(
                                f"Xong: {s} video, {f} lỗi", 1.0, COLORS['warning']
                            ))
                            self.after(0, lambda s=grok_success, f=grok_failed: self.log_panel.log(
                                f"⚠ GROK: {s} video OK, {f} thất bại", "warning"
                            ))
                    except Exception as e:
                        import traceback
                        print(f"[PIPELINE] ❌ GROK EXCEPTION: {e}")
                        traceback.print_exc()
                        self.after(0, lambda: card.update_status("Grok Error", 0.7, COLORS['error']))
                        self.after(0, lambda e=e: self.log_panel.log(f"❌ Grok lỗi: {e}", "error"))
                elif not auto_grok:
                    print(f"[PIPELINE] auto_grok is OFF, skipping Grok")
                    # Không tích Auto Grok → chỉ vẽ ảnh xong
                    if all_failed > 0:
                        self.after(0, lambda: card.update_status(f"Ảnh xong (có {all_failed} lỗi)", 1.0, COLORS['warning']))
                    else:
                        self.after(0, lambda: card.update_status("Ảnh hoàn tất!", 1.0, COLORS['success']))
                else:
                    print(f"[PIPELINE] auto_grok=True but last_project_dir is None/empty, skipping Grok")
                
            except Exception as e:
                import traceback
                print(f"[PIPELINE] ❌ OUTER EXCEPTION: {e}")
                traceback.print_exc()
                self.after(0, lambda: card.update_status("Error", color=COLORS['error']))
                self.after(0, lambda: self.log_panel.log(f"Lỗi: {e}", "error"))

    def _open_amvd(self):
        threading.Thread(target=lambda: webbrowser.open("http://localhost:5173"), daemon=True).start()
    def _open_grok(self):
        subprocess.Popen(["python", "gui_main.py"], cwd=str(ROOT / "tools" / "3K-Auto-Grok"), shell=True)
    def _open_master(self):
        subprocess.Popen(["python", "gui_launcher.py"], cwd=str(ROOT / "tools" / "3K-Youtube-Master"), shell=True)
    def _open_config_folder(self):
        os.startfile(str(self.tools_root / "3K-Youtube-Master" / "presets"))
    def _open_post_manager(self):
        from gui.post_manager import open_post_manager
        open_post_manager(self)

    def _open_capmaster_dialog(self):
        """Standalone CapMaster dialog — inject audio/video vào CapCut template."""
        dlg = ctk.CTkToplevel(self)
        dlg.title("🎬 3K CapMaster — Standalone")
        dlg.geometry("520x560")
        dlg.configure(fg_color=COLORS['bg_dark'])
        dlg.transient(self)
        dlg.grab_set()
        
        # Header
        ctk.CTkLabel(dlg, text="🎬 CapMaster", font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(20, 5))
        ctk.CTkLabel(dlg, text="Inject audio/video vào CapCut Template", font=ctk.CTkFont(size=12), text_color=COLORS['text_dim']).pack(pady=(0, 15))
        
        form = ctk.CTkFrame(dlg, fg_color=COLORS['bg_card'], corner_radius=12)
        form.pack(fill="x", padx=20, pady=5)
        
        # Template Selection
        row1 = ctk.CTkFrame(form, fg_color="transparent")
        row1.pack(fill="x", padx=15, pady=(15, 8))
        ctk.CTkLabel(row1, text="📋 Template:", font=ctk.CTkFont(size=12), width=90, anchor="w").pack(side="left")
        
        try:
            sys.path.insert(0, str(ROOT / "tools" / "3K-CapMaster"))
            from three_k_bridge_core import auto_detect_drafts_dir, list_available_templates
            drafts_dir = auto_detect_drafts_dir()
            templates = list_available_templates(drafts_dir) if drafts_dir else []
        except Exception:
            templates = []
            drafts_dir = None
        
        tpl_var = ctk.StringVar(value=templates[0] if templates else "(Chưa có template)")
        tpl_menu = ctk.CTkOptionMenu(row1, variable=tpl_var,
            values=templates if templates else ["(Chưa có template)"],
            fg_color=COLORS['bg_input'], button_color=COLORS['border'], width=280, height=30
        )
        tpl_menu.pack(side="right")
        
        # Audio File(s)
        row2 = ctk.CTkFrame(form, fg_color="transparent")
        row2.pack(fill="x", padx=15, pady=8)
        ctk.CTkLabel(row2, text="🎵 Audio:", font=ctk.CTkFont(size=12), width=90, anchor="w").pack(side="left")
        
        audio_var = ctk.StringVar(value="")
        audio_entry = ctk.CTkEntry(row2, textvariable=audio_var, fg_color=COLORS['bg_input'],
            border_color=COLORS['border'], width=210, height=30, placeholder_text="Chọn file(s) MP3/WAV...")
        audio_entry.pack(side="left", padx=(0, 5))
        
        audio_files_list = []
        
        def _browse_audio():
            files = filedialog.askopenfilenames(
                title="Chọn file Audio",
                filetypes=[("Audio", "*.mp3 *.wav *.flac *.ogg *.m4a"), ("All", "*.*")]
            )
            if files:
                audio_files_list.clear()
                audio_files_list.extend(files)
                audio_var.set(f"{len(files)} file(s) selected")
        
        ctk.CTkButton(row2, text="Browse", width=65, height=30,
            fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
            command=_browse_audio).pack(side="right")
        
        # Video File(s) / Folder (Optional)
        row3 = ctk.CTkFrame(form, fg_color="transparent")
        row3.pack(fill="x", padx=15, pady=(8, 15))
        ctk.CTkLabel(row3, text="🎥 Video (opt):", font=ctk.CTkFont(size=12), width=90, anchor="w").pack(side="left")
        
        video_var = ctk.StringVar(value="")
        video_entry = ctk.CTkEntry(row3, textvariable=video_var, fg_color=COLORS['bg_input'],
            border_color=COLORS['border'], width=155, height=30, placeholder_text="Folder hoặc file(s)")
        video_entry.pack(side="left", padx=(0, 5))
        
        video_files_list = []
        
        def _browse_video_files():
            files = filedialog.askopenfilenames(
                title="Chọn Video/Image nền",
                filetypes=[("Media", "*.mp4 *.mov *.avi *.jpg *.png *.webm"), ("All", "*.*")]
            )
            if files:
                video_files_list.clear()
                video_files_list.extend(files)
                video_var.set(f"{len(files)} file(s)")
        
        def _browse_video_folder():
            folder = filedialog.askdirectory(title="Chọn folder chứa video/ảnh nền")
            if folder:
                video_files_list.clear()
                video_files_list.append(folder)
                video_var.set(folder)
        
        ctk.CTkButton(row3, text="Folder", width=50, height=30,
            fg_color=COLORS['bg_input'], hover_color=COLORS['border'],
            command=_browse_video_folder).pack(side="right")
        ctk.CTkButton(row3, text="Files", width=50, height=30,
            fg_color=COLORS['bg_input'], hover_color=COLORS['border'],
            command=_browse_video_files).pack(side="right", padx=(0, 4))
        
        # Auto Lyrics checkbox
        lyrics_row = ctk.CTkFrame(form, fg_color="transparent")
        lyrics_row.pack(fill="x", padx=15, pady=(0, 15))
        auto_lyrics_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            lyrics_row, text="🎤 Auto Lyrics (Whisper)",
            variable=auto_lyrics_var,
            font=ctk.CTkFont(size=12), text_color=COLORS['text_dim'],
            fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
            height=26, checkbox_width=20, checkbox_height=20
        ).pack(side="left")
        
        lyrics_correction_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            lyrics_row, text="\U0001f3b5 \u0110\u1ed1i chi\u1ebfu b\u00e0i g\u1ed1c (Gemini)",
            variable=lyrics_correction_var,
            font=ctk.CTkFont(size=12), text_color=COLORS['text_dim'],
            fg_color=COLORS['warning'], hover_color='#fbbf24',
            height=26, checkbox_width=20, checkbox_height=20
        ).pack(side="left", padx=(12, 0))
        
        # Status + Progress
        status_label = ctk.CTkLabel(dlg, text="", font=ctk.CTkFont(size=11), text_color=COLORS['text_dim'])
        status_label.pack(pady=(10, 2))
        
        progress = ctk.CTkProgressBar(dlg, height=6, corner_radius=3, width=460)
        progress.pack(pady=(0, 10))
        progress.set(0)
        
        # Results area  
        result_text = ctk.CTkTextbox(dlg, font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=COLORS['bg_card'], height=100, corner_radius=8)
        result_text.pack(fill="x", padx=20, pady=5)
        
        # Run Button
        def _run_capmaster():
            template = tpl_var.get()
            if not template or template == "(Chưa có template)":
                messagebox.showwarning("CapMaster", "Chưa chọn template CapCut!")
                return
            if not audio_files_list:
                messagebox.showwarning("CapMaster", "Chưa chọn file audio!")
                return
            
            run_btn.configure(state="disabled", text="⏳ Đang xử lý...")
            # video_files_list can contain file paths or a single folder path
            video_path = video_files_list[0] if video_files_list else None
            
            def _worker():
                try:
                    from workers.capmaster_worker import CapMasterWorker
                    cm_worker = CapMasterWorker(self.settings)
                    
                    total = len(audio_files_list)
                    ok_count = 0
                    
                    for i, audio_path in enumerate(audio_files_list):
                        dlg.after(0, lambda s=f"Processing {i+1}/{total}: {Path(audio_path).name}": status_label.configure(text=s))
                        dlg.after(0, lambda p=(i+1)/total: progress.set(p))
                        
                        def cm_log(msg, level="info"):
                            dlg.after(0, lambda m=msg: result_text.insert("end", m + "\n"))
                            dlg.after(0, lambda: result_text.see("end"))
                            self.after(0, lambda m=msg, l=level: self.log_panel.log(f"🎬 {m}", l))
                        
                        r = cm_worker.execute({
                            'audio_path': audio_path,
                            'template_name': template,
                            'video_path': video_path,
                            'drafts_dir': drafts_dir,
                            'auto_lyrics': auto_lyrics_var.get(),
                            'lyrics_correction': lyrics_correction_var.get()
                        }, log_callback=cm_log)
                        
                        if r.get('success'):
                            ok_count += 1
                            dlg.after(0, lambda d=r.get('draft_name'): result_text.insert("end", f"✅ {d}\n"))
                        else:
                            dlg.after(0, lambda e=r.get('error'): result_text.insert("end", f"❌ {e}\n"))
                        dlg.after(0, lambda: result_text.see("end"))
                    
                    dlg.after(0, lambda: status_label.configure(text=f"✅ Xong! {ok_count}/{total} drafts tạo thành công"))
                    dlg.after(0, lambda: progress.set(1.0))
                    dlg.after(0, lambda: run_btn.configure(state="normal", text="🚀 CHẠY CAPMASTER"))
                    self.after(0, lambda c=ok_count, t=total: self.log_panel.log(
                        f"🎬 CapMaster standalone: {c}/{t} drafts OK", "success" if c == t else "warning"
                    ))
                except Exception as e:
                    dlg.after(0, lambda: status_label.configure(text=f"❌ Lỗi: {e}"))
                    dlg.after(0, lambda: run_btn.configure(state="normal", text="🚀 CHẠY CAPMASTER"))
                    self.after(0, lambda e=e: self.log_panel.log(f"❌ CapMaster lỗi: {e}", "error"))
            
            threading.Thread(target=_worker, daemon=True).start()
        
        run_btn = ctk.CTkButton(dlg, text="🚀 CHẠY CAPMASTER", height=42,
            fg_color="#7c3aed", hover_color="#8b5cf6",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=_run_capmaster)
        run_btn.pack(fill="x", padx=20, pady=(10, 20))

    def start_camofox_upload(self, card, project_dir, audio_path):
        """Upload video lên YouTube qua Camofox browser automation"""
        def _run():
            try:
                from workers.camofox_worker import CamofoxUploader
                
                # Config
                camofox_cfg = self.settings.get("camofox", {})
                server_url = camofox_cfg.get("server_url", "http://localhost:9377")
                upload_timeout = camofox_cfg.get("upload_timeout", 300)
                
                # Channel info
                ch_data = card.channel_data
                # [FIX] Đảm bảo dùng 'id' chuẩn (như riot-track-lab) thay vì tên hiển thị có dấu cách
                channel_id = ch_data.get("id", "default")
                # Fallback identity cho Camofox
                camofox_id = ch_data.get("camofox_identity_id", channel_id)
                yt_channel_id = ch_data.get("youtube_channel_id", "")
                
                # Tìm video output
                # Thứ tự ưu tiên: final_output > root project_dir > videos folder
                video_files = []
                
                final_out_dir = Path(project_dir) / "final_output"
                if final_out_dir.exists():
                    video_files = list(final_out_dir.glob("*.mp4"))
                
                if not video_files:
                    # Fallback: tìm trong project_dir
                    video_files = list(Path(project_dir).glob("*.mp4"))
                
                if not video_files:
                    # Fallback: videos folder (các clips lẻ)
                    video_dir = Path(project_dir) / "videos"
                    video_files = list(video_dir.glob("*.mp4")) if video_dir.exists() else []
                
                if not video_files:
                    self.after(0, lambda: self.log_panel.log("❌ Không tìm thấy file MP4!", "error"))
                    self.after(0, lambda: card.update_status("Không có video!", color=COLORS['error']))
                    self.after(0, lambda: card.upload_btn.configure(text="🚀 THỬ LẠI", state="normal"))
                    return
                
                # Sắp xếp để lấy file mới nhất
                video_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
                video_path = str(video_files[0])
                
                # Tìm thumbnail (nếu có)
                thumb_files = list(Path(project_dir).glob("*.jpg")) + list(Path(project_dir).glob("*.png"))
                thumbnail_path = str(thumb_files[0]) if thumb_files else None
                
                # Metadata
                title = Path(audio_path).stem
                metadata = {
                    "title": title,
                    "description": f"{title} | 3K Music",
                    "tags": [ch_data.get("style", "music"), "remix", "3k"],
                    "visibility": "PUBLIC"
                }
                
                # Log callback → GUI
                def log_cb(msg):
                    self.after(0, lambda m=msg: self.log_panel.log(m))
                
                self.after(0, lambda: self.log_panel.log(f"🦊 Camofox upload: {title}", "info"))
                self.after(0, lambda: card.update_status("Camofox: Đang khởi tạo...", 0.1, COLORS['accent']))
                
                # Upload
                uploader = CamofoxUploader(
                    camofox_url=server_url,
                    log_callback=log_cb
                )
                
                result = uploader.upload_video(
                    channel_id=channel_id,
                    video_path=video_path,
                    thumbnail_path=thumbnail_path,
                    metadata=metadata,
                    visibility=metadata.get("visibility", "PUBLIC"),
                    youtube_channel_id=yt_channel_id,
                    wait_copyright=True
                )
                
                if result.get("success"):
                    vid_id = result.get("video_id", "")
                    self.after(0, lambda: self.log_panel.log(f"✅ Upload thành công! Video ID: {vid_id}", "success"))
                    self.after(0, lambda: card.update_status("Upload thành công!", 1.0, COLORS['success']))
                    self.after(0, lambda: card.upload_btn.configure(text="✓ ĐÃ UPLOAD", state="disabled"))
                else:
                    msg = result.get("message", "Unknown error")
                    self.after(0, lambda m=msg: self.log_panel.log(f"❌ Upload thất bại: {m}", "error"))
                    self.after(0, lambda: card.update_status("Upload lỗi!", color=COLORS['error']))
                    self.after(0, lambda: card.upload_btn.configure(text="🚀 THỬ LẠI", state="normal"))
                    
            except Exception as e:
                self.after(0, lambda e=e: self.log_panel.log(f"❌ Lỗi Camofox upload: {e}", "error"))
                self.after(0, lambda: card.update_status("Upload Error", color=COLORS['error']))
                self.after(0, lambda: card.upload_btn.configure(text="🚀 THỬ LẠI", state="normal"))

        threading.Thread(target=_run, daemon=True).start()

if __name__ == "__main__":
    app = RenderOrchestrator()
    app.mainloop()
