"""
Post Manager - Matrix GUI cho quản lý lịch đăng 60 kênh YouTube.
Dạng bảng: Channels × Days, hỗ trợ Approve, Auto-Schedule, Upload.
"""
import customtkinter as ctk
from tkinter import messagebox, filedialog
import threading
import json
import os
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent to path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from modules.schedule_db import (
    ScheduleDB, TIMEZONE_OFFSETS,
    STATUS_RENDERED, STATUS_APPROVED, STATUS_SCHEDULED, STATUS_PUBLISHED, STATUS_FAILED
)

# Theme — giống app.py & render_orchestrator.py
ctk.set_appearance_mode("dark")

COLORS = {
    'bg_dark': '#0f0f0f',
    'bg_card': '#1a1a1a',
    'bg_hover': '#252525',
    'bg_input': '#111111',
    'accent': '#6366f1',
    'accent_hover': '#818cf8',
    'success': '#22c55e',
    'warning': '#f59e0b',
    'error': '#ef4444',
    'info': '#3b82f6',
    'text': '#ffffff',
    'text_dim': '#9ca3af',
    'border': '#2d2d2d',
    # Status colors
    'rendered': '#f59e0b',   # Vàng
    'approved': '#22c55e',   # Xanh lá
    'scheduled': '#3b82f6',  # Xanh dương
    'published': '#6b7280',  # Xám (done)
    'failed': '#ef4444',     # Đỏ
}

STATUS_EMOJI = {
    STATUS_RENDERED: "🟡",
    STATUS_APPROVED: "🟢",
    STATUS_SCHEDULED: "🔵",
    STATUS_PUBLISHED: "✅",
    STATUS_FAILED: "❌",
}

WEEKDAYS_VN = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]


class CellDetailPopup(ctk.CTkToplevel):
    """Popup chi tiết khi click vào 1 cell (channel × ngày)."""
    
    def __init__(self, parent, channel_name: str, date_str: str, videos: list, 
                 db: ScheduleDB, post_manager=None):
        super().__init__(parent)
        self.db = db
        self.videos = videos
        self.post_manager = post_manager  # Reference to PostManagerApp for upload
        
        self.title(f"{channel_name} — {date_str}")
        self.geometry("550x500")
        self.configure(fg_color=COLORS['bg_dark'])
        self.transient(parent)
        self.grab_set()
        
        # Header
        ctk.CTkLabel(
            self, text=f"📺 {channel_name} | 📅 {date_str}",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS['text']
        ).pack(padx=15, pady=(15, 10))
        
        if not videos:
            ctk.CTkLabel(
                self, text="Chưa có video nào",
                text_color=COLORS['text_dim']
            ).pack(expand=True)
            return
        
        # Video list
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=5)
        
        for v in videos:
            self._build_video_row(scroll, v)
    
    def _build_video_row(self, parent, video: dict):
        frame = ctk.CTkFrame(parent, fg_color=COLORS['bg_card'], corner_radius=8)
        frame.pack(fill="x", pady=3)
        
        # Top row: status + title
        top = ctk.CTkFrame(frame, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 2))
        
        status = video.get("status", "rendered")
        emoji = STATUS_EMOJI.get(status, "●")
        
        ctk.CTkLabel(
            top, text=f"{emoji} {video.get('title', 'Untitled')}",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS.get(status, COLORS['text'])
        ).pack(side="left")
        
        # Publish time
        pt = video.get("publish_time")
        if pt:
            try:
                from modules.schedule_db import _utc_to_local
                utc_dt = datetime.fromisoformat(pt.replace("Z", "+00:00")).replace(tzinfo=None)
                tz = video.get("target_timezone", "UTC")
                local_dt = _utc_to_local(utc_dt, tz)
                time_str = local_dt.strftime("%d/%m %H:%M")
            except:
                time_str = pt[:16]
            
            ctk.CTkLabel(
                top, text=f"⏰ {time_str}",
                font=ctk.CTkFont(size=12),
                text_color=COLORS['info']
            ).pack(side="right")
        
        # Visibility badge
        vis = video.get("metadata", {}).get("visibility", "public")
        vis_labels = {"public": "🌐", "unlisted": "🔗", "private": "🔒"}
        if vis in vis_labels:
            ctk.CTkLabel(
                top, text=vis_labels[vis],
                font=ctk.CTkFont(size=12),
                text_color=COLORS['text_dim']
            ).pack(side="right", padx=(0, 5))
        
        # Middle: path
        path_frame = ctk.CTkFrame(frame, fg_color="transparent")
        path_frame.pack(fill="x", padx=10, pady=(0, 3))
        path_short = os.path.basename(video.get("video_path", ""))
        ctk.CTkLabel(
            path_frame, text=path_short,
            font=ctk.CTkFont(size=11),
            text_color=COLORS['text_dim']
        ).pack(side="left")
        
        # Bottom: action buttons
        bot = ctk.CTkFrame(frame, fg_color="transparent")
        bot.pack(fill="x", padx=10, pady=(0, 8))
        
        vid_id = video["id"]
        
        # === ACTION BUTTONS by status ===
        if status == STATUS_RENDERED:
            ctk.CTkButton(
                bot, text="✓ Approve", width=80, height=26,
                fg_color=COLORS['success'], hover_color="#16a34a",
                font=ctk.CTkFont(size=11),
                command=lambda: self._approve(vid_id)
            ).pack(side="right", padx=2)
        
        if status == STATUS_APPROVED:
            ctk.CTkButton(
                bot, text="📅 Lên lịch", width=90, height=26,
                fg_color=COLORS['info'], hover_color="#2563eb",
                font=ctk.CTkFont(size=11),
                command=lambda v=video: self._show_schedule_picker(v)
            ).pack(side="right", padx=2)
        
        if status == STATUS_SCHEDULED:
            ctk.CTkButton(
                bot, text="✏️ Đổi giờ", width=80, height=26,
                fg_color=COLORS['warning'], hover_color="#d97706",
                font=ctk.CTkFont(size=11),
                command=lambda v=video: self._show_schedule_picker(v)
            ).pack(side="right", padx=2)
        
        if status in (STATUS_RENDERED, STATUS_APPROVED, STATUS_SCHEDULED, STATUS_FAILED):
            ctk.CTkButton(
                bot, text="📤 Upload Now", width=100, height=26,
                fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda v=video: self._upload_now(v)
            ).pack(side="right", padx=2)
        
        if status == STATUS_FAILED:
            ctk.CTkButton(
                bot, text="🔄 Retry", width=70, height=26,
                fg_color=COLORS['warning'], hover_color="#d97706",
                font=ctk.CTkFont(size=11),
                command=lambda: self._retry(vid_id)
            ).pack(side="right", padx=2)
        
        # Delete button (always available except published)
        if status != STATUS_PUBLISHED:
            ctk.CTkButton(
                bot, text="🗑️", width=30, height=26,
                fg_color="#7f1d1d", hover_color=COLORS['error'],
                font=ctk.CTkFont(size=11),
                command=lambda: self._delete(vid_id, video.get('title', ''))
            ).pack(side="left", padx=2)
    
    def _approve(self, video_id: str):
        self.db.approve_video(video_id)
        self._close_and_refresh()
    
    def _retry(self, video_id: str):
        self.db.update_video(video_id, status=STATUS_RENDERED)
        self._close_and_refresh()
    
    def _delete(self, video_id: str, title: str):
        if messagebox.askyesno("Xóa video", f"Xóa '{title}' khỏi schedule?"):
            self.db.delete_video(video_id)
            self._close_and_refresh()
    
    def _upload_now(self, video: dict):
        """Upload 1 video ngay qua Camofox — cho chọn visibility."""
        if not self.post_manager:
            messagebox.showerror("Error", "Không tìm thấy Post Manager reference")
            return
        
        # Mini dialog chọn visibility trước khi upload
        dialog = ctk.CTkToplevel(self)
        dialog.title("📤 Upload Now")
        dialog.geometry("360x200")
        dialog.transient(self)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        ctk.CTkLabel(
            dialog, text=f"🎬 {video.get('title', 'Untitled')[:50]}",
            font=ctk.CTkFont(size=14, weight="bold")
        ).pack(padx=15, pady=(15, 5))
        
        # Visibility dropdown
        vis_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        vis_frame.pack(fill="x", padx=15, pady=5)
        
        ctk.CTkLabel(vis_frame, text="Chế độ đăng:", font=ctk.CTkFont(size=12)).pack(side="left")
        
        vis_var = ctk.StringVar(value="Public")
        vis_dropdown = ctk.CTkOptionMenu(
            vis_frame, variable=vis_var,
            values=["Public", "Unlisted", "Private"],
            width=140,
            fg_color="#7c3aed", button_color="#6d28d9"
        )
        vis_dropdown.pack(side="right")
        
        def _confirm():
            dialog.destroy()
            # Set visibility vào video metadata
            vis_map = {"Public": "public", "Unlisted": "unlisted", "Private": "private"}
            if "metadata" not in video:
                video["metadata"] = {}
            video["metadata"]["visibility"] = vis_map.get(vis_var.get(), "public")
            self.destroy()
            self.post_manager._upload_single(video)
        
        ctk.CTkButton(
            dialog, text="🚀 Upload ngay", height=38,
            fg_color="#16a34a", hover_color="#15803d",
            font=ctk.CTkFont(size=14, weight="bold"),
            command=_confirm
        ).pack(fill="x", padx=15, pady=(10, 5))
        
        ctk.CTkButton(
            dialog, text="Hủy", height=30,
            fg_color="gray", hover_color="#555",
            command=dialog.destroy
        ).pack(fill="x", padx=15, pady=(0, 10))
    
    def _show_schedule_picker(self, video: dict):
        """Mini dialog chọn ngày/giờ để schedule 1 video."""
        picker = ctk.CTkToplevel(self)
        picker.title("📅 Chọn thời gian đăng")
        picker.geometry("350x200")
        picker.configure(fg_color=COLORS['bg_dark'])
        picker.transient(self)
        picker.grab_set()
        
        tz = video.get("target_timezone", "UTC")
        
        # Date
        d_frame = ctk.CTkFrame(picker, fg_color="transparent")
        d_frame.pack(fill="x", padx=15, pady=(15, 5))
        ctk.CTkLabel(d_frame, text="📅 Ngày:", width=70, anchor="w").pack(side="left")
        
        tomorrow = (datetime.now() + timedelta(days=1))
        date_var = ctk.StringVar(value=tomorrow.strftime("%d/%m/%Y"))
        ctk.CTkEntry(d_frame, textvariable=date_var, fg_color=COLORS['bg_input'],
                     width=120).pack(side="left", padx=5)
        
        # Time
        t_frame = ctk.CTkFrame(picker, fg_color="transparent")
        t_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(t_frame, text="⏰ Giờ:", width=70, anchor="w").pack(side="left")
        
        hour_var = ctk.StringVar(value="19")
        ctk.CTkOptionMenu(t_frame, variable=hour_var,
                          values=[str(h).zfill(2) for h in range(24)],
                          fg_color=COLORS['bg_input'], width=65).pack(side="left", padx=5)
        ctk.CTkLabel(t_frame, text=":").pack(side="left")
        min_var = ctk.StringVar(value="00")
        ctk.CTkOptionMenu(t_frame, variable=min_var,
                          values=["00", "15", "30", "45"],
                          fg_color=COLORS['bg_input'], width=65).pack(side="left", padx=5)
        ctk.CTkLabel(t_frame, text=f"({tz})", text_color=COLORS['text_dim'],
                     font=ctk.CTkFont(size=11)).pack(side="left", padx=5)
        
        def _do_schedule():
            try:
                ds = date_var.get().strip()
                day, month, year = ds.split("/")
                h = int(hour_var.get())
                m = int(min_var.get())
                local_dt = datetime(int(year), int(month), int(day), h, m, 0)
                
                from modules.schedule_db import _local_to_utc
                utc_dt = _local_to_utc(local_dt, tz)
                publish_str = utc_dt.strftime("%Y-%m-%dT%H:%M:%S") + "Z"
                
                self.db.schedule_video(video["id"], publish_str)
                picker.destroy()
                self._close_and_refresh()
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))
        
        ctk.CTkButton(
            picker, text="📅 Lên lịch", height=36,
            fg_color=COLORS['info'], hover_color="#2563eb",
            font=ctk.CTkFont(weight="bold"),
            command=_do_schedule
        ).pack(fill="x", padx=15, pady=(15, 10))
    
    def _close_and_refresh(self):
        if self.post_manager:
            self.post_manager._refresh_matrix()
        self.destroy()


class PostManagerApp(ctk.CTkToplevel):
    """
    Post Manager Window — Matrix GUI.
    Có thể mở từ Orchestrator hoặc chạy standalone.
    """
    
    def __init__(self, parent=None, settings: dict = None):
        super().__init__(parent) if parent else super().__init__()
        
        self.title("📅 3K Post Manager — Schedule Matrix")
        self.geometry("1500x850")
        self.configure(fg_color=COLORS['bg_dark'])
        
        # Load config
        config_path = ROOT / "config"
        with open(config_path / "channels.json", encoding="utf-8") as f:
            self.channels_config = json.load(f)
        self.channels = self.channels_config.get("channels", [])
        
        with open(config_path / "settings.json", encoding="utf-8") as f:
            self.settings = json.load(f)
        
        # Schedule DB
        pm_cfg = self.settings.get("post_manager", {})
        schedule_path = pm_cfg.get("central_schedule_path")
        self.db = ScheduleDB(schedule_path)
        
        # Current view week start (Monday)
        today = datetime.now()
        self.week_start = today - timedelta(days=today.weekday())  # Monday
        self.view_days = 7
        
        self._build_ui()
        self._refresh_matrix()
    
    def _build_ui(self):
        # ===== TOP BAR =====
        topbar = ctk.CTkFrame(self, fg_color=COLORS['bg_card'], height=60, corner_radius=0)
        topbar.pack(fill="x")
        topbar.pack_propagate(False)
        
        # Title
        ctk.CTkLabel(
            topbar, text="📅 Post Manager",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS['text']
        ).pack(side="left", padx=20)
        
        # Stats badge
        self.stats_label = ctk.CTkLabel(
            topbar, text="",
            font=ctk.CTkFont(size=12),
            text_color=COLORS['text_dim'],
            fg_color=COLORS['bg_hover'],
            corner_radius=6, padx=10, pady=3
        )
        self.stats_label.pack(side="left", padx=10)
        
        # === Action buttons (RIGHT side) ===
        btn_frame = ctk.CTkFrame(topbar, fg_color="transparent")
        btn_frame.pack(side="right", padx=15)
        
        ctk.CTkButton(
            btn_frame, text="🔄 Refresh", width=90, height=34,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=self._refresh_matrix
        ).pack(side="left", padx=3)
        
        ctk.CTkButton(
            btn_frame, text="✓ Approve All", width=110, height=34,
            fg_color=COLORS['success'], hover_color="#16a34a",
            command=self._approve_all
        ).pack(side="left", padx=3)
        
        ctk.CTkButton(
            btn_frame, text="📅 Auto-Schedule", width=130, height=34,
            fg_color=COLORS['info'], hover_color="#2563eb",
            command=self._auto_schedule
        ).pack(side="left", padx=3)
        
        ctk.CTkButton(
            btn_frame, text="📤 Upload Scheduled", width=140, height=34,
            fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
            command=self._upload_scheduled
        ).pack(side="left", padx=3)
        
        ctk.CTkButton(
            btn_frame, text="➕ Add Video", width=110, height=34,
            fg_color=COLORS['warning'], hover_color="#d97706",
            command=self._add_video_dialog
        ).pack(side="left", padx=3)
        
        ctk.CTkButton(
            btn_frame, text="🍪 Cookie", width=90, height=34,
            fg_color="#7c3aed", hover_color="#6d28d9",
            command=self._login_channel_dialog
        ).pack(side="left", padx=3)
        
        # ===== WEEK NAVIGATION =====
        nav = ctk.CTkFrame(self, fg_color="transparent", height=40)
        nav.pack(fill="x", padx=20, pady=(10, 5))
        nav.pack_propagate(False)
        
        ctk.CTkButton(
            nav, text="◀ Tuần trước", width=110, height=30,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=self._prev_week
        ).pack(side="left")
        
        self.week_label = ctk.CTkLabel(
            nav, text="",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COLORS['text']
        )
        self.week_label.pack(side="left", padx=20)
        
        ctk.CTkButton(
            nav, text="Tuần sau ▶", width=110, height=30,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=self._next_week
        ).pack(side="left")
        
        ctk.CTkButton(
            nav, text="Hôm nay", width=80, height=30,
            fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
            command=self._goto_today
        ).pack(side="left", padx=10)
        
        # Status legend (right side)
        legend = ctk.CTkFrame(nav, fg_color="transparent")
        legend.pack(side="right")
        for status, emoji in STATUS_EMOJI.items():
            ctk.CTkLabel(
                legend, text=f"{emoji} {status.capitalize()}",
                font=ctk.CTkFont(size=11),
                text_color=COLORS.get(status, COLORS['text_dim'])
            ).pack(side="left", padx=6)
        
        # ===== MATRIX GRID (Scrollable) =====
        self.matrix_frame = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
            corner_radius=0
        )
        self.matrix_frame.pack(fill="both", expand=True, padx=15, pady=10)
    
    def _refresh_matrix(self):
        """Rebuild toàn bộ matrix grid."""
        # Clear old widgets
        for w in self.matrix_frame.winfo_children():
            w.destroy()
        
        # Update stats
        stats = self.db.get_stats()
        self.stats_label.configure(
            text=f"🟡 {stats['rendered']}  🟢 {stats['approved']}  🔵 {stats['scheduled']}  ✅ {stats['published']}  ❌ {stats['failed']}  |  Total: {stats['total']}"
        )
        
        # Update week label
        end = self.week_start + timedelta(days=self.view_days - 1)
        self.week_label.configure(
            text=f"{self.week_start.strftime('%d/%m')} — {end.strftime('%d/%m/%Y')}"
        )
        
        channel_ids = [c["id"] for c in self.channels]
        matrix = self.db.get_matrix_data(channel_ids, self.week_start, self.view_days)
        
        # === BUILD HEADER ROW ===
        # Corner cell
        corner = ctk.CTkLabel(
            self.matrix_frame, text="Channel ╲ Ngày",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS['text_dim'],
            fg_color=COLORS['bg_card'],
            corner_radius=6, width=160, height=40
        )
        corner.grid(row=0, column=0, padx=2, pady=2, sticky="nsew")
        
        for d in range(self.view_days):
            day = self.week_start + timedelta(days=d)
            day_str = day.strftime("%Y-%m-%d")
            weekday = WEEKDAYS_VN[day.weekday()]
            is_today = day.date() == datetime.now().date()
            
            bg = COLORS['accent'] if is_today else COLORS['bg_card']
            
            header_cell = ctk.CTkLabel(
                self.matrix_frame,
                text=f"{weekday}\n{day.strftime('%d/%m')}",
                font=ctk.CTkFont(size=12, weight="bold" if is_today else "normal"),
                text_color=COLORS['text'],
                fg_color=bg,
                corner_radius=6, width=120, height=40
            )
            header_cell.grid(row=0, column=d + 1, padx=2, pady=2, sticky="nsew")
        
        # Unscheduled column
        unsched_header = ctk.CTkLabel(
            self.matrix_frame, text="📦\nChờ",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS['warning'],
            fg_color=COLORS['bg_card'],
            corner_radius=6, width=80, height=40
        )
        unsched_header.grid(row=0, column=self.view_days + 1, padx=2, pady=2, sticky="nsew")
        
        # === BUILD CHANNEL ROWS ===
        for row_idx, channel in enumerate(self.channels, 1):
            ch_id = channel["id"]
            ch_name = channel.get("name", ch_id)
            
            # Channel name cell
            name_cell = ctk.CTkLabel(
                self.matrix_frame,
                text=ch_name,
                font=ctk.CTkFont(size=12),
                text_color=COLORS['text'],
                fg_color=COLORS['bg_card'],
                corner_radius=6, width=160, height=36,
                anchor="w", padx=10
            )
            name_cell.grid(row=row_idx, column=0, padx=2, pady=1, sticky="nsew")
            
            ch_data = matrix.get(ch_id, {})
            
            # Day cells
            for d in range(self.view_days):
                day = self.week_start + timedelta(days=d)
                day_str = day.strftime("%Y-%m-%d")
                videos = ch_data.get(day_str, [])
                
                cell = self._create_cell(
                    self.matrix_frame, videos, ch_name, day_str, row_idx, d + 1
                )
            
            # Unscheduled cell
            unsched = ch_data.get("unscheduled", [])
            unsched_cell = self._create_cell(
                self.matrix_frame, unsched, ch_name, "Chưa lên lịch",
                row_idx, self.view_days + 1, is_unsched=True
            )
        
        # Configure column weights
        self.matrix_frame.columnconfigure(0, weight=0, minsize=160)
        for d in range(self.view_days):
            self.matrix_frame.columnconfigure(d + 1, weight=1, minsize=100)
        self.matrix_frame.columnconfigure(self.view_days + 1, weight=0, minsize=80)
    
    def _create_cell(self, parent, videos: list, ch_name: str, date_str: str,
                     row: int, col: int, is_unsched: bool = False):
        """Tạo 1 ô trong matrix."""
        count = len(videos)
        
        if count == 0:
            text = "—"
            fg = COLORS['bg_dark']
            text_color = COLORS['border']
        else:
            # Count by status
            counts = {}
            for v in videos:
                s = v.get("status", "rendered")
                counts[s] = counts.get(s, 0) + 1
            
            parts = []
            for status, emoji in STATUS_EMOJI.items():
                if status in counts:
                    parts.append(f"{emoji}{counts[status]}")
            
            text = " ".join(parts) if parts else str(count)
            
            # Cell background by dominant status
            dominant = max(counts, key=counts.get)
            fg = COLORS['bg_card']
            text_color = COLORS.get(dominant, COLORS['text'])
        
        cell = ctk.CTkButton(
            parent,
            text=text,
            font=ctk.CTkFont(size=12),
            text_color=text_color,
            fg_color=fg,
            hover_color=COLORS['bg_hover'],
            corner_radius=6,
            width=80 if is_unsched else 120,
            height=36,
            command=lambda: self._on_cell_click(ch_name, date_str, videos)
        )
        cell.grid(row=row, column=col, padx=2, pady=1, sticky="nsew")
        return cell
    
    def _on_cell_click(self, ch_name: str, date_str: str, videos: list):
        """Click vào 1 ô → mở popup chi tiết hoặc thêm video."""
        if videos:
            CellDetailPopup(self, ch_name, date_str, videos, self.db, post_manager=self)
        else:
            # Ô trống → hỏi thêm video
            ch = next((c for c in self.channels if c.get('name', c['id']) == ch_name), None)
            if ch:
                self._add_video_dialog(preset_channel_id=ch['id'])
    
    # ===== ACTIONS =====
    
    def _approve_all(self):
        count = self.db.approve_all_rendered()
        self._refresh_matrix()
        if count > 0:
            messagebox.showinfo("Approve All", f"✅ Đã approve {count} video.")
        else:
            messagebox.showinfo("Approve All", "Không có video nào cần approve.")
    
    def _auto_schedule(self):
        """Auto-schedule tất cả approved videos."""
        channels_config = []
        for ch in self.channels:
            schedule = ch.get("schedule", {})
            channels_config.append({
                "id": ch["id"],
                "target_timezone": ch.get("target_timezone", "UTC"),
                "golden_hours": schedule.get("golden_hours", 
                    schedule.get("preferred_hours", [10, 14, 18, 19, 20])),
                "videos_per_day": schedule.get("videos_per_day",
                    schedule.get("videos_per_week", 7) // 7 or 1),
            })
        
        pm_cfg = self.settings.get("post_manager", {})
        min_gap = pm_cfg.get("min_gap_minutes", 30)
        
        count = self.db.auto_schedule_approved(channels_config, min_gap_minutes=min_gap)
        self._refresh_matrix()
        
        if count > 0:
            messagebox.showinfo("Auto-Schedule", f"📅 Đã lên lịch {count} video.")
        else:
            messagebox.showinfo("Auto-Schedule", "Không có video approved nào để lên lịch.")
    
    def _add_video_dialog(self, preset_channel_id: str = None):
        """Dialog thêm video thủ công vào schedule + AI suggest."""
        dialog = ctk.CTkToplevel(self)
        dialog.title("➕ Thêm Video vào Schedule")
        dialog.geometry("660x1120")
        dialog.configure(fg_color=COLORS['bg_dark'])
        dialog.transient(self)
        dialog.grab_set()
        
        # Header
        ctk.CTkLabel(
            dialog, text="📁 Thêm Video + AI Suggest",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS['text']
        ).pack(padx=15, pady=(15, 5))
        
        form = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=15, pady=5)
        
        # === AI SUGGEST SECTION ===
        ai_section = ctk.CTkFrame(form, fg_color=COLORS['bg_card'], corner_radius=10)
        ai_section.pack(fill="x", pady=(0, 10), padx=5)
        
        ctk.CTkLabel(
            ai_section, text="🤖 AI Đề Xuất (Kênh / Video tham khảo)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS['accent']
        ).pack(padx=12, pady=(10, 5), anchor="w")
        
        # Channel URL
        url_frame = ctk.CTkFrame(ai_section, fg_color="transparent")
        url_frame.pack(fill="x", padx=12, pady=3)
        ctk.CTkLabel(url_frame, text="🔗 URL:", width=80, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        url_var = ctk.StringVar()
        ctk.CTkEntry(url_frame, textvariable=url_var,
                     fg_color=COLORS['bg_input'], width=340,
                     placeholder_text="URL kênh hoặc video YouTube bất kỳ").pack(side="left", padx=5)
        
        # Song name for AI
        song_frame = ctk.CTkFrame(ai_section, fg_color="transparent")
        song_frame.pack(fill="x", padx=12, pady=3)
        ctk.CTkLabel(song_frame, text="🎵 Tên bài:", width=80, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        song_var = ctk.StringVar()
        ctk.CTkEntry(song_frame, textvariable=song_var,
                     fg_color=COLORS['bg_input'], width=340,
                     placeholder_text="Tên bài hát mới").pack(side="left", padx=5)
        
        # AI status + button
        ai_status = ctk.CTkLabel(ai_section, text="", text_color=COLORS['text_dim'],
                                 font=ctk.CTkFont(size=11))
        ai_status.pack(padx=12, pady=2, anchor="w")
        
        ai_btn = ctk.CTkButton(
            ai_section, text="🔍 Quét Kênh & AI Suggest", height=32,
            fg_color=COLORS['info'], hover_color="#2563eb",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        ai_btn.pack(padx=12, pady=(3, 10), fill="x")
        
        def do_ai_suggest():
            channel_url = url_var.get().strip()
            song_name = song_var.get().strip()
            
            if not channel_url:
                ai_status.configure(text="❌ Nhập URL kênh hoặc video!", text_color=COLORS['error'])
                return
            if not song_name:
                # Thử lấy từ file name
                fpath = file_var.get().strip()
                if fpath:
                    song_name = os.path.splitext(os.path.basename(fpath))[0]
                else:
                    ai_status.configure(text="❌ Nhập tên bài hát!", text_color=COLORS['error'])
                    return
            
            ai_btn.configure(state="disabled", text="⏳ Đang quét kênh...")
            ai_status.configure(text="🔄 Đang quét video trên kênh...", text_color=COLORS['warning'])
            
            # Lấy style từ channel config
            ch_name_sel = ch_var.get()
            ch_idx = ch_names.index(ch_name_sel) if ch_name_sel in ch_names else 0
            ch_config = self.channels[ch_idx] if ch_idx < len(self.channels) else {}
            style = ch_config.get("style", "")
            
            def _worker():
                try:
                    from modules.channel_scanner import scan_and_suggest
                    
                    api_key = self.settings.get("gemini_api_key", "")
                    if not api_key:
                        dialog.after(0, lambda: ai_status.configure(
                            text="❌ Thiếu gemini_api_key trong settings!", text_color=COLORS['error']))
                        dialog.after(0, lambda: ai_btn.configure(state="normal", text="🔍 Quét Kênh & AI Suggest"))
                        return
                    
                    dialog.after(0, lambda: ai_status.configure(
                        text="🔄 Đang quét video trên kênh...", text_color=COLORS['warning']))
                    
                    result = scan_and_suggest(
                        url=channel_url,
                        new_song_name=song_name,
                        channel_style=style,
                        gemini_api_key=api_key,
                        max_videos=15
                    )
                    
                    # Fill vào form
                    suggested_title = result.get("title", song_name)
                    suggested_desc = result.get("description", "")
                    suggested_tags = result.get("tags", [])
                    sample_count = result.get("channel_video_count", 0)
                    
                    def _fill():
                        title_var.set(suggested_title)
                        desc_text.delete("0.0", "end")
                        desc_text.insert("0.0", suggested_desc)
                        tags_var.set(", ".join(suggested_tags))
                        ai_status.configure(
                            text=f"✅ Phân tích {sample_count} video → Đã đề xuất!",
                            text_color=COLORS['success']
                        )
                        ai_btn.configure(state="normal", text="🔍 Quét Kênh & AI Suggest")
                    
                    dialog.after(0, _fill)
                    
                except Exception as e:
                    def _err():
                        err_msg = str(e)[:80]
                        ai_status.configure(text=f"❌ Lỗi: {err_msg}", text_color=COLORS['error'])
                        ai_btn.configure(state="normal", text="🔍 Quét Kênh & AI Suggest")
                    dialog.after(0, _err)
            
            threading.Thread(target=_worker, daemon=True).start()
        
        ai_btn.configure(command=do_ai_suggest)
        
        # === SEPARATOR ===
        ctk.CTkFrame(form, fg_color=COLORS['border'], height=1).pack(fill="x", padx=5, pady=5)
        
        # === VIDEO INFO SECTION ===
        # Video file
        file_frame = ctk.CTkFrame(form, fg_color="transparent")
        file_frame.pack(fill="x", pady=4, padx=5)
        ctk.CTkLabel(file_frame, text="🎥 Video:", width=80, anchor="w",
                     text_color=COLORS['text']).pack(side="left")
        file_var = ctk.StringVar()
        file_entry = ctk.CTkEntry(file_frame, textvariable=file_var,
                                  fg_color=COLORS['bg_input'], width=340)
        file_entry.pack(side="left", padx=5)
        
        def browse_video():
            f = filedialog.askopenfilename(
                title="Chọn video",
                filetypes=[("Video files", "*.mp4 *.mkv *.avi *.mov"), ("All", "*.*")]
            )
            if f:
                file_var.set(f)
                if not title_var.get():
                    title_var.set(os.path.splitext(os.path.basename(f))[0])
                if not song_var.get():
                    song_var.set(os.path.splitext(os.path.basename(f))[0])
        
        ctk.CTkButton(file_frame, text="Browse", width=60, height=28,
                      fg_color=COLORS['accent'], hover_color=COLORS['accent_hover'],
                      command=browse_video).pack(side="left")
        
        # Channel selector
        ch_frame = ctk.CTkFrame(form, fg_color="transparent")
        ch_frame.pack(fill="x", pady=4, padx=5)
        ctk.CTkLabel(ch_frame, text="📺 Channel:", width=80, anchor="w",
                     text_color=COLORS['text']).pack(side="left")
        ch_names = [c.get("name", c["id"]) for c in self.channels]
        ch_ids = [c["id"] for c in self.channels]
        
        preset_idx = 0
        if preset_channel_id:
            for i, cid in enumerate(ch_ids):
                if cid == preset_channel_id:
                    preset_idx = i
                    break
        
        ch_var = ctk.StringVar(value=ch_names[preset_idx] if ch_names else "")
        ctk.CTkOptionMenu(ch_frame, variable=ch_var, values=ch_names,
                          fg_color=COLORS['bg_input'], button_color=COLORS['border'],
                          width=340).pack(side="left", padx=5)
        
        # Title
        title_frame = ctk.CTkFrame(form, fg_color="transparent")
        title_frame.pack(fill="x", pady=4, padx=5)
        ctk.CTkLabel(title_frame, text="📝 Title:", width=80, anchor="w",
                     text_color=COLORS['text']).pack(side="left")
        title_var = ctk.StringVar()
        ctk.CTkEntry(title_frame, textvariable=title_var,
                     fg_color=COLORS['bg_input'], width=405).pack(side="left", padx=5)
        
        # Description (multi-line TextBox)
        desc_frame = ctk.CTkFrame(form, fg_color="transparent")
        desc_frame.pack(fill="x", pady=4, padx=5)
        ctk.CTkLabel(desc_frame, text="📄 Desc:", width=80, anchor="nw",
                     text_color=COLORS['text']).pack(side="left", anchor="nw")
        desc_text = ctk.CTkTextbox(desc_frame, fg_color=COLORS['bg_input'],
                                    width=405, height=100,
                                    font=ctk.CTkFont(size=12),
                                    text_color=COLORS['text'],
                                    wrap="word")
        desc_text.pack(side="left", padx=5)
        
        # Tags
        tags_frame = ctk.CTkFrame(form, fg_color="transparent")
        tags_frame.pack(fill="x", pady=4, padx=5)
        ctk.CTkLabel(tags_frame, text="🏷️ Tags:", width=80, anchor="w",
                     text_color=COLORS['text']).pack(side="left")
        tags_var = ctk.StringVar()
        ctk.CTkEntry(tags_frame, textvariable=tags_var,
                     fg_color=COLORS['bg_input'], width=405,
                     placeholder_text="tag1, tag2, tag3").pack(side="left", padx=5)
        
        # === THUMBNAIL SECTION ===
        thumb_section = ctk.CTkFrame(form, fg_color=COLORS['bg_card'], corner_radius=8)
        thumb_section.pack(fill="x", pady=(8, 4), padx=5)
        
        ctk.CTkLabel(thumb_section, text="🖼️ Thumbnail (Imagen 3 Pro / Gemini)",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS['accent']).pack(padx=10, pady=(8, 3), anchor="w")
        
        # --- API Key override ---
        apikey_frame = ctk.CTkFrame(thumb_section, fg_color="transparent")
        apikey_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(apikey_frame, text="🔑 API Key:", width=70, anchor="w",
                     text_color=COLORS['text_dim'],
                     font=ctk.CTkFont(size=11)).pack(side="left")
        thumb_apikey_var = ctk.StringVar(value=self.settings.get("gemini_api_key", ""))
        ctk.CTkEntry(apikey_frame, textvariable=thumb_apikey_var,
                     fg_color=COLORS['bg_input'], width=380, show="•",
                     placeholder_text="Gemini API Key (để trống = dùng mặc định)",
                     font=ctk.CTkFont(size=11)).pack(side="left", padx=3)
        
        # --- File path row ---
        thumb_inner = ctk.CTkFrame(thumb_section, fg_color="transparent")
        thumb_inner.pack(fill="x", padx=10, pady=2)
        
        thumb_var = ctk.StringVar()
        ctk.CTkEntry(thumb_inner, textvariable=thumb_var,
                     fg_color=COLORS['bg_input'], width=310,
                     placeholder_text="Đường dẫn thumbnail output").pack(side="left")
        
        def browse_thumb():
            f = filedialog.askopenfilename(
                title="Chọn thumbnail",
                filetypes=[("Image files", "*.jpg *.jpeg *.png *.webp"), ("All", "*.*")]
            )
            if f:
                thumb_var.set(f)
                _show_preview(f)
        
        ctk.CTkButton(thumb_inner, text="Browse", width=60, height=28,
                      fg_color=COLORS['border'], hover_color=COLORS['bg_hover'],
                      command=browse_thumb).pack(side="left", padx=3)
        
        # --- YouTube Reference URL (cho Tạo Tương Tự) ---
        ref_frame = ctk.CTkFrame(thumb_section, fg_color="transparent")
        ref_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(ref_frame, text="🔗 Ref URL:", width=70, anchor="w",
                     text_color=COLORS['text_dim'],
                     font=ctk.CTkFont(size=11)).pack(side="left")
        ref_url_var = ctk.StringVar()
        ctk.CTkEntry(ref_frame, textvariable=ref_url_var,
                     fg_color=COLORS['bg_input'], width=380,
                     placeholder_text="Link YouTube video tham khảo (để tạo thumbnail tương tự)",
                     font=ctk.CTkFont(size=11)).pack(side="left", padx=3)
        
        # --- Custom prompt field ---
        prompt_frame = ctk.CTkFrame(thumb_section, fg_color="transparent")
        prompt_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(prompt_frame, text="✏️ Prompt:", width=70, anchor="nw",
                     text_color=COLORS['text_dim'],
                     font=ctk.CTkFont(size=11)).pack(side="left", anchor="nw")
        thumb_prompt_text = ctk.CTkTextbox(prompt_frame, fg_color=COLORS['bg_input'],
                                            width=380, height=50,
                                            font=ctk.CTkFont(size=11),
                                            text_color=COLORS['text'],
                                            wrap="word")
        thumb_prompt_text.pack(side="left", padx=3)
        thumb_prompt_text.insert("0.0", 
            "YouTube music video thumbnail, 16:9 landscape, eye-catching vibrant, "
            "bold text overlay, dark moody neon accents")
        
        # --- Status ---
        thumb_status = ctk.CTkLabel(thumb_section, text="", text_color=COLORS['text_dim'],
                                    font=ctk.CTkFont(size=10))
        thumb_status.pack(padx=10, pady=1, anchor="w")
        
        # --- Buttons row ---
        thumb_btn_row = ctk.CTkFrame(thumb_section, fg_color="transparent")
        thumb_btn_row.pack(fill="x", padx=10, pady=3)
        
        # --- Preview panel ---
        preview_frame = ctk.CTkFrame(thumb_section, fg_color=COLORS['bg_dark'],
                                      corner_radius=6, height=120)
        preview_frame.pack(fill="x", padx=10, pady=(3, 8))
        preview_frame.pack_propagate(False)
        
        preview_label = ctk.CTkLabel(preview_frame, text="📷 Preview sẽ hiện ở đây",
                                      text_color=COLORS['text_dim'],
                                      font=ctk.CTkFont(size=11))
        preview_label.pack(expand=True)
        
        _preview_ref = [None]
        
        def _show_preview(img_path):
            """Hiển thị preview thumbnail trong panel."""
            try:
                from PIL import Image as PILImage
                img = PILImage.open(img_path)
                max_w, max_h = 450, 110
                ratio = min(max_w / img.width, max_h / img.height)
                new_w = int(img.width * ratio)
                new_h = int(img.height * ratio)
                
                ctk_img = ctk.CTkImage(light_image=img, dark_image=img,
                                        size=(new_w, new_h))
                _preview_ref[0] = ctk_img
                preview_label.configure(image=ctk_img, text="")
            except Exception as e:
                preview_label.configure(image=None, 
                                       text=f"❌ Preview lỗi: {str(e)[:40]}")
        
        def _get_thumb_api_key():
            """Lấy API key: ưu tiên field override, fallback settings."""
            k = thumb_apikey_var.get().strip()
            return k if k else self.settings.get("gemini_api_key", "")
        
        def _get_style():
            ch_name_sel = ch_var.get()
            ch_idx = ch_names.index(ch_name_sel) if ch_name_sel in ch_names else 0
            ch_cfg = self.channels[ch_idx] if ch_idx < len(self.channels) else {}
            return ch_cfg.get("style", "")
        
        def do_gen_thumb():
            """Tạo thumbnail mới từ scratch."""
            t = title_var.get().strip() or song_var.get().strip()
            if not t:
                thumb_status.configure(text="❌ Nhập title trước!", text_color=COLORS['error'])
                return
            
            api_key = _get_thumb_api_key()
            if not api_key:
                thumb_status.configure(text="❌ Thiếu API key!", text_color=COLORS['error'])
                return
            
            gen_thumb_btn.configure(state="disabled", text="⏳ Đang tạo...")
            gen_similar_btn.configure(state="disabled")
            thumb_status.configure(text="🔄 Imagen 3 Pro đang tạo thumbnail mới...",
                                   text_color=COLORS['warning'])
            
            style = _get_style()
            custom_prompt = thumb_prompt_text.get("0.0", "end").strip()
            
            def _worker():
                try:
                    from modules.channel_scanner import generate_thumbnail
                    path = generate_thumbnail(
                        title=t, style=style, gemini_api_key=api_key,
                        custom_prompt=custom_prompt
                    )
                    def _done():
                        thumb_var.set(path)
                        thumb_status.configure(
                            text=f"✅ Đã tạo: {os.path.basename(path)}",
                            text_color=COLORS['success'])
                        gen_thumb_btn.configure(state="normal", text="🎨 Tạo Mới")
                        gen_similar_btn.configure(state="normal")
                        _show_preview(path)
                    dialog.after(0, _done)
                except Exception as e:
                    def _err():
                        thumb_status.configure(
                            text=f"❌ {str(e)[:60]}", text_color=COLORS['error'])
                        gen_thumb_btn.configure(state="normal", text="🎨 Tạo Mới")
                        gen_similar_btn.configure(state="normal")
                    dialog.after(0, _err)
            
            threading.Thread(target=_worker, daemon=True).start()
        
        def do_gen_similar():
            """Tạo thumbnail tương tự từ video YouTube tham khảo."""
            t = title_var.get().strip() or song_var.get().strip()
            if not t:
                thumb_status.configure(text="❌ Nhập title trước!", text_color=COLORS['error'])
                return
            
            ref_url = ref_url_var.get().strip()
            if not ref_url:
                thumb_status.configure(text="❌ Nhập link YouTube tham khảo!",
                                       text_color=COLORS['error'])
                return
            
            api_key = _get_thumb_api_key()
            if not api_key:
                thumb_status.configure(text="❌ Thiếu API key!", text_color=COLORS['error'])
                return
            
            gen_similar_btn.configure(state="disabled", text="⏳ Đang tạo...")
            gen_thumb_btn.configure(state="disabled")
            thumb_status.configure(text="🔄 Đang tải thumbnail tham khảo...",
                                   text_color=COLORS['warning'])
            
            style = _get_style()
            custom_prompt = thumb_prompt_text.get("0.0", "end").strip()
            # Nếu user dùng default prompt → xóa để dùng auto prompt cho similar mode
            default_prompts = [
                "YouTube music video thumbnail",
                "eye-catching vibrant", "dark moody neon"
            ]
            if all(kw in custom_prompt.lower() for kw in ["youtube", "thumbnail", "16:9"]):
                custom_prompt = ""  # Dùng auto prompt cho similar mode
            
            def _worker():
                try:
                    from modules.channel_scanner import (
                        download_youtube_thumbnail, generate_thumbnail
                    )
                    
                    # Step 1: Download reference thumbnail
                    dialog.after(0, lambda: thumb_status.configure(
                        text="🔄 Tải thumbnail gốc...", text_color=COLORS['warning']))
                    ref_path = download_youtube_thumbnail(ref_url)
                    
                    # Show reference preview
                    dialog.after(0, lambda: [
                        _show_preview(ref_path),
                        thumb_status.configure(
                            text="🔄 Gemini đang redesign thumbnail...",
                            text_color=COLORS['warning'])
                    ])
                    
                    # Step 2: Generate similar thumbnail
                    path = generate_thumbnail(
                        title=t, style=style, gemini_api_key=api_key,
                        custom_prompt=custom_prompt,
                        reference_image_path=ref_path
                    )
                    
                    def _done():
                        thumb_var.set(path)
                        thumb_status.configure(
                            text=f"✅ Tạo tương tự: {os.path.basename(path)}",
                            text_color=COLORS['success'])
                        gen_similar_btn.configure(state="normal", text="🔄 Tạo Tương Tự")
                        gen_thumb_btn.configure(state="normal")
                        _show_preview(path)
                    dialog.after(0, _done)
                    
                except Exception as e:
                    def _err():
                        thumb_status.configure(
                            text=f"❌ {str(e)[:60]}", text_color=COLORS['error'])
                        gen_similar_btn.configure(state="normal", text="🔄 Tạo Tương Tự")
                        gen_thumb_btn.configure(state="normal")
                    dialog.after(0, _err)
            
            threading.Thread(target=_worker, daemon=True).start()
        
        gen_thumb_btn = ctk.CTkButton(
            thumb_btn_row, text="🎨 Tạo Mới", width=130, height=28,
            fg_color="#7c3aed", hover_color="#6d28d9",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=do_gen_thumb
        )
        gen_thumb_btn.pack(side="left", padx=(0, 5))
        
        gen_similar_btn = ctk.CTkButton(
            thumb_btn_row, text="🔄 Tạo Tương Tự", width=140, height=28,
            fg_color="#0891b2", hover_color="#0e7490",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=do_gen_similar
        )
        gen_similar_btn.pack(side="left")
        
        # === YOUTUBE OPTIONS ===
        opts_section = ctk.CTkFrame(form, fg_color=COLORS['bg_card'], corner_radius=8)
        opts_section.pack(fill="x", pady=(8, 4), padx=5)
        
        ctk.CTkLabel(opts_section, text="⚙️ YouTube Options",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS['accent']).pack(padx=10, pady=(8, 5), anchor="w")
        
        # Visibility selector
        vis_frame = ctk.CTkFrame(opts_section, fg_color="transparent")
        vis_frame.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(vis_frame, text="👁️ Visibility:", width=180, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        vis_var = ctk.StringVar(value="public")
        
        vis_options = ctk.CTkFrame(vis_frame, fg_color="transparent")
        vis_options.pack(side="left", fill="x")
        for val, label in [("public", "🌐 Public"), ("unlisted", "🔗 Unlisted"), 
                           ("private", "🔒 Private"), ("schedule", "📅 Lên lịch")]:
            ctk.CTkRadioButton(vis_options, text=label, variable=vis_var, value=val,
                               text_color=COLORS['text'], fg_color=COLORS['accent'],
                               font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 8))
        
        # Schedule date/time picker (hiện khi chọn "schedule")
        sched_frame = ctk.CTkFrame(opts_section, fg_color=COLORS['bg_input'], corner_radius=6)
        
        # Date row
        date_row = ctk.CTkFrame(sched_frame, fg_color="transparent")
        date_row.pack(fill="x", padx=10, pady=(8, 3))
        ctk.CTkLabel(date_row, text="📅 Ngày:", width=80, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        
        from datetime import datetime as dt_class
        tomorrow = (dt_class.now() + timedelta(days=1))
        date_var = ctk.StringVar(value=tomorrow.strftime("%d/%m/%Y"))
        ctk.CTkEntry(date_row, textvariable=date_var, fg_color=COLORS['bg_dark'],
                     width=120, placeholder_text="dd/mm/yyyy").pack(side="left", padx=5)
        
        def _set_today():
            date_var.set(dt_class.now().strftime("%d/%m/%Y"))
        def _set_tomorrow():
            date_var.set((dt_class.now() + timedelta(days=1)).strftime("%d/%m/%Y"))
        
        ctk.CTkButton(date_row, text="Hôm nay", width=70, height=24,
                      fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
                      font=ctk.CTkFont(size=10), command=_set_today).pack(side="left", padx=2)
        ctk.CTkButton(date_row, text="Ngày mai", width=70, height=24,
                      fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
                      font=ctk.CTkFont(size=10), command=_set_tomorrow).pack(side="left", padx=2)
        
        # Time row
        time_row = ctk.CTkFrame(sched_frame, fg_color="transparent")
        time_row.pack(fill="x", padx=10, pady=(3, 5))
        ctk.CTkLabel(time_row, text="⏰ Giờ:", width=80, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        
        hour_var = ctk.StringVar(value="19")
        hour_values = [str(h).zfill(2) for h in range(24)]
        ctk.CTkOptionMenu(time_row, variable=hour_var, values=hour_values,
                          fg_color=COLORS['bg_dark'], button_color=COLORS['border'],
                          width=65).pack(side="left", padx=5)
        ctk.CTkLabel(time_row, text=":", text_color=COLORS['text']).pack(side="left")
        
        min_var = ctk.StringVar(value="00")
        min_values = ["00", "15", "30", "45"]
        ctk.CTkOptionMenu(time_row, variable=min_var, values=min_values,
                          fg_color=COLORS['bg_dark'], button_color=COLORS['border'],
                          width=65).pack(side="left", padx=5)
        
        # Timezone display
        def _get_selected_tz():
            ch_name_sel = ch_var.get()
            ch_idx = ch_names.index(ch_name_sel) if ch_name_sel in ch_names else 0
            ch_cfg = self.channels[ch_idx] if ch_idx < len(self.channels) else {}
            return ch_cfg.get("target_timezone", "UTC")
        
        tz_label = ctk.CTkLabel(time_row, text=f"({_get_selected_tz()})",
                                text_color=COLORS['text_dim'], font=ctk.CTkFont(size=11))
        tz_label.pack(side="left", padx=10)
        
        # Update timezone label when channel changes
        def _on_ch_change(*args):
            tz_label.configure(text=f"({_get_selected_tz()})")
        ch_var.trace_add("write", _on_ch_change)
        
        # Show/hide schedule picker based on visibility
        def _on_vis_change(*args):
            if vis_var.get() == "schedule":
                sched_frame.pack(fill="x", padx=10, pady=(3, 8))
            else:
                sched_frame.pack_forget()
        vis_var.trace_add("write", _on_vis_change)
        # Initially hidden
        
        # Made for Kids
        kids_frame = ctk.CTkFrame(opts_section, fg_color="transparent")
        kids_frame.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(kids_frame, text="👶 Dành cho trẻ em?", width=180, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        kids_var = ctk.StringVar(value="no")
        ctk.CTkRadioButton(kids_frame, text="Không", variable=kids_var, value="no",
                           text_color=COLORS['text'], fg_color=COLORS['accent'],
                           font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 15))
        ctk.CTkRadioButton(kids_frame, text="Có", variable=kids_var, value="yes",
                           text_color=COLORS['text'], fg_color=COLORS['accent'],
                           font=ctk.CTkFont(size=12)).pack(side="left")
        
        # Altered Content
        altered_frame = ctk.CTkFrame(opts_section, fg_color="transparent")
        altered_frame.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(altered_frame, text="✏️ Nội dung đã chỉnh sửa?", width=180, anchor="w",
                     text_color=COLORS['text'], font=ctk.CTkFont(size=12)).pack(side="left")
        altered_var = ctk.StringVar(value="no")
        ctk.CTkRadioButton(altered_frame, text="Không", variable=altered_var, value="no",
                           text_color=COLORS['text'], fg_color=COLORS['accent'],
                           font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 15))
        ctk.CTkRadioButton(altered_frame, text="Có", variable=altered_var, value="yes",
                           text_color=COLORS['text'], fg_color=COLORS['accent'],
                           font=ctk.CTkFont(size=12)).pack(side="left")
        
        # Padding bottom
        ctk.CTkFrame(opts_section, fg_color="transparent", height=5).pack()
        
        # Status label
        status_label = ctk.CTkLabel(dialog, text="", text_color=COLORS['text_dim'])
        status_label.pack(pady=3)
        
        # Buttons
        def do_add():
            vpath = file_var.get().strip()
            if not vpath or not os.path.exists(vpath):
                status_label.configure(text="❌ File không tồn tại!", text_color=COLORS['error'])
                return
            
            ch_name_selected = ch_var.get()
            ch_id = ch_ids[ch_names.index(ch_name_selected)] if ch_name_selected in ch_names else ch_ids[0]
            ch_config = next((c for c in self.channels if c['id'] == ch_id), {})
            tz = ch_config.get("target_timezone", "UTC")
            
            title = title_var.get().strip() or os.path.splitext(os.path.basename(vpath))[0]
            desc = desc_text.get("0.0", "end").strip()
            tags_str = tags_var.get().strip()
            tags = [t.strip() for t in tags_str.split(",")] if tags_str else []
            
            visibility = vis_var.get()
            
            # Metadata extras
            meta = {
                "made_for_kids": kids_var.get() == "yes",
                "altered_content": altered_var.get() == "yes",
                "visibility": visibility if visibility != "schedule" else "private",
            }
            thumb_path = thumb_var.get().strip()
            if thumb_path and os.path.exists(thumb_path):
                meta["thumbnail_path"] = thumb_path
            
            vid_id = self.db.add_video(
                video_path=vpath,
                channel_id=ch_id,
                title=title,
                description=desc,
                tags=tags,
                target_timezone=tz,
                metadata=meta
            )
            
            # Nếu chọn "Lên lịch" → schedule ngay với thời gian đã chọn
            if visibility == "schedule":
                try:
                    date_str = date_var.get().strip()
                    h = int(hour_var.get())
                    m = int(min_var.get())
                    
                    day, month, year = date_str.split("/")
                    local_dt = datetime(int(year), int(month), int(day), h, m, 0)
                    
                    from modules.schedule_db import _local_to_utc
                    utc_dt = _local_to_utc(local_dt, tz)
                    publish_str = utc_dt.strftime("%Y-%m-%dT%H:%M:%S") + "Z"
                    
                    # Approve + schedule
                    self.db.schedule_video(vid_id, publish_str)
                    status_label.configure(
                        text=f"✅ Đã lên lịch: {title} → {date_str} {h:02d}:{m:02d}", 
                        text_color=COLORS['success'])
                except Exception as e:
                    status_label.configure(
                        text=f"⚠️ Đã thêm nhưng lỗi lên lịch: {e}", 
                        text_color=COLORS['warning'])
            else:
                status_label.configure(text=f"✅ Đã thêm: {title}", text_color=COLORS['success'])
            
            self._refresh_matrix()
            
            # Reset form
            file_var.set("")
            title_var.set("")
            desc_text.delete("0.0", "end")
            tags_var.set("")
        
        btn_row = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(3, 12))
        
        ctk.CTkButton(
            btn_row, text="➕ Thêm Video", height=36,
            fg_color=COLORS['success'], hover_color="#16a34a",
            font=ctk.CTkFont(weight="bold"),
            command=do_add
        ).pack(side="left", fill="x", expand=True, padx=(0, 5))
        
        ctk.CTkButton(
            btn_row, text="Đóng", height=36, width=80,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=dialog.destroy
        ).pack(side="right")
    
    def _upload_scheduled(self):
        """Upload tất cả video đã scheduled (trong thread nền) qua Camofox."""
        ready = self.db.get_ready_to_upload()
        if not ready:
            messagebox.showinfo("Upload", "Không có video nào cần upload.")
            return
        
        confirm = messagebox.askyesno(
            "Upload Scheduled",
            f"Có {len(ready)} video cần upload qua Camofox.\nBắt đầu upload?"
        )
        if confirm:
            threading.Thread(target=self._upload_worker, args=(ready,), daemon=True).start()
    
    def _upload_worker(self, videos: list):
        """Upload worker thread — dùng Camofox browser automation."""
        try:
            from workers.camofox_worker import CamofoxUploader
            
            camofox_cfg = self.settings.get("camofox", {})
            server_url = camofox_cfg.get("server_url", "http://localhost:9377")
            
            uploader = CamofoxUploader(camofox_url=server_url)
            
            success_count = 0
            fail_count = 0
            
            for v in videos:
                video_id = v["id"]
                channel_id = v["channel_id"]
                
                # Find channel config
                ch = next((c for c in self.channels if c["id"] == channel_id), None)
                if not ch:
                    self.db.mark_failed(video_id, f"Channel {channel_id} not found")
                    fail_count += 1
                    continue
                
                camofox_id = ch.get("camofox_identity_id", channel_id)
                yt_channel_id = ch.get("youtube_channel_id", "")
                
                try:
                    vis_raw = v.get("metadata", {}).get("visibility", "public")
                    vis_map = {"public": "PUBLIC", "unlisted": "UNLISTED", "private": "PRIVATE"}
                    visibility = vis_map.get(vis_raw, "PUBLIC")
                    
                    metadata = {
                        "title": v.get("title", "Untitled"),
                        "description": v.get("description", ""),
                        "tags": v.get("tags", []),
                        "visibility": visibility,
                        "made_for_kids": v.get("metadata", {}).get("made_for_kids", False),
                        "altered_content": v.get("metadata", {}).get("altered_content", False),
                    }
                    
                    thumb = v.get("metadata", {}).get("thumbnail_path", "")
                    
                    result = uploader.upload_video(
                        channel_id=camofox_id,
                        video_path=v["video_path"],
                        thumbnail_path=thumb if thumb and os.path.exists(thumb) else None,
                        metadata=metadata,
                        visibility=visibility,
                        youtube_channel_id=yt_channel_id
                    )
                    
                    if result.get("success"):
                        yt_vid_id = result.get("video_id", "")
                        self.db.mark_published(video_id, yt_vid_id)
                        success_count += 1
                    else:
                        self.db.mark_failed(video_id, result.get("message", "Unknown error"))
                        fail_count += 1
                    
                except Exception as e:
                    self.db.mark_failed(video_id, str(e))
                    fail_count += 1
            
            # Refresh UI from main thread
            self.after(0, self._refresh_matrix)
            msg = f"Upload hoàn tất!\n✅ Thành công: {success_count}\n❌ Lỗi: {fail_count}"
            self.after(0, lambda: messagebox.showinfo("Upload", msg))
            
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Upload Error", str(e)))
    
    def _upload_single(self, video: dict):
        """Upload 1 video cụ thể qua Camofox (trong thread nền)."""
        def _worker():
            try:
                from workers.camofox_worker import CamofoxUploader
                
                camofox_cfg = self.settings.get("camofox", {})
                server_url = camofox_cfg.get("server_url", "http://localhost:9377")
                uploader = CamofoxUploader(camofox_url=server_url)
                
                video_id = video["id"]
                channel_id = video["channel_id"]
                
                ch = next((c for c in self.channels if c["id"] == channel_id), None)
                if not ch:
                    self.db.mark_failed(video_id, f"Channel {channel_id} not found")
                    self.after(0, self._refresh_matrix)
                    self.after(0, lambda: messagebox.showerror("Error", f"Channel {channel_id} not found"))
                    return
                
                camofox_id = ch.get("camofox_identity_id", channel_id)
                yt_channel_id = ch.get("youtube_channel_id", "")
                
                vis_raw = video.get("metadata", {}).get("visibility", "public")
                vis_map = {"public": "PUBLIC", "unlisted": "UNLISTED", "private": "PRIVATE"}
                visibility = vis_map.get(vis_raw, "PUBLIC")
                
                metadata = {
                    "title": video.get("title", "Untitled"),
                    "description": video.get("description", ""),
                    "tags": video.get("tags", []),
                    "visibility": visibility,
                    "made_for_kids": video.get("metadata", {}).get("made_for_kids", False),
                    "altered_content": video.get("metadata", {}).get("altered_content", False),
                }
                
                thumb = video.get("metadata", {}).get("thumbnail_path", "")
                
                result = uploader.upload_video(
                    channel_id=camofox_id,
                    video_path=video["video_path"],
                    thumbnail_path=thumb if thumb and os.path.exists(thumb) else None,
                    metadata=metadata,
                    visibility=visibility,
                    youtube_channel_id=yt_channel_id
                )
                
                if result.get("success"):
                    yt_vid_id = result.get("video_id", "")
                    self.db.mark_published(video_id, yt_vid_id)
                    self.after(0, self._refresh_matrix)
                    self.after(0, lambda: messagebox.showinfo("Upload", f"✅ Upload thành công: {video.get('title', '')}"))
                else:
                    self.db.mark_failed(video_id, result.get("message", "Unknown error"))
                    self.after(0, self._refresh_matrix)
                    self.after(0, lambda: messagebox.showerror("Upload", f"❌ Upload thất bại: {result.get('message', '')}"))
                    
            except Exception as e:
                self.db.mark_failed(video["id"], str(e))
                self.after(0, self._refresh_matrix)
                self.after(0, lambda: messagebox.showerror("Upload Error", str(e)))
        
        threading.Thread(target=_worker, daemon=True).start()
    
    # ===== NAVIGATION =====
    
    def _prev_week(self):
        self.week_start -= timedelta(days=7)
        self._refresh_matrix()
    
    def _goto_today(self):
        self.week_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        self._refresh_matrix()
    
    # ===== LOGIN CHANNEL (COOKIE IMPORT) =====
    
    def _login_channel_dialog(self):
        """Dialog chọn kênh + import cookie YouTube qua Camofox."""
        dialog = ctk.CTkToplevel(self)
        dialog.title("🍪 Import Cookie YouTube")
        dialog.geometry("520x480")
        dialog.configure(fg_color=COLORS['bg_dark'])
        dialog.transient(self)
        dialog.grab_set()
        
        ctk.CTkLabel(
            dialog, text="🍪 Import Cookie để Login YouTube",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS['text']
        ).pack(padx=15, pady=(15, 5))
        
        ctk.CTkLabel(
            dialog,
            text="Bước 1: Cài extension 'cookies.txt' trên Chrome/Firefox\n"
                 "Bước 2: Vào youtube.com → export cookies ra file .txt\n"
                 "Bước 3: Chọn kênh bên dưới → chọn file cookie → Import",
            font=ctk.CTkFont(size=12),
            text_color=COLORS['text_dim'],
            justify="left"
        ).pack(padx=15, pady=(0, 10), anchor="w")
        
        # --- Channel selector ---
        ch_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        ch_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(ch_frame, text="📺 Kênh:", width=70, anchor="w").pack(side="left")
        
        ch_names = [ch.get("name", ch["id"]) for ch in self.channels]
        ch_var = ctk.StringVar(value=ch_names[0] if ch_names else "")
        ctk.CTkOptionMenu(
            ch_frame, variable=ch_var, values=ch_names,
            fg_color=COLORS['bg_input'], width=300
        ).pack(side="left", padx=5)
        
        # --- Cookie file picker ---
        file_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        file_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(file_frame, text="📄 File:", width=70, anchor="w").pack(side="left")
        
        file_var = ctk.StringVar(value="")
        file_entry = ctk.CTkEntry(
            file_frame, textvariable=file_var,
            fg_color=COLORS['bg_input'], width=280
        )
        file_entry.pack(side="left", padx=5)
        
        def _browse():
            path = filedialog.askopenfilename(
                title="Chọn file cookies.txt",
                filetypes=[("Cookie files", "*.txt"), ("All files", "*.*")]
            )
            if path:
                file_var.set(path)
        
        ctk.CTkButton(
            file_frame, text="📂", width=40, height=28,
            fg_color=COLORS['bg_hover'], hover_color=COLORS['border'],
            command=_browse
        ).pack(side="left", padx=2)
        
        # --- API Key ---
        key_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        key_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(key_frame, text="🔑 API Key:", width=70, anchor="w").pack(side="left")
        
        api_key_val = self.settings.get("camofox", {}).get("api_key", "")
        key_var = ctk.StringVar(value=api_key_val)
        ctk.CTkEntry(
            key_frame, textvariable=key_var,
            fg_color=COLORS['bg_input'], width=340, show="*"
        ).pack(side="left", padx=5)
        
        # --- Status label ---
        status_lbl = ctk.CTkLabel(
            dialog, text="",
            font=ctk.CTkFont(size=12),
            text_color=COLORS['text_dim']
        )
        status_lbl.pack(padx=15, pady=5)
        
        # --- Import button ---
        def _do_import():
            ch_name = ch_var.get()
            cookie_path = file_var.get().strip()
            api_key = key_var.get().strip()
            
            if not cookie_path:
                messagebox.showwarning("Thiếu file", "Chọn file cookies.txt trước!")
                return
            if not api_key:
                messagebox.showwarning("Thiếu API Key", 
                    "Cần CAMOFOX_API_KEY!\n\n"
                    "Set trước khi chạy server:\n"
                    "  set CAMOFOX_API_KEY=your-key\n"
                    "  npm start\n\n"
                    "Và điền key vào ô API Key ở trên.")
                return
            if not os.path.exists(cookie_path):
                messagebox.showerror("Lỗi", f"File không tồn tại: {cookie_path}")
                return
            
            # Find channel config
            ch = next((c for c in self.channels if c.get("name", c["id"]) == ch_name), None)
            if not ch:
                messagebox.showerror("Lỗi", f"Không tìm thấy kênh: {ch_name}")
                return
            
            camofox_id = ch.get("camofox_identity_id", ch["id"])
            
            status_lbl.configure(text="⏳ Đang parse cookies...", text_color=COLORS['warning'])
            dialog.update()
            
            self._do_cookie_import(camofox_id, ch_name, cookie_path, api_key, status_lbl, dialog)
        
        def _do_test():
            ch_name = ch_var.get()
            api_key = key_var.get().strip()
            ch = next((c for c in self.channels if c.get("name", c["id"]) == ch_name), None)
            if not ch:
                return
            camofox_id = ch.get("camofox_identity_id", ch["id"])
            self._test_cookie_login(camofox_id, ch_name, status_lbl, dialog)
        
        # --- Button row ---
        btn_row = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_row.pack(fill="x", padx=15, pady=(10, 5))
        
        ctk.CTkButton(
            btn_row, text="🍪 Import Cookies", height=38,
            fg_color="#7c3aed", hover_color="#6d28d9",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=_do_import
        ).pack(side="left", fill="x", expand=True, padx=(0, 3))
        
        ctk.CTkButton(
            btn_row, text="🔍 Test Login", height=38,
            fg_color=COLORS['info'], hover_color="#2563eb",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=_do_test
        ).pack(side="right", fill="x", expand=True, padx=(3, 0))

        # --- Login Manual Button ---
        ctk.CTkButton(
            dialog, text="🔑 Đăng nhập Thủ công (Hiện trình duyệt)", height=38,
            fg_color="#059669", hover_color="#047857",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._login_manual_gui(
                next((c for c in self.channels if c.get("name", c["id"]) == ch_var.get()), None),
                status_lbl, dialog
            )
        ).pack(fill="x", padx=15, pady=(5, 0))
        
        # --- Instructions ---
        help_frame = ctk.CTkFrame(dialog, fg_color=COLORS['bg_card'], corner_radius=8)
        help_frame.pack(fill="x", padx=15, pady=(5, 15))
        
        ctk.CTkLabel(
            help_frame,
            text="💡 Hướng dẫn:\n"
                 "1. Cài extension 'Get cookies.txt LOCALLY' trên Chrome\n"
                 "2. Vào youtube.com, đăng nhập Google account\n"
                 "3. Click icon extension → Export → lưu file .txt\n"
                 "4. Chọn file đó ở trên → Import → Test Login",
            font=ctk.CTkFont(size=11),
            text_color=COLORS['text_dim'],
            justify="left"
        ).pack(padx=10, pady=8, anchor="w")
    
    def _parse_netscape_cookies(self, filepath: str) -> list:
        """Parse file cookies.txt (Netscape format) -> list Playwright cookie objects."""
        cookies = []
        yt_domains = [".youtube.com", ".google.com", "youtube.com", "google.com",
                      ".accounts.google.com", ".studio.youtube.com",
                      ".googleapis.com", ".googlevideo.com", ".gstatic.com"]
        
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"): continue
                    
                    parts = line.split("\t")
                    if len(parts) < 7:
                        parts = line.split() # Fallback for space-delimited
                        if len(parts) < 7: continue
                    
                    domain = parts[0]
                    if not any(domain.endswith(d) or domain == d.lstrip(".") for d in yt_domains):
                        continue
                    
                    try:
                        cookie = {
                            "name": parts[5].strip(),
                            "value": parts[6].strip(),
                            "domain": domain if domain.startswith(".") else f".{domain}",
                            "path": parts[2].strip(),
                            "expires": int(parts[4].strip()) if parts[4].strip() != "0" else -1,
                            "httpOnly": False,
                            "secure": parts[3].strip().upper() == "TRUE",
                            "sameSite": "Lax"
                        }
                        if cookie["name"]: cookies.append(cookie)
                    except: continue
        except Exception as e:
            print(f"Cookie Parse Error: {e}")
        return cookies

    def _do_cookie_import(self, camofox_id: str, channel_name: str, 
                          cookie_path: str, api_key: str, 
                          status_lbl, dialog):
        """Parse cookies.txt và import vào Camofox."""
        try:
            # 1. Parse cookies
            cookies = self._parse_netscape_cookies(cookie_path)
            
            if not cookies:
                status_lbl.configure(
                    text="❌ Không tìm thấy cookie YouTube/Google trong file!\n"
                         "Kiểm tra: file có đúng Netscape format không?",
                    text_color=COLORS['error']
                )
                return
            
            status_lbl.configure(
                text=f"⏳ Tìm thấy {len(cookies)} cookies. Đang import...",
                text_color=COLORS['info']
            )
            dialog.update()
            
            # 2. Import vào Camofox
            from workers.camofox_worker import CamofoxBrowser
            import requests as req
            
            camofox_cfg = self.settings.get("camofox", {})
            server_url = camofox_cfg.get("server_url", "http://localhost:9377")
            browser = CamofoxBrowser(server_url)
            
            # Check server
            try:
                health = browser.health()
                if not health.get("ok", False):
                    raise Exception("Server not OK")
            except:
                status_lbl.configure(
                    text="❌ Camofox server không chạy! (port 9377)\n"
                         "Chạy: cd D:\\K\\camofox-browser && npm start",
                    text_color=COLORS['error']
                )
                return
            
            # 3. Import cookies
            try:
                result = browser.import_cookies(camofox_id, cookies, api_key)
            except req.exceptions.HTTPError as http_err:
                # Show server response for debugging
                resp_text = ""
                if http_err.response is not None:
                    try:
                        resp_json = http_err.response.json()
                        resp_text = resp_json.get("error", str(resp_json))
                    except:
                        resp_text = http_err.response.text[:150]
                status_lbl.configure(
                    text=f"❌ HTTP {http_err.response.status_code}: {resp_text}",
                    text_color=COLORS['error']
                )
                return
            
            if result.get("ok"):
                count = result.get("count", len(cookies))
                
                # Check which critical Google auth cookies were found
                critical = ["SID", "HSID", "SSID", "APISID", "SAPISID", 
                            "__Secure-1PSID", "__Secure-3PSID", "LOGIN_INFO"]
                found_names = {c["name"] for c in cookies}
                found_critical = [n for n in critical if n in found_names]
                missing_critical = [n for n in critical if n not in found_names]
                
                info_text = f"✅ Import {count} cookies cho '{channel_name}'\n"
                info_text += f"🔑 Auth cookies: {', '.join(found_critical) if found_critical else 'KHÔNG CÓ!'}\n"
                if missing_critical:
                    info_text += f"⚠️ Thiếu: {', '.join(missing_critical[:4])}"
                    
                status_lbl.configure(
                    text=info_text,
                    text_color=COLORS['success'] if found_critical else COLORS['warning']
                )
            else:
                status_lbl.configure(
                    text=f"❌ Import thất bại: {result.get('error', 'Unknown')}",
                    text_color=COLORS['error']
                )
                
        except Exception as e:
            error_msg = str(e)[:150]
            status_lbl.configure(
                text=f"❌ Lỗi: {error_msg}",
                text_color=COLORS['error']
            )
    
    def _test_cookie_login(self, camofox_id: str, channel_name: str, status_lbl, dialog):
        """Mở YouTube Studio qua Camofox để test xem cookie login có hoạt động."""
        try:
            from workers.camofox_worker import CamofoxBrowser
            import time
            
            camofox_cfg = self.settings.get("camofox", {})
            server_url = camofox_cfg.get("server_url", "http://localhost:9377")
            browser = CamofoxBrowser(server_url)
            
            try:
                health = browser.health()
                if not health.get("ok", False):
                    raise Exception("Server not OK")
            except:
                status_lbl.configure(
                    text="❌ Camofox server không chạy!",
                    text_color=COLORS['error']
                )
                return
            
            status_lbl.configure(
                text="🔍 Đang mở YouTube Studio để test...",
                text_color=COLORS['info']
            )
            dialog.update()
            
            # Mở YouTube Studio
            result = browser.open_tab(camofox_id, "https://studio.youtube.com")
            tab_id = result.get("targetId") or result.get("tabId")
            
            if not tab_id:
                status_lbl.configure(
                    text="❌ Không mở được tab",
                    text_color=COLORS['error']
                )
                return
            
            # Đợi page load
            time.sleep(5)
            
            try:
                snap = browser.snapshot(camofox_id, tab_id)
                url = snap.get("url", "")
                page_content = snap.get("snapshot", "")[:500]
                
                if "accounts.google.com" in url or "signin" in url.lower():
                    status_lbl.configure(
                        text=f"❌ CHƯA LOGIN! Redirect đến login page.\n"
                             f"URL: {url[:80]}\n"
                             f"Cookie có thể hết hạn hoặc thiếu.",
                        text_color=COLORS['error']
                    )
                elif "studio.youtube.com" in url:
                    status_lbl.configure(
                        text=f"✅ LOGIN THÀNH CÔNG!\n"
                             f"URL: {url[:80]}",
                        text_color=COLORS['success']
                    )
                else:
                    status_lbl.configure(
                        text=f"⚠️ URL không rõ: {url[:80]}\n"
                             f"Content: {page_content[:100]}",
                        text_color=COLORS['warning']
                    )
            finally:
                try:
                    browser.close_tab(camofox_id, tab_id)
                except:
                    pass
                    
        except Exception as e:
            status_lbl.configure(
                text=f"❌ Test lỗi: {str(e)[:100]}",
                text_color=COLORS['error']
            )
    
    def _prev_week(self):
        self.week_start -= timedelta(days=7)
        self._refresh_matrix()
    
    def _next_week(self):
        self.week_start += timedelta(days=7)
        self._refresh_matrix()
    
    def _login_manual_gui(self, channel_config, status_lbl, dialog):
        """Mở trình duyệt để anh Kei tự đăng nhập bằng tay."""
        if not channel_config: return
        
        try:
            from workers.camofox_worker import CamofoxBrowser
            camofox_cfg = self.settings.get("camofox", {})
            server_url = camofox_cfg.get("server_url", "http://localhost:9377")
            browser = CamofoxBrowser(server_url)
            
            camofox_id = channel_config.get("camofox_identity_id", channel_config["id"])
            
            status_lbl.configure(text=f"🚀 Đang mở trình duyệt cho: {channel_config.get('name')}...", text_color=COLORS['info'])
            dialog.update()
            
            # Mở YouTube Studio
            browser.open_tab(camofox_id, "https://studio.youtube.com")
            
            status_lbl.configure(
                text="✅ Trình duyệt đã mở!\n"
                     "Anh hãy đăng nhập trực tiếp trên cửa sổ Firefox vừa hiện ra.\n"
                     "Xong xuôi anh cứ tắt cửa sổ đó, hệ thống sẽ tự lưu hồ sơ.",
                text_color=COLORS['success']
            )
        except Exception as e:
            status_lbl.configure(text=f"❌ Lỗi: {str(e)}", text_color=COLORS['error'])
    
    def _goto_today(self):
        today = datetime.now()
        self.week_start = today - timedelta(days=today.weekday())
        self._refresh_matrix()


class PostManagerStandalone(ctk.CTk):
    """Standalone wrapper khi chạy trực tiếp."""
    
    def __init__(self):
        super().__init__()
        self.title("3K Post Manager")
        self.geometry("1500x850")
        self.configure(fg_color=COLORS['bg_dark'])
        
        # Embed PostManagerApp as a frame
        pm = PostManagerApp.__new__(PostManagerApp)
        ctk.CTkToplevel.__init__(pm, self)
        # Instead, just create PostManagerApp directly
        self.withdraw()
        self.pm = PostManagerApp(self)
        self.pm.protocol("WM_DELETE_WINDOW", self._on_close)
    
    def _on_close(self):
        self.pm.destroy()
        self.destroy()


def open_post_manager(parent=None):
    """Helper để mở Post Manager từ code khác."""
    pm = PostManagerApp(parent)
    return pm


if __name__ == "__main__":
    app = ctk.CTk()
    app.withdraw()
    pm = PostManagerApp(app)
    pm.protocol("WM_DELETE_WINDOW", lambda: (pm.destroy(), app.destroy()))
    app.mainloop()
