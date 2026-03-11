"""
3K Orchestrator - Modern GUI
Dark theme, dễ dùng, quản lý 20 kênh
"""
import customtkinter as ctk
from tkinter import filedialog, messagebox
import threading
import json
import sys
import os
from pathlib import Path
from datetime import datetime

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

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "workers"))
sys.path.insert(0, str(Path(__file__).parent.parent / "task_queue"))

# Theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Colors
COLORS = {
    'bg_dark': '#0f0f0f',
    'bg_card': '#1a1a1a',
    'bg_hover': '#252525',
    'accent': '#6366f1',      # Indigo
    'accent_hover': '#818cf8',
    'success': '#22c55e',
    'warning': '#f59e0b',
    'error': '#ef4444',
    'text': '#ffffff',
    'text_dim': '#9ca3af',
    'border': '#2d2d2d'
}

class ChannelCard(ctk.CTkFrame):
    """Card hiển thị 1 kênh"""
    def __init__(self, parent, channel_data: dict, on_run_callback):
        super().__init__(parent, fg_color=COLORS['bg_card'], corner_radius=12)
        
        self.channel = channel_data
        self.on_run = on_run_callback
        
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=(15, 5))
        
        # Status indicator
        status_color = COLORS['success'] if channel_data.get('enabled', True) else COLORS['text_dim']
        self.status_dot = ctk.CTkLabel(header, text="●", text_color=status_color, font=("", 16))
        self.status_dot.pack(side="left")
        
        # Channel name
        ctk.CTkLabel(
            header, 
            text=channel_data['name'],
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS['text']
        ).pack(side="left", padx=(8, 0))
        
        # Style badge
        style = channel_data.get('style', 'Unknown')
        ctk.CTkLabel(
            header,
            text=style,
            font=ctk.CTkFont(size=11),
            text_color=COLORS['accent'],
            fg_color=COLORS['bg_hover'],
            corner_radius=6,
            padx=8,
            pady=2
        ).pack(side="right")
        
        # Stats row
        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.pack(fill="x", padx=15, pady=5)
        
        self.stats_label = ctk.CTkLabel(
            stats,
            text="Videos: 0 | Pending: 0 | Failed: 0",
            font=ctk.CTkFont(size=12),
            text_color=COLORS['text_dim']
        )
        self.stats_label.pack(side="left")
        
        # Progress bar
        self.progress = ctk.CTkProgressBar(self, height=4, corner_radius=2)
        self.progress.pack(fill="x", padx=15, pady=5)
        self.progress.set(0)
        
        # Buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=15, pady=(5, 15))
        
        # Run button
        self.run_btn = ctk.CTkButton(
            btn_frame,
            text="▶ Run",
            width=80,
            height=32,
            fg_color=COLORS['accent'],
            hover_color=COLORS['accent_hover'],
            command=self._on_run_click
        )
        self.run_btn.pack(side="left")
        
        # Auto button
        self.auto_btn = ctk.CTkButton(
            btn_frame,
            text="🔄 Auto",
            width=80,
            height=32,
            fg_color=COLORS['bg_hover'],
            hover_color=COLORS['border'],
            command=self._on_auto_click
        )
        self.auto_btn.pack(side="left", padx=(8, 0))
        
        # Settings button
        ctk.CTkButton(
            btn_frame,
            text="⚙",
            width=32,
            height=32,
            fg_color=COLORS['bg_hover'],
            hover_color=COLORS['border'],
            command=self._on_settings_click
        ).pack(side="right")
    
    def _on_run_click(self):
        self.on_run(self.channel['id'], 'run')
    
    def _on_auto_click(self):
        self.on_run(self.channel['id'], 'auto')
    
    def _on_settings_click(self):
        # TODO: Open settings dialog
        pass
    
    def update_stats(self, completed=0, pending=0, failed=0):
        self.stats_label.configure(
            text=f"Videos: {completed} | Pending: {pending} | Failed: {failed}"
        )
        total = completed + pending + failed
        if total > 0:
            self.progress.set(completed / total)
    
    def set_running(self, running: bool):
        if running:
            self.run_btn.configure(text="⏹ Stop", fg_color=COLORS['warning'])
            self.status_dot.configure(text_color=COLORS['warning'])
        else:
            self.run_btn.configure(text="▶ Run", fg_color=COLORS['accent'])
            self.status_dot.configure(text_color=COLORS['success'])


class LogPanel(ctk.CTkFrame):
    """Panel hiển thị logs"""
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS['bg_card'], corner_radius=12)
        
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=(15, 10))
        
        ctk.CTkLabel(
            header,
            text="📋 Activity Log",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(side="left")
        
        ctk.CTkButton(
            header,
            text="Clear",
            width=60,
            height=28,
            fg_color=COLORS['bg_hover'],
            hover_color=COLORS['border'],
            command=self.clear
        ).pack(side="right")
        
        # Log text
        self.log_text = ctk.CTkTextbox(
            self,
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=COLORS['bg_dark'],
            text_color=COLORS['text_dim'],
            corner_radius=8
        )
        self.log_text.pack(fill="both", expand=True, padx=15, pady=(0, 15))
    
    def log(self, message: str, level: str = "info"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # Color by level
        prefix = {
            'info': '●',
            'success': '✓',
            'warning': '⚠',
            'error': '✗'
        }.get(level, '●')
        
        self.log_text.insert("end", f"[{timestamp}] {prefix} {message}\n")
        self.log_text.see("end")
    
    def clear(self):
        self.log_text.delete("1.0", "end")


class QuickActions(ctk.CTkFrame):
    """Panel quick actions"""
    def __init__(self, parent, callbacks: dict):
        super().__init__(parent, fg_color=COLORS['bg_card'], corner_radius=12)
        
        self.callbacks = callbacks
        
        # Header
        ctk.CTkLabel(
            self,
            text="⚡ Quick Actions",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=15, pady=(15, 10))
        
        # Buttons grid
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=15, pady=(0, 15))
        
        # Row 1
        row1 = ctk.CTkFrame(btn_frame, fg_color="transparent")
        row1.pack(fill="x", pady=2)
        
        ctk.CTkButton(
            row1, text="🔍 Find Trending", height=36,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=lambda: callbacks.get('trending', lambda: None)()
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        
        ctk.CTkButton(
            row1, text="📂 Select Audio", height=36,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=lambda: callbacks.get('select_audio', lambda: None)()
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))
        
        # Row 2
        row2 = ctk.CTkFrame(btn_frame, fg_color="transparent")
        row2.pack(fill="x", pady=2)
        
        ctk.CTkButton(
            row2, text="🎵 Open Suno", height=36,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=lambda: callbacks.get('open_suno', lambda: None)()
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        
        ctk.CTkButton(
            row2, text="📤 Upload Queue", height=36,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=lambda: callbacks.get('upload_queue', lambda: None)()
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))


class PipelinePanel(ctk.CTkFrame):
    """Panel hiển thị pipeline hiện tại"""
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS['bg_card'], corner_radius=12)
        
        # Header
        ctk.CTkLabel(
            self,
            text="🎬 Current Pipeline",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(anchor="w", padx=15, pady=(15, 10))
        
        # Steps
        self.steps_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.steps_frame.pack(fill="x", padx=15, pady=(0, 15))
        
        self.step_labels = {}
        steps = [
            ("trending", "🔍 Trending"),
            ("suno", "🎵 Suno Remix"),
            ("grok", "🎥 Grok Video"),
            ("youtube", "📤 YouTube")
        ]
        
        for i, (key, label) in enumerate(steps):
            step_frame = ctk.CTkFrame(self.steps_frame, fg_color="transparent")
            step_frame.pack(fill="x", pady=4)
            
            # Step indicator
            indicator = ctk.CTkLabel(
                step_frame,
                text="○",
                font=ctk.CTkFont(size=14),
                text_color=COLORS['text_dim'],
                width=20
            )
            indicator.pack(side="left")
            
            # Step label
            lbl = ctk.CTkLabel(
                step_frame,
                text=label,
                font=ctk.CTkFont(size=13),
                text_color=COLORS['text_dim']
            )
            lbl.pack(side="left", padx=(5, 0))
            
            # Status
            status = ctk.CTkLabel(
                step_frame,
                text="",
                font=ctk.CTkFont(size=12),
                text_color=COLORS['text_dim']
            )
            status.pack(side="right")
            
            self.step_labels[key] = {
                'indicator': indicator,
                'label': lbl,
                'status': status
            }
    
    def set_step(self, step_key: str, status: str = "running"):
        """Update step status: pending, running, done, error"""
        for key, widgets in self.step_labels.items():
            if key == step_key:
                if status == "running":
                    widgets['indicator'].configure(text="◉", text_color=COLORS['warning'])
                    widgets['label'].configure(text_color=COLORS['text'])
                    widgets['status'].configure(text="Running...", text_color=COLORS['warning'])
                elif status == "done":
                    widgets['indicator'].configure(text="●", text_color=COLORS['success'])
                    widgets['label'].configure(text_color=COLORS['success'])
                    widgets['status'].configure(text="✓ Done", text_color=COLORS['success'])
                elif status == "error":
                    widgets['indicator'].configure(text="●", text_color=COLORS['error'])
                    widgets['label'].configure(text_color=COLORS['error'])
                    widgets['status'].configure(text="✗ Failed", text_color=COLORS['error'])
            elif status == "running":
                # Reset others to pending
                pass
    
    def reset(self):
        for widgets in self.step_labels.values():
            widgets['indicator'].configure(text="○", text_color=COLORS['text_dim'])
            widgets['label'].configure(text_color=COLORS['text_dim'])
            widgets['status'].configure(text="")


class OrchestratorGUI(ctk.CTk):
    """Main application window"""
    
    def __init__(self):
        super().__init__()
        
        # Window config
        self.title("3K Orchestrator")
        self.geometry("1400x900")
        self.configure(fg_color=COLORS['bg_dark'])
        
        # Load config
        self.config_path = Path(__file__).parent.parent / "config"
        self.load_config()
        
        # Selected audio
        self.selected_audio = None
        self.current_channel = None
        
        # Build UI
        self._build_ui()
        
        # Log startup
        self.log_panel.log("3K Orchestrator started", "success")
        self.log_panel.log(f"Loaded {len(self.channels)} channels")
    
    def load_config(self):
        with open(self.config_path / "channels.json") as f:
            self.channels_config = json.load(f)
        self.channels = self.channels_config.get('channels', [])
        
        with open(self.config_path / "settings.json") as f:
            self.settings = json.load(f)
    
    def _build_ui(self):
        # Main container
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Header
        self._build_header(main)
        
        # Content area
        content = ctk.CTkFrame(main, fg_color="transparent")
        content.pack(fill="both", expand=True, pady=(20, 0))
        
        # Left panel - Channels
        left = ctk.CTkFrame(content, fg_color="transparent", width=900)
        left.pack(side="left", fill="both", expand=True)
        left.pack_propagate(False)
        
        # Channels header
        ch_header = ctk.CTkFrame(left, fg_color="transparent")
        ch_header.pack(fill="x", pady=(0, 10))
        
        ctk.CTkLabel(
            ch_header,
            text="📺 Channels",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(side="left")
        
        ctk.CTkButton(
            ch_header,
            text="+ Add Channel",
            width=120,
            height=32,
            fg_color=COLORS['accent'],
            hover_color=COLORS['accent_hover'],
            command=self._add_channel
        ).pack(side="right")
        
        # Scrollable channel cards
        self.channels_scroll = ctk.CTkScrollableFrame(
            left,
            fg_color="transparent",
            corner_radius=0
        )
        self.channels_scroll.pack(fill="both", expand=True)
        
        # Create channel cards in grid
        self.channel_cards = {}
        for i, channel in enumerate(self.channels):
            card = ChannelCard(
                self.channels_scroll,
                channel,
                self._on_channel_action
            )
            card.grid(row=i//2, column=i%2, padx=8, pady=8, sticky="nsew")
            self.channel_cards[channel['id']] = card
        
        # Configure grid
        self.channels_scroll.columnconfigure(0, weight=1)
        self.channels_scroll.columnconfigure(1, weight=1)
        
        # Right panel
        right = ctk.CTkFrame(content, fg_color="transparent", width=400)
        right.pack(side="right", fill="both", padx=(20, 0))
        right.pack_propagate(False)
        
        # Pipeline panel
        self.pipeline_panel = PipelinePanel(right)
        self.pipeline_panel.pack(fill="x", pady=(0, 15))
        
        # Quick actions
        self.quick_actions = QuickActions(right, {
            'trending': self._find_trending,
            'select_audio': self._select_audio,
            'open_suno': self._open_suno,
            'upload_queue': self._show_upload_queue
        })
        self.quick_actions.pack(fill="x", pady=(0, 15))
        
        # Log panel
        self.log_panel = LogPanel(right)
        self.log_panel.pack(fill="both", expand=True)
    
    def _build_header(self, parent):
        header = ctk.CTkFrame(parent, fg_color="transparent", height=60)
        header.pack(fill="x")
        header.pack_propagate(False)
        
        # Logo/Title
        ctk.CTkLabel(
            header,
            text="🎸 3K Orchestrator",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color=COLORS['text']
        ).pack(side="left")
        
        # Status badge
        self.status_badge = ctk.CTkLabel(
            header,
            text="● Ready",
            font=ctk.CTkFont(size=13),
            text_color=COLORS['success'],
            fg_color=COLORS['bg_card'],
            corner_radius=8,
            padx=12,
            pady=4
        )
        self.status_badge.pack(side="left", padx=(20, 0))
        
        # Right side buttons
        btn_frame = ctk.CTkFrame(header, fg_color="transparent")
        btn_frame.pack(side="right")
        
        ctk.CTkButton(
            btn_frame,
            text="⚙ Settings",
            width=100,
            height=36,
            fg_color=COLORS['bg_card'],
            hover_color=COLORS['bg_hover'],
            command=self._open_settings
        ).pack(side="left", padx=(0, 10))
        
        # Run All button
        ctk.CTkButton(
            btn_frame,
            text="🚀 Run All",
            width=100,
            height=36,
            fg_color=COLORS['accent'],
            hover_color=COLORS['accent_hover'],
            command=self._run_all
        ).pack(side="left")
    
    # === Callbacks ===
    
    def _on_channel_action(self, channel_id: str, action: str):
        self.current_channel = channel_id
        channel = next((c for c in self.channels if c['id'] == channel_id), None)
        
        if action == 'run':
            if not self.selected_audio:
                # Ask for audio file
                self._select_audio()
                if not self.selected_audio:
                    return
            
            self.log_panel.log(f"Starting {channel['name']} with audio: {Path(self.selected_audio).name}")
            self._run_pipeline(channel_id, self.selected_audio)
        
        elif action == 'auto':
            self.log_panel.log(f"Starting AUTO mode for {channel['name']}")
            self._run_auto(channel_id)
    
    def _select_audio(self):
        file = filedialog.askopenfilename(
            title="Select Audio File",
            filetypes=[("Audio files", "*.mp3 *.wav *.flac *.m4a"), ("All files", "*.*")],
            initialdir=self.settings['paths'].get('trending_output', '')
        )
        if file:
            self.selected_audio = file
            self.log_panel.log(f"Selected: {Path(file).name}", "success")
    
    def _find_trending(self):
        dialog = ctk.CTkInputDialog(
            text="Enter search query:",
            title="Find Trending Audio"
        )
        query = dialog.get_input()
        
        if query:
            self.log_panel.log(f"Searching: {query}")
            # Run in thread
            threading.Thread(target=self._search_trending, args=(query,), daemon=True).start()
    
    def _search_trending(self, query: str):
        try:
            from trending_worker import TrendingWorker
            worker = TrendingWorker(self.settings)
            
            self.pipeline_panel.set_step('trending', 'running')
            
            result = worker.execute({
                'query': query,
                'count': 3,
                'auto_download': True
            })
            
            if result.get('success'):
                self.pipeline_panel.set_step('trending', 'done')
                self.log_panel.log(f"Downloaded {result['count']} files", "success")
                if result.get('files'):
                    self.selected_audio = result['files'][0]
                    self.log_panel.log(f"Auto-selected: {Path(self.selected_audio).name}")
            else:
                self.pipeline_panel.set_step('trending', 'error')
                self.log_panel.log(f"Search failed: {result.get('error')}", "error")
                
        except Exception as e:
            self.log_panel.log(f"Error: {e}", "error")
    
    def _run_pipeline(self, channel_id: str, audio_path: str):
        """Run full pipeline in background thread"""
        card = self.channel_cards.get(channel_id)
        if card:
            card.set_running(True)
        
        self.status_badge.configure(text="● Running", text_color=COLORS['warning'])
        self.pipeline_panel.reset()
        
        threading.Thread(
            target=self._pipeline_thread,
            args=(channel_id, audio_path),
            daemon=True
        ).start()
    
    def _pipeline_thread(self, channel_id: str, audio_path: str):
        """Pipeline execution in background"""
        try:
            from orchestrator import Orchestrator
            orch = Orchestrator()
            
            # Run
            success, task_id = orch.run_channel(channel_id, audio_path)
            
            # Update UI from main thread
            self.after(0, lambda: self._pipeline_complete(channel_id, success, task_id))
            
        except Exception as e:
            self.after(0, lambda: self.log_panel.log(f"Pipeline error: {e}", "error"))
    
    def _pipeline_complete(self, channel_id: str, success: bool, task_id: str):
        card = self.channel_cards.get(channel_id)
        if card:
            card.set_running(False)
        
        if success:
            self.status_badge.configure(text="● Ready", text_color=COLORS['success'])
            self.log_panel.log(f"Pipeline completed: {task_id}", "success")
        else:
            self.status_badge.configure(text="● Error", text_color=COLORS['error'])
            self.log_panel.log(f"Pipeline failed: {task_id}", "error")
    
    def _run_auto(self, channel_id: str):
        """Run full auto mode (trending -> upload)"""
        card = self.channel_cards.get(channel_id)
        if card:
            card.set_running(True)
        
        self.status_badge.configure(text="● Auto Running", text_color=COLORS['warning'])
        self.pipeline_panel.reset()
        
        threading.Thread(
            target=self._auto_thread,
            args=(channel_id,),
            daemon=True
        ).start()
    
    def _auto_thread(self, channel_id: str):
        try:
            from orchestrator import Orchestrator
            orch = Orchestrator()
            
            channel = next((c for c in self.channels if c['id'] == channel_id), {})
            query = f"{channel.get('style', 'music')} trending"
            
            success, task_id = orch.run_auto(channel_id, query)
            
            self.after(0, lambda: self._pipeline_complete(channel_id, success, task_id))
            
        except Exception as e:
            self.after(0, lambda: self.log_panel.log(f"Auto error: {e}", "error"))
    
    def _run_all(self):
        messagebox.showinfo("Run All", "This will run all enabled channels sequentially.\nFeature coming soon!")
    
    def _open_suno(self):
        suno_path = self.settings['paths'].get('suno_tool')
        if suno_path:
            os.startfile(Path(suno_path) / "app.py")
    
    def _show_upload_queue(self):
        messagebox.showinfo("Upload Queue", "Upload queue viewer coming soon!")
    
    def _add_channel(self):
        messagebox.showinfo("Add Channel", "Channel editor coming soon!")
    
    def _open_settings(self):
        messagebox.showinfo("Settings", "Settings editor coming soon!")


def main():
    app = OrchestratorGUI()
    app.mainloop()


if __name__ == "__main__":
    main()
