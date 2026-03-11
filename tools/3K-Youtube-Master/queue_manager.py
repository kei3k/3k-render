#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Queue Manager - Main entry point for the video processing tool.
Manages multiple render jobs with individual settings.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import os
import uuid
import subprocess
import sys
import threading
from datetime import datetime

JOBS_PATH = 'jobs.json'
CONFIG_PATH = 'config.json'

class QueueManager:
    def __init__(self, root):
        self.root = root
        self.root.title("🎬 Video Render Queue Manager")
        self.root.geometry("900x600")
        
        self.jobs = self.load_jobs()
        self.job_frames = {}
        self.running_processes = {}
        
        self._build_ui()
        self._refresh_job_list()
    
    def load_jobs(self):
        if os.path.exists(JOBS_PATH):
            with open(JOBS_PATH, 'r', encoding='utf-8') as f:
                return json.load(f).get('jobs', [])
        return []
    
    def save_jobs(self):
        # Filter out internal keys (starting with _) before saving
        clean_jobs = []
        for job in self.jobs:
            clean_job = {k: v for k, v in job.items() if not k.startswith('_')}
            clean_jobs.append(clean_job)
        with open(JOBS_PATH, 'w', encoding='utf-8') as f:
            json.dump({'jobs': clean_jobs}, f, indent=2, ensure_ascii=False)
    
    def _build_ui(self):
        # Header
        header = ttk.Frame(self.root, padding=10)
        header.pack(fill=tk.X)
        
        ttk.Label(header, text="🎬 Video Render Queue", font=("Segoe UI", 16, "bold")).pack(side=tk.LEFT)
        ttk.Button(header, text="➕ Add New Job", command=self.add_new_job).pack(side=tk.RIGHT, padx=5)
        ttk.Button(header, text="▶ Render All", command=self.render_all).pack(side=tk.RIGHT, padx=5)
        
        # Separator
        ttk.Separator(self.root, orient='horizontal').pack(fill=tk.X, pady=5)
        
        # Job List Container with Scrollbar
        container = ttk.Frame(self.root)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        canvas = tk.Canvas(container, highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.job_list_frame = ttk.Frame(canvas)
        
        self.job_list_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.job_list_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Mouse wheel scroll
        def on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", on_mousewheel)
        
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Status Bar
        self.status_bar = ttk.Label(self.root, text="Ready", relief=tk.SUNKEN, anchor='w', padding=5)
        self.status_bar.pack(fill=tk.X, side=tk.BOTTOM)
    
    def _refresh_job_list(self):
        # Clear existing frames
        for widget in self.job_list_frame.winfo_children():
            widget.destroy()
        self.job_frames.clear()
        
        if not self.jobs:
            ttk.Label(self.job_list_frame, text="No jobs yet. Click '➕ Add New Job' to get started.", 
                     foreground="gray", font=("Segoe UI", 11)).pack(pady=50)
            return
        
        for idx, job in enumerate(self.jobs):
            self._create_job_row(idx, job)
    
    def _create_job_row(self, idx, job):
        frame = ttk.LabelFrame(self.job_list_frame, text=f"Job #{idx+1}: {job.get('name', 'Unnamed')}", padding=10)
        frame.pack(fill=tk.X, pady=5, padx=5)
        
        # Info Row
        info_frame = ttk.Frame(frame)
        info_frame.pack(fill=tk.X)
        
        video_name = os.path.basename(job.get('video', 'Not set'))
        music_name = os.path.basename(job.get('music', 'Not set'))
        ttk.Label(info_frame, text=f"📹 {video_name}  |  🎵 {music_name}", foreground="#555").pack(side=tk.LEFT)
        
        status = job.get('status', 'ready')
        status_colors = {'ready': 'blue', 'rendering': 'orange', 'completed': 'green', 'error': 'red'}
        status_label = ttk.Label(info_frame, text=f"Status: {status.upper()}", foreground=status_colors.get(status, 'black'))
        status_label.pack(side=tk.RIGHT)
        job['_status_label'] = status_label
        
        # Buttons Row
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(5, 0))
        
        ttk.Button(btn_frame, text="⚙️ Setup", command=lambda j=job: self.open_settings(j)).pack(side=tk.LEFT, padx=2)
        
        if status == 'ready':
            ttk.Button(btn_frame, text="▶ Render", command=lambda j=job: self.start_render(j)).pack(side=tk.LEFT, padx=2)
        elif status == 'rendering':
            ttk.Button(btn_frame, text="⏹ Stop", command=lambda j=job: self.stop_render(j)).pack(side=tk.LEFT, padx=2)
        elif status == 'completed':
            ttk.Button(btn_frame, text="📁 Open Output", command=lambda j=job: self.open_output(j)).pack(side=tk.LEFT, padx=2)
            ttk.Button(btn_frame, text="🔄 Re-render", command=lambda j=job: self.start_render(j)).pack(side=tk.LEFT, padx=2)
        
        ttk.Button(btn_frame, text="🗑️ Remove", command=lambda j=job, i=idx: self.remove_job(i)).pack(side=tk.RIGHT, padx=2)
        
        self.job_frames[job['id']] = frame
    
    def add_new_job(self):
        job = {
            'id': str(uuid.uuid4())[:8],
            'name': f'Job_{datetime.now().strftime("%H%M%S")}',
            'video': '',
            'music': '',
            'lyrics': '',
            'auto_lyrics': True,
            'preset': '',
            'status': 'ready',
            'settings': {}
        }
        self.jobs.append(job)
        self.save_jobs()
        self._refresh_job_list()
        self.open_settings(job)
    
    def open_settings(self, job):
        # Open full settings window (gui_launcher.py) 
        # First save the video/music paths to config.json so gui_launcher can load them
        self._update_config_for_job(job)
        
        # Launch gui_launcher.py (it will read config.json and update it)
        # Run in subprocess and wait for it to close
        def run_settings():
            try:
                process = subprocess.Popen([sys.executable, "gui_launcher.py", "--save-only"], 
                                          creationflags=subprocess.CREATE_NEW_CONSOLE)
                process.wait()
                
                # After gui_launcher closes, update job from config
                self._sync_job_from_config(job)
                self.root.after(0, lambda: self.on_settings_saved(job))
            except Exception as e:
                print(f"Settings error: {e}")
        
        threading.Thread(target=run_settings, daemon=True).start()
        self.status_bar.config(text=f"Opening full settings for {job.get('name', 'job')}... Close the settings window when done.")
    
    def _update_config_for_job(self, job):
        """Update config.json with job's video/music paths before opening gui_launcher."""
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # Update paths
            if 'paths' not in config:
                config['paths'] = {}
            config['paths']['video_source'] = job.get('video', '')
            config['paths']['music_file'] = job.get('music', '')
            config['paths']['lyrics_file'] = job.get('lyrics', '')
            config['auto_lyric_recognition'] = job.get('auto_lyrics', True)
            
            with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error updating config: {e}")
    
    def _sync_job_from_config(self, job):
        """Sync job data from config.json after gui_launcher closes."""
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # Get paths back from config
            paths = config.get('paths', {})
            job['video'] = paths.get('video_source', job.get('video', ''))
            job['music'] = paths.get('music_file', job.get('music', ''))
            job['lyrics'] = paths.get('lyrics_file', job.get('lyrics', ''))
            job['auto_lyrics'] = config.get('auto_lyric_recognition', True)
        except Exception as e:
            print(f"Error syncing from config: {e}")
    
    def on_settings_saved(self, job):
        self.save_jobs()
        self._refresh_job_list()
        self.status_bar.config(text=f"Settings saved for {job.get('name', 'job')}")
    
    def remove_job(self, idx):
        if messagebox.askyesno("Remove Job", "Are you sure you want to remove this job?"):
            del self.jobs[idx]
            self.save_jobs()
            self._refresh_job_list()
    
    def start_render(self, job):
        if not job.get('video') or not job.get('music'):
            messagebox.showerror("Missing Input", "Please set Video and Music files in job settings.")
            return
        
        job['status'] = 'rendering'
        self.save_jobs()
        self._refresh_job_list()
        
        def run_render():
            try:
                cmd = [
                    sys.executable, "main.py",
                    "--video", job['video'],
                    "--music", job['music']
                ]
                
                if not job.get('auto_lyrics', True) and job.get('lyrics'):
                    cmd.extend(["--lyrics", job['lyrics']])
                
                # Pass channel preset if configured
                if job.get('preset'):
                    cmd.extend(["--preset", job['preset']])
                
                # Run in subprocess
                process = subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE)
                self.running_processes[job['id']] = process
                process.wait()
                
                if process.returncode == 0:
                    job['status'] = 'completed'
                else:
                    job['status'] = 'error'
                    
            except Exception as e:
                job['status'] = 'error'
                print(f"Render error: {e}")
            finally:
                if job['id'] in self.running_processes:
                    del self.running_processes[job['id']]
                self.root.after(0, lambda: self.save_jobs())
                self.root.after(0, lambda: self._refresh_job_list())
        
        threading.Thread(target=run_render, daemon=True).start()
    
    def stop_render(self, job):
        if job['id'] in self.running_processes:
            self.running_processes[job['id']].terminate()
            job['status'] = 'ready'
            self.save_jobs()
            self._refresh_job_list()
    
    def render_all(self):
        ready_jobs = [j for j in self.jobs if j.get('status') == 'ready']
        if not ready_jobs:
            messagebox.showinfo("No Jobs", "No ready jobs to render.")
            return
        
        for job in ready_jobs:
            self.start_render(job)
    
    def open_output(self, job):
        output_dir = 'output'
        if os.path.exists(output_dir):
            os.startfile(output_dir)


class SettingsPopup(tk.Toplevel):
    """Popup window for configuring job settings."""
    
    def __init__(self, parent, job, on_save_callback):
        super().__init__(parent)
        self.job = job
        self.on_save = on_save_callback
        
        self.title(f"⚙️ Settings - {job.get('name', 'Job')}")
        self.geometry("950x800")
        self.transient(parent)
        self.grab_set()
        
        # Variables
        self.name_var = tk.StringVar(value=job.get('name', ''))
        self.video_var = tk.StringVar(value=job.get('video', ''))
        self.music_var = tk.StringVar(value=job.get('music', ''))
        self.lyrics_var = tk.StringVar(value=job.get('lyrics', ''))
        self.auto_lyrics_var = tk.BooleanVar(value=job.get('auto_lyrics', True))
        self.preset_var = tk.StringVar(value=job.get('preset', ''))
        
        self._build_ui()
    
    def _build_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)
        
        # Job Name
        f_name = ttk.Frame(main)
        f_name.pack(fill=tk.X, pady=5)
        ttk.Label(f_name, text="Job Name:", width=15).pack(side=tk.LEFT)
        ttk.Entry(f_name, textvariable=self.name_var, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Separator
        ttk.Separator(main, orient='horizontal').pack(fill=tk.X, pady=10)
        
        # Input Files
        lf_inputs = ttk.LabelFrame(main, text="Input Files", padding=5)
        lf_inputs.pack(fill=tk.X, pady=5)
        
        self._create_file_picker(lf_inputs, "Video Source:", self.video_var, [("Video", "*.mp4 *.mov *.avi *.mkv")])
        self._create_file_picker(lf_inputs, "Music File:", self.music_var, [("Audio", "*.mp3 *.wav *.flac")])
        
        # Lyrics row
        f_lyr = ttk.Frame(lf_inputs)
        f_lyr.pack(fill=tk.X, pady=2)
        ttk.Label(f_lyr, text="Lyrics JSON:", width=15).pack(side=tk.LEFT)
        ttk.Entry(f_lyr, textvariable=self.lyrics_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ttk.Button(f_lyr, text="Browse", command=lambda: self._browse(self.lyrics_var, [("JSON", "*.json")])).pack(side=tk.LEFT)
        ttk.Checkbutton(f_lyr, text="Auto-Recognize (AI)", variable=self.auto_lyrics_var).pack(side=tk.RIGHT, padx=10)
    
        # Channel Preset
        f_preset = ttk.Frame(lf_inputs)
        f_preset.pack(fill=tk.X, pady=2)
        ttk.Label(f_preset, text="Channel Preset:", width=15).pack(side=tk.LEFT)
        ttk.Entry(f_preset, textvariable=self.preset_var, width=30).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ttk.Label(f_preset, text="(e.g. riot-track-lab)", foreground="gray").pack(side=tk.LEFT)

        
        # Separator
        ttk.Separator(main, orient='horizontal').pack(fill=tk.X, pady=10)
        
        # Note about detailed settings
        note = ttk.Label(main, text="💡 For detailed layout settings (colors, waveform, text position), use presets or edit config.json directly.", 
                        foreground="gray", wraplength=800)
        note.pack(pady=10)
        
        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=20)
        
        ttk.Button(btn_frame, text="💾 Save & Close", command=self._save).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side=tk.RIGHT, padx=5)
    
    def _create_file_picker(self, parent, label, variable, file_types):
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=2)
        ttk.Label(frame, text=label, width=15).pack(side=tk.LEFT)
        ttk.Entry(frame, textvariable=variable).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ttk.Button(frame, text="Browse", command=lambda: self._browse(variable, file_types)).pack(side=tk.LEFT)
    
    def _browse(self, variable, file_types):
        path = filedialog.askopenfilename(filetypes=file_types)
        if path:
            variable.set(path)
    
    def _save(self):
        self.job['name'] = self.name_var.get()
        self.job['video'] = self.video_var.get()
        self.job['music'] = self.music_var.get()
        self.job['lyrics'] = self.lyrics_var.get()
        self.job['auto_lyrics'] = self.auto_lyrics_var.get()
        self.job['preset'] = self.preset_var.get().strip()
        
        self.on_save(self.job)
        self.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except:
        pass
    app = QueueManager(root)
    root.mainloop()
