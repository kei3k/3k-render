"""
Schedule Database - Quản lý central_schedule.json
CRUD + Smart Slotting + Timezone-aware scheduling cho 60 kênh.
"""
import os
import json
import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Dict

logger = logging.getLogger(__name__)

# Timezone mapping phổ biến (offset tĩnh, đủ dùng)
TIMEZONE_OFFSETS = {
    "UTC": 0,
    "America/New_York": -5,    # EST (đông nước Mỹ)
    "America/Chicago": -6,     # CST (trung tâm Mỹ)
    "America/Denver": -7,      # MST (núi Mỹ)
    "America/Los_Angeles": -8, # PST (tây nước Mỹ)
    "Europe/London": 0,        # GMT
    "Europe/Paris": 1,         # CET
    "Europe/Berlin": 1,
    "Asia/Tokyo": 9,           # JST
    "Asia/Seoul": 9,           # KST
    "Asia/Ho_Chi_Minh": 7,     # ICT (Việt Nam)
    "Asia/Bangkok": 7,
    "Asia/Singapore": 8,
    "Australia/Sydney": 11,    # AEDT
    "America/Sao_Paulo": -3,
    "Asia/Dubai": 4,
    "Asia/Kolkata": 5.5,       # IST (Ấn Độ, +5:30)
}

# Video status constants
STATUS_RENDERED  = "rendered"
STATUS_APPROVED  = "approved"
STATUS_SCHEDULED = "scheduled"
STATUS_PUBLISHED = "published"
STATUS_FAILED    = "failed"

VALID_STATUSES = [STATUS_RENDERED, STATUS_APPROVED, STATUS_SCHEDULED, STATUS_PUBLISHED, STATUS_FAILED]


def _tz_offset_hours(tz_name: str) -> float:
    """Get timezone offset in hours from name."""
    return TIMEZONE_OFFSETS.get(tz_name, 0)


def _local_to_utc(local_dt: datetime, tz_name: str) -> datetime:
    """Convert local datetime to UTC."""
    offset = _tz_offset_hours(tz_name)
    return local_dt - timedelta(hours=offset)


def _utc_to_local(utc_dt: datetime, tz_name: str) -> datetime:
    """Convert UTC datetime to local."""
    offset = _tz_offset_hours(tz_name)
    return utc_dt + timedelta(hours=offset)


class ScheduleDB:
    """
    Central schedule database.
    Mọi thao tác đọc/ghi đều qua SafeJSONFile (có file lock).
    """
    
    def __init__(self, schedule_path: str = None):
        from modules.file_lock import SafeJSONFile
        
        if schedule_path is None:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            schedule_path = os.path.join(root, "schedule", "central_schedule.json")
        
        os.makedirs(os.path.dirname(schedule_path), exist_ok=True)
        
        self.db = SafeJSONFile(schedule_path, default_data={"videos": []})
    
    # ========================
    # CRUD Operations
    # ========================
    
    def add_video(self, video_path: str, channel_id: str, 
                  title: str = "", description: str = "", tags: list = None,
                  target_timezone: str = "UTC", metadata: dict = None) -> str:
        """
        Thêm video mới với status=rendered.
        Returns: video_id (UUID)
        """
        video_id = str(uuid.uuid4())[:8]
        entry = {
            "id": video_id,
            "video_path": os.path.abspath(video_path) if video_path else "",
            "channel_id": channel_id,
            "title": title,
            "description": description,
            "tags": tags or [],
            "status": STATUS_RENDERED,
            "publish_time": None,
            "target_timezone": target_timezone,
            "created_at": datetime.utcnow().isoformat() + "Z",
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "metadata": metadata or {}
        }
        
        def _add(data):
            data.setdefault("videos", [])
            data["videos"].append(entry)
            return data
        
        self.db.update(_add)
        logger.info(f"Added video {video_id}: {title} → {channel_id}")
        return video_id
    
    def approve_video(self, video_id: str) -> bool:
        """Chuyển video từ rendered → approved."""
        return self._change_status(video_id, STATUS_RENDERED, STATUS_APPROVED)
    
    def schedule_video(self, video_id: str, publish_time_utc: str) -> bool:
        """
        Chuyển video → scheduled + set publish_time (UTC ISO 8601).
        Chấp nhận từ bất kỳ status nào (rendered, approved, failed).
        """
        def _schedule(data):
            for v in data.get("videos", []):
                if v["id"] == video_id and v["status"] in (
                    STATUS_RENDERED, STATUS_APPROVED, STATUS_FAILED, STATUS_SCHEDULED
                ):
                    v["status"] = STATUS_SCHEDULED
                    v["publish_time"] = publish_time_utc
                    v["updated_at"] = datetime.utcnow().isoformat() + "Z"
                    return data
            return data
        
        self.db.update(_schedule)
        return True
    
    def mark_published(self, video_id: str, youtube_video_id: str = None) -> bool:
        """Chuyển video từ scheduled → published."""
        def _publish(data):
            for v in data.get("videos", []):
                if v["id"] == video_id:
                    v["status"] = STATUS_PUBLISHED
                    v["updated_at"] = datetime.utcnow().isoformat() + "Z"
                    if youtube_video_id:
                        v.setdefault("metadata", {})["youtube_video_id"] = youtube_video_id
                    return data
            return data
        
        self.db.update(_publish)
        return True
    
    def mark_failed(self, video_id: str, error: str = "") -> bool:
        """Đánh dấu video bị lỗi."""
        def _fail(data):
            for v in data.get("videos", []):
                if v["id"] == video_id:
                    v["status"] = STATUS_FAILED
                    v["updated_at"] = datetime.utcnow().isoformat() + "Z"
                    v.setdefault("metadata", {})["error"] = error
                    return data
            return data
        
        self.db.update(_fail)
        return True
    
    def delete_video(self, video_id: str) -> bool:
        """Xóa video khỏi schedule."""
        def _delete(data):
            data["videos"] = [v for v in data.get("videos", []) if v["id"] != video_id]
            return data
        
        self.db.update(_delete)
        return True
    
    def update_video(self, video_id: str, **kwargs) -> bool:
        """Cập nhật thông tin video (title, description, tags, publish_time, ...)."""
        def _update(data):
            for v in data.get("videos", []):
                if v["id"] == video_id:
                    for key, val in kwargs.items():
                        if key in v:
                            v[key] = val
                    v["updated_at"] = datetime.utcnow().isoformat() + "Z"
                    return data
            return data
        
        self.db.update(_update)
        return True
    
    def _change_status(self, video_id: str, from_status: str, to_status: str) -> bool:
        """Generic status change."""
        def _change(data):
            for v in data.get("videos", []):
                if v["id"] == video_id and v["status"] == from_status:
                    v["status"] = to_status
                    v["updated_at"] = datetime.utcnow().isoformat() + "Z"
                    return data
            return data
        
        self.db.update(_change)
        return True
    
    # ========================
    # Query Operations
    # ========================
    
    def get_all(self) -> List[dict]:
        """Lấy tất cả videos."""
        return self.db.read().get("videos", [])
    
    def get_by_id(self, video_id: str) -> Optional[dict]:
        """Tìm video theo ID."""
        for v in self.get_all():
            if v["id"] == video_id:
                return v
        return None
    
    def get_by_status(self, status: str) -> List[dict]:
        """Lấy videos theo status."""
        return [v for v in self.get_all() if v.get("status") == status]
    
    def get_by_channel(self, channel_id: str) -> List[dict]:
        """Lấy videos của 1 channel."""
        return [v for v in self.get_all() if v.get("channel_id") == channel_id]
    
    def get_by_channel_and_date(self, channel_id: str, date: datetime) -> List[dict]:
        """Lấy videos của 1 channel trong 1 ngày (theo target timezone)."""
        results = []
        for v in self.get_by_channel(channel_id):
            pt = v.get("publish_time")
            if not pt:
                continue
            try:
                pub_utc = datetime.fromisoformat(pt.replace("Z", "+00:00")).replace(tzinfo=None)
                tz = v.get("target_timezone", "UTC")
                pub_local = _utc_to_local(pub_utc, tz)
                if pub_local.date() == date.date():
                    results.append(v)
            except: continue
        return results
    
    def get_matrix_data(self, channels: List[str], start_date: datetime, days: int = 7) -> Dict:
        """
        Build matrix data cho GUI: {channel_id: {date_str: [videos]}}.
        """
        matrix = {}
        all_videos = self.get_all()
        
        for ch in channels:
            matrix[ch] = {}
            for d in range(days):
                day = start_date + timedelta(days=d)
                day_str = day.strftime("%Y-%m-%d")
                matrix[ch][day_str] = []
        
        for v in all_videos:
            ch = v.get("channel_id")
            if ch not in matrix:
                continue
            
            pt = v.get("publish_time")
            if pt:
                try:
                    pub_utc = datetime.fromisoformat(pt.replace("Z", "+00:00")).replace(tzinfo=None)
                    tz = v.get("target_timezone", "UTC")
                    pub_local = _utc_to_local(pub_utc, tz)
                    day_str = pub_local.strftime("%Y-%m-%d")
                    if day_str in matrix[ch]:
                        matrix[ch][day_str].append(v)
                except: continue
            else:
                # Unscheduled → put in "unscheduled" bucket
                matrix[ch].setdefault("unscheduled", []).append(v)
        
        return matrix
    
    # ========================
    # Smart Slotting
    # ========================
    
    def auto_schedule_approved(self, channels_config: List[dict], 
                                start_date: datetime = None,
                                min_gap_minutes: int = 30) -> int:
        """
        Tự động schedule tất cả video approved vào slot trống.
        
        channels_config: list of {"id": "...", "target_timezone": "...", 
                                   "golden_hours": [19, 20], "videos_per_day": 1}
        
        Returns: số video đã được schedule.
        """
        if start_date is None:
            start_date = datetime.utcnow()
        
        approved = self.get_by_status(STATUS_APPROVED)
        if not approved:
            return 0
        
        # Build channel config lookup
        ch_config = {c["id"]: c for c in channels_config}
        
        # Group approved videos by channel
        by_channel = {}
        for v in approved:
            by_channel.setdefault(v["channel_id"], []).append(v)
        
        scheduled_count = 0
        
        for channel_id, videos in by_channel.items():
            config = ch_config.get(channel_id, {})
            tz_name = config.get("target_timezone", "UTC")
            golden_hours = config.get("golden_hours", [10, 14, 18, 19, 20])
            max_per_day = config.get("videos_per_day", 1)
            
            # Get existing scheduled videos for this channel
            existing = [v for v in self.get_by_channel(channel_id) 
                       if v.get("status") in (STATUS_SCHEDULED, STATUS_PUBLISHED)]
            
            # Build occupied slots set {date_str: [hour]}
            occupied = {}
            for v in existing:
                pt = v.get("publish_time")
                if pt:
                    try:
                        pub_utc = datetime.fromisoformat(pt.replace("Z", "+00:00")).replace(tzinfo=None)
                        pub_local = _utc_to_local(pub_utc, tz_name)
                        day_str = pub_local.strftime("%Y-%m-%d")
                        occupied.setdefault(day_str, []).append(pub_local)
                    except: continue
            
            # Assign slots
            for video in videos:
                slot = self._find_next_slot(
                    start_date, tz_name, golden_hours, max_per_day, 
                    occupied, min_gap_minutes
                )
                if slot:
                    slot_utc = _local_to_utc(slot, tz_name)
                    publish_str = slot_utc.strftime("%Y-%m-%dT%H:%M:%S") + "Z"
                    self.schedule_video(video["id"], publish_str)
                    
                    # Track this slot as occupied
                    day_str = slot.strftime("%Y-%m-%d")
                    occupied.setdefault(day_str, []).append(slot)
                    scheduled_count += 1
        
        logger.info(f"Auto-scheduled {scheduled_count} videos")
        return scheduled_count
    
    def _find_next_slot(self, start_date: datetime, tz_name: str,
                        golden_hours: List[int], max_per_day: int,
                        occupied: dict, min_gap_minutes: int,
                        max_days_ahead: int = 30) -> Optional[datetime]:
        """
        Tìm slot trống tiếp theo cho channel.
        Ưu tiên golden hours, giãn cách min_gap_minutes.
        """
        local_now = _utc_to_local(start_date, tz_name)
        
        for day_offset in range(max_days_ahead):
            day = local_now + timedelta(days=day_offset)
            day_str = day.strftime("%Y-%m-%d")
            
            day_slots = occupied.get(day_str, [])
            
            # Check max per day
            if len(day_slots) >= max_per_day:
                continue
            
            # Try golden hours first
            for hour in sorted(golden_hours):
                candidate = day.replace(hour=hour, minute=0, second=0, microsecond=0)
                
                # Skip past times
                if candidate <= local_now:
                    continue
                
                # Check gap with existing slots
                too_close = False
                for existing in day_slots:
                    gap = abs((candidate - existing).total_seconds()) / 60
                    if gap < min_gap_minutes:
                        too_close = True
                        break
                
                if not too_close:
                    return candidate
            
            # If golden hours full, try other hours (8:00 - 22:00)
            for hour in range(8, 23):
                if hour in golden_hours:
                    continue
                candidate = day.replace(hour=hour, minute=0, second=0, microsecond=0)
                if candidate <= local_now:
                    continue
                
                too_close = False
                for existing in day_slots:
                    gap = abs((candidate - existing).total_seconds()) / 60
                    if gap < min_gap_minutes:
                        too_close = True
                        break
                
                if not too_close:
                    return candidate
        
        return None
    
    def approve_all_rendered(self) -> int:
        """Duyệt tất cả video rendered → approved. Returns count."""
        rendered = self.get_by_status(STATUS_RENDERED)
        count = 0
        for v in rendered:
            self.approve_video(v["id"])
            count += 1
        return count
    
    def get_ready_to_upload(self) -> List[dict]:
        """Lấy tất cả video scheduled có publish_time <= now (cần upload)."""
        now_utc = datetime.utcnow()
        result = []
        for v in self.get_by_status(STATUS_SCHEDULED):
            pt = v.get("publish_time")
            if pt:
                try:
                    pub_utc = datetime.fromisoformat(pt.replace("Z", "+00:00")).replace(tzinfo=None)
                    if pub_utc <= now_utc + timedelta(hours=24):  # Upload trước 24h
                        result.append(v)
                except: continue
        return result
    
    def get_stats(self) -> dict:
        """Thống kê tổng quan."""
        all_v = self.get_all()
        return {
            "total": len(all_v),
            "rendered": sum(1 for v in all_v if v["status"] == STATUS_RENDERED),
            "approved": sum(1 for v in all_v if v["status"] == STATUS_APPROVED),
            "scheduled": sum(1 for v in all_v if v["status"] == STATUS_SCHEDULED),
            "published": sum(1 for v in all_v if v["status"] == STATUS_PUBLISHED),
            "failed": sum(1 for v in all_v if v["status"] == STATUS_FAILED),
        }
