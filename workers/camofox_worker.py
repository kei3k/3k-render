"""
Camofox Worker — Upload YouTube qua browser automation.
Gọi camofox-browser REST API (port 9377) để tự động:
1. Mở YouTube Studio
2. Upload video + thumbnail
3. Điền metadata (title, description, tags)
4. Copyright check
5. Set visibility + Publish
"""
import os
import time
import json
import logging
import requests
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# Trạng thái upload
STATUS_INIT = "INIT"
STATUS_UPLOADING = "UPLOADING"
STATUS_PROCESSING = "PROCESSING"
STATUS_COPYRIGHT_CHECK = "COPYRIGHT_CHECK"
STATUS_COPYRIGHT_PASS = "COPYRIGHT_CHECK_PASS"
STATUS_COPYRIGHT_ISSUE = "COPYRIGHT_ISSUE"
STATUS_PUBLISHING = "PUBLISHING"
STATUS_SUCCESS = "SUCCESS"
STATUS_FAILED = "FAILED"

# Selectors cho YouTube Studio - Dựa trên quan sát thực tế (Feb 2026)
# Mỗi key là list, selector đầu tiên là chính xác nhất, còn lại là fallback
YTS = {
    # Create/Upload button trên trang chính Studio
    "create_btn": ['#upload-icon', '#upload-icon yt-icon', '#create-icon', 'ytcp-button#create-icon'],
    
    # Upload videos option trong dropdown  
    "upload_option": ['tp-yt-paper-item#text-item-0', 'tp-yt-paper-item:first-child'],
    
    # Select files button trong upload dialog
    "select_files_btn": ['#select-files-button button', '#select-files-button', '#select-files-button ytcp-button-shape button'],
    
    # Hidden file input (dùng setInputFiles - bypass file dialog)
    "file_input": ['input[type="file"]', 'input[type="file"][accept="video/*"]'],
    
    # Title field (contenteditable div)
    "title_input": [
        'ytcp-video-title ytcp-social-suggestion-input div',
        'ytcp-video-title #textbox', 
        '#title-textarea #textbox', 
        'div#textbox.ytcp-social-suggestions-textbox'
    ],
    
    # Description field
    "desc_input": [
        'ytcp-video-description ytcp-social-suggestion-input div',
        'ytcp-video-description #textbox', 
        'div#description-textarea #textbox'
    ],
    
    # Tags
    "show_more_btn": ['ytcp-button#toggle-button', '#toggle-button'],
    "tags_input": ['input[aria-label="Tags"]', '#tags-container input'],
    
    # Thumbnail
    "thumbnail_input": ['input#file-loader', 'input[type="file"][accept="image/*"]'],
    
    # Next button (trong upload dialog)
    "next_btn": [
        'ytcp-uploads-dialog ytcp-button#next-button button',
        '#next-button button',
        '#next-button', 
        'ytcp-button#next-button'
    ],
    
    # Done/Publish button
    "done_btn": ['#done-button button', '#done-button', 'ytcp-button#done-button'],
    
    # Visibility - radio buttons
    "public_radio": ['tp-yt-paper-radio-button[name="PUBLIC"]', '#public-button'],
    "private_radio": ['tp-yt-paper-radio-button[name="PRIVATE"]', '#private-radio-button'],
    "unlisted_radio": ['tp-yt-paper-radio-button[name="UNLISTED"]', '#unlisted-radio-button'],
    "schedule_radio": ['tp-yt-paper-radio-button[name="SCHEDULE"]'],
    
    # Made for kids
    "not_for_kids": ['tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]'],
    "made_for_kids": ['tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_MFK"]'],
    
    # Copyright check
    "copyright_status": ['#checks-container'],
}


class CamofoxBrowser:
    """HTTP client wrapper cho camofox-browser server."""
    
    def __init__(self, base_url: str = "http://localhost:9377"):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
    
    def health(self) -> dict:
        r = self.session.get(f"{self.base_url}/health", timeout=5)
        return r.json()
    
    def open_tab(self, user_id: str, url: str) -> dict:
        r = self.session.post(f"{self.base_url}/tabs/open", json={
            "userId": user_id, "url": url
        }, timeout=30)
        r.raise_for_status()
        return r.json()
    
    def navigate(self, user_id: str, target_id: str, url: str) -> dict:
        r = self.session.post(f"{self.base_url}/navigate", json={
            "userId": user_id, "targetId": target_id, "url": url
        }, timeout=30)
        r.raise_for_status()
        return r.json()
    
    def snapshot(self, user_id: str, target_id: str) -> dict:
        r = self.session.get(f"{self.base_url}/snapshot", params={
            "userId": user_id, "targetId": target_id
        }, timeout=15)
        r.raise_for_status()
        return r.json()
    
    def act(self, user_id: str, target_id: str, kind: str, **params) -> dict:
        data = {"userId": user_id, "targetId": target_id, "kind": kind}
        data.update(params)
        r = self.session.post(f"{self.base_url}/act", json=data, timeout=60)
        r.raise_for_status()
        return r.json()

    def click(self, user_id: str, target_id: str, selector: str = None, ref: str = None) -> dict:
        kwargs = {}
        if selector:
            kwargs["selector"] = selector
        if ref:
            kwargs["ref"] = ref
        return self.act(user_id, target_id, "click", **kwargs)

    def type_text(self, user_id: str, target_id: str, text: str, selector: str = None, ref: str = None) -> dict:
        kwargs = {"text": text}
        if selector:
            kwargs["selector"] = selector
        if ref:
            kwargs["ref"] = ref
        return self.act(user_id, target_id, "type", **kwargs)
    
    def set_input_files(self, user_id: str, target_id: str, files: list, selector: str = None, ref: str = None) -> dict:
        kwargs = {"files": files}
        if selector:
            kwargs["selector"] = selector
        if ref:
            kwargs["ref"] = ref
        return self.act(user_id, target_id, "setInputFiles", **kwargs)
    
    def evaluate(self, user_id: str, target_id: str, script: str) -> dict:
        return self.act(user_id, target_id, "evaluate", script=script)
    
    def wait(self, user_id: str, target_id: str, time_ms: int = None, text: str = None) -> dict:
        kwargs = {}
        if time_ms:
            kwargs["timeMs"] = time_ms
        if text:
            kwargs["text"] = text
        return self.act(user_id, target_id, "wait", **kwargs)
    
    def press(self, user_id: str, target_id: str, key: str) -> dict:
        return self.act(user_id, target_id, "press", key=key)
    
    def screenshot(self, user_id: str, tab_id: str) -> bytes:
        r = self.session.get(f"{self.base_url}/tabs/{tab_id}/screenshot", 
                            params={"userId": user_id}, timeout=15)
        r.raise_for_status()
        return r.content
    
    def close_tab(self, user_id: str, target_id: str) -> dict:
        return self.act(user_id, target_id, "close")
    
    def close_session(self, user_id: str) -> dict:
        r = self.session.delete(f"{self.base_url}/sessions/{user_id}", 
                               json={"userId": user_id}, timeout=10)
        return r.json()
    
    def import_cookies(self, user_id: str, cookies: list, api_key: str) -> dict:
        """Import cookies vào session của user (cần CAMOFOX_API_KEY)."""
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }
        r = requests.post(
            f"{self.base_url}/sessions/{user_id}/cookies",
            json={"cookies": cookies},
            headers=headers,
            timeout=15
        )
        r.raise_for_status()
        return r.json()


class CamofoxUploader:
    """
    Upload video lên YouTube qua Camofox browser automation.
    
    Sử dụng camofox-browser HTTP API để điều khiển browser,
    mỗi kênh YouTube sử dụng 1 userId riêng (giữ cookie riêng).
    """
    
    def __init__(
        self,
        camofox_url: str = "http://localhost:9377",
        log_callback: Optional[Callable] = None
    ):
        self.browser = CamofoxBrowser(camofox_url)
        self.log_callback = log_callback
        self._status = STATUS_INIT
    
    def log(self, message: str, level: str = "info"):
        prefix = {
            "info": "📤",
            "success": "✅",
            "warning": "⚠️",
            "error": "❌"
        }.get(level, "●")
        
        full_msg = f"[CAMOFOX] {prefix} {message}"
        logger.log(getattr(logging, level.upper(), logging.INFO), full_msg)
        
        if self.log_callback:
            try:
                self.log_callback(full_msg)
            except:
                pass
    
    def _set_status(self, status: str):
        self._status = status
        self.log(f"Status: {status}")
    
    @property
    def status(self):
        return self._status
    
    def check_server(self) -> bool:
        """Kiểm tra camofox-browser server có đang chạy không."""
        try:
            result = self.browser.health()
            return result.get("ok", False)
        except:
            return False
    
    def _take_debug_screenshot(self, user_id: str, tab_id: str, name: str):
        """Chụp ảnh màn hình để debug khi có lỗi."""
        try:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            screenshot_dir = os.path.join(root, "logs", "debug_screenshots")
            os.makedirs(screenshot_dir, exist_ok=True)
            
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{ts}_{name}.png"
            path = os.path.join(screenshot_dir, filename)
            
            content = self.browser.screenshot(user_id, tab_id)
            with open(path, "wb") as f:
                f.write(content)
            self.log(f"📸 Đã chụp ảnh debug: {filename}", "warning")
        except Exception as e:
            self.log(f"Lỗi chụp ảnh debug: {e}", "error")

    def _smart_click(self, user_id: str, tab_id: str, selector_key: str, wait_ms: int = 500) -> bool:
        """Thử click qua danh sách các selector dự phòng."""
        selectors = YTS.get(selector_key, [])
        if isinstance(selectors, str): selectors = [selectors]
        
        for sel in selectors:
            try:
                self.browser.click(user_id, tab_id, selector=sel)
                if wait_ms: time.sleep(wait_ms / 1000)
                return True
            except:
                continue
        return False

    def _smart_type(self, user_id: str, tab_id: str, selector_key: str, text: str, clear: bool = False) -> bool:
        """Thử type qua danh sách các selector dự phòng."""
        selectors = YTS.get(selector_key, [])
        if isinstance(selectors, str): selectors = [selectors]
        
        for sel in selectors:
            try:
                self.browser.click(user_id, tab_id, selector=sel)
                time.sleep(0.5)
                if clear:
                    self.browser.press(user_id, tab_id, "Control+a")
                    self.browser.press(user_id, tab_id, "Backspace")
                    time.sleep(0.3)
                self.browser.type_text(user_id, tab_id, text, selector=sel)
                return True
            except:
                continue
        return False

    def _smart_set_files(self, user_id: str, tab_id: str, selector_key: str, files: list) -> bool:
        """Thử set files qua danh sách các selector dự phòng."""
        selectors = YTS.get(selector_key, [])
        if isinstance(selectors, str): selectors = [selectors]
        
        for sel in selectors:
            try:
                self.browser.set_input_files(user_id, tab_id, files=files, selector=sel)
                return True
            except:
                continue
        return False

    def _smart_type_contenteditable(self, user_id: str, tab_id: str, selector_key: str, text: str) -> bool:
        """Type vào contenteditable div bằng JavaScript (cho ô description)."""
        selectors = YTS.get(selector_key, [])
        if isinstance(selectors, str): selectors = [selectors]
        
        # Escape text cho JavaScript
        safe_text = text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\r', '')
        
        for sel in selectors:
            try:
                # Click vào field trước
                self.browser.click(user_id, tab_id, selector=sel)
                time.sleep(0.5)
                
                # Dùng JavaScript để set nội dung
                js = f"""
                    (() => {{
                        const el = document.querySelector('{sel}');
                        if (el) {{
                            el.focus();
                            el.textContent = "{safe_text}";
                            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            return true;
                        }}
                        return false;
                    }})()
                """
                result = self.browser.evaluate(user_id, tab_id, js)
                if result.get("result"):
                    return True
            except:
                continue
        return False

    def upload_video(
        self,
        channel_id: str,
        video_path: str,
        thumbnail_path: str = None,
        metadata: dict = None,
        visibility: str = "PUBLIC",
        youtube_channel_id: str = None,
        wait_copyright: bool = True
    ) -> dict:
        """
        Upload video lên YouTube Studio (Bản cải tiến Robust).
        """
        from datetime import datetime
        metadata = metadata or {}
        video_path = os.path.abspath(video_path)
        
        if not os.path.exists(video_path):
            return {"success": False, "status": STATUS_FAILED, "message": f"Video không tồn tại: {video_path}"}
        
        video_name = os.path.basename(video_path)
        self.log(f"🚀 Bắt đầu upload: {video_name}")
        
        if not self.check_server():
            return {"success": False, "status": STATUS_FAILED, "message": "Camofox server không chạy (9377)"}
        
        tab_id = None
        try:
            # 2. Mở YouTube Studio (trang chính, KHÔNG phải URL upload)
            studio_url = "https://studio.youtube.com"
            if youtube_channel_id:
                studio_url = f"https://studio.youtube.com/channel/{youtube_channel_id}"
            
            self.log(f"Mở YouTube Studio: {studio_url}")
            result = self.browser.open_tab(channel_id, studio_url)
            tab_id = result.get("targetId") or result.get("tabId")
            
            if not tab_id:
                return {"success": False, "status": STATUS_FAILED, "message": "Không mở được tab"}
            
            time.sleep(8)  # YouTube Studio load khá nặng
            
            # 3. Kiểm tra login
            snap = self.browser.snapshot(channel_id, tab_id)
            current_url = snap.get("url", "")
            
            if "accounts.google.com" in current_url or "signin" in current_url.lower():
                return {"success": False, "status": STATUS_FAILED, "message": "Chưa login YouTube. Hãy import cookie trước."}
            
            self.log("✅ Đã login YouTube Studio")
            
            # 4. Click Create button (nút upload trên thanh công cụ)
            self._set_status(STATUS_UPLOADING)
            self.log("Click nút Create...")
            
            if not self._smart_click(channel_id, tab_id, "create_btn"):
                self.log("❌ Không tìm thấy nút Create/Upload", "error")
                return {"success": False, "status": STATUS_FAILED, "message": "Không tìm thấy nút Create trên YouTube Studio"}
            
            time.sleep(2)  # Chờ dropdown menu xuất hiện
            
            # 5. Click "Upload videos" trong dropdown
            self.log("Click 'Upload videos'...")
            if not self._smart_click(channel_id, tab_id, "upload_option"):
                self.log("⚠️ Không tìm thấy 'Upload videos' trong menu", "warning")
                # Thử click lại Create rồi Upload
                time.sleep(1)
                self._smart_click(channel_id, tab_id, "create_btn")
                time.sleep(2)
                self._smart_click(channel_id, tab_id, "upload_option")
            
            time.sleep(3)  # Chờ upload dialog xuất hiện
            
            # 6. Chọn file video
            self.log(f"Chọn file: {video_name}")
            video_path_normalized = video_path.replace("\\", "/")
            
            # Thử setInputFiles trên hidden input trước (cách chính)
            if not self._smart_set_files(channel_id, tab_id, "file_input", [video_path_normalized]):
                # Fallback: click "Select files" button rồi thử lại
                self.log("Thử click 'Select files' button...", "info")
                self._smart_click(channel_id, tab_id, "select_files_btn")
                time.sleep(2)
                if not self._smart_set_files(channel_id, tab_id, "file_input", [video_path_normalized]):
                    return {"success": False, "status": STATUS_FAILED, 
                            "message": "Không thể chọn file video. Upload dialog không mở được."}
            
            self.log("✅ File đã được chọn, đang upload...", "success")
            time.sleep(5)  # Chờ upload bắt đầu
            
            # 5. Metadata
            title = metadata.get("title", os.path.splitext(video_name)[0])
            self.log(f"Điền Title: {title[:40]}...")
            if not self._smart_type(channel_id, tab_id, "title_input", title, clear=True):
                self.log("⚠️ Lỗi điền title", "warning")
                
            desc = metadata.get("description", "")
            if desc:
                self.log(f"Điền Description ({len(desc)} ký tự)...")
                # Dùng JavaScript vì description là contenteditable div
                if not self._smart_type_contenteditable(channel_id, tab_id, "desc_input", desc):
                    self.log("⚠️ JS set thất bại, thử type_text...", "warning")
                    self._smart_type(channel_id, tab_id, "desc_input", desc)
                
            # Made for kids
            is_kids = metadata.get("made_for_kids", False)
            self._smart_click(channel_id, tab_id, "made_for_kids" if is_kids else "not_for_kids")
            
            # Thumbnail
            if thumbnail_path and os.path.exists(thumbnail_path):
                self.log("Upload thumbnail...")
                self._smart_set_files(channel_id, tab_id, "thumbnail_input", [thumbnail_path.replace("\\", "/")])
            
            # Tags (Cần click Show More)
            tags = metadata.get("tags", [])
            if tags:
                self.log("Thêm tags...")
                self._smart_click(channel_id, tab_id, "show_more_btn")
                time.sleep(1)
                self._smart_type(channel_id, tab_id, "tags_input", ",".join(tags))
            
            # 6. Click Next qua 3 bước
            for step in ["Elements", "Checks", "Visibility"]:
                self.log(f"Next → {step}")
                if not self._smart_click(channel_id, tab_id, "next_btn"):
                    self.log(f"⚠️ Kẹt tại bước {step}, thử click lại...", "warning")
                    time.sleep(2)
                    self._smart_click(channel_id, tab_id, "next_btn")
                time.sleep(2)
            
            # 7. Copyright Check
            if wait_copyright:
                self._set_status(STATUS_COPYRIGHT_CHECK)
                self.log("Đang chờ Copyright check (max 2 phút)...")
                cp_result = self._wait_copyright_check(channel_id, tab_id, timeout=120)
                if cp_result is True:
                    self.log("Copyright PASS ✓", "success")
                elif cp_result is False:
                    self.log("⚠️ PHÁT HIỆN BẢN QUYỀN!", "warning")
                    self._take_debug_screenshot(channel_id, tab_id, "copyright_issue")
            
            # 8. Visibility
            vis_key = f"{visibility.lower()}_radio"
            self.log(f"Set visibility: {visibility}")
            if not self._smart_click(channel_id, tab_id, vis_key):
                self._smart_click(channel_id, tab_id, "public_radio") # Default
                
            # 9. Publish
            self.log("Click Done/Publish...")
            self._smart_click(channel_id, tab_id, "done_btn")
            time.sleep(5)
            
            # 10. Verify
            self._set_status(STATUS_PROCESSING)
            if self._wait_upload_complete(channel_id, tab_id):
                vid_id = self._extract_video_id(channel_id, tab_id)
                self._set_status(STATUS_SUCCESS)
                return {"success": True, "video_id": vid_id}
            else:
                self._take_debug_screenshot(channel_id, tab_id, "upload_timeout")
                return {"success": False, "message": "Upload timeout hoặc kẹt xử lý"}

        except Exception as e:
            self._set_status(STATUS_FAILED)
            self._take_debug_screenshot(channel_id, tab_id, "crash_error")
            return {"success": False, "message": str(e)}
        finally:
            if tab_id:
                try:
                    self.browser.close_tab(channel_id, tab_id)
                except:
                    pass
    
    def _wait_copyright_check(self, user_id: str, tab_id: str, timeout: int = 120) -> Optional[bool]:
        """
        Chờ copyright check xong.
        Returns: True = pass, False = issue, None = timeout
        """
        start = time.time()
        while time.time() - start < timeout:
            try:
                snap = self.browser.snapshot(user_id, tab_id)
                content = snap.get("snapshot", "").lower()
                
                if "no issues found" in content:
                    return True
                if "copyright claim" in content or "copyright strike" in content:
                    return False
                if "checks complete" in content:
                    return True
                    
            except:
                pass
            
            time.sleep(5)
        
        return None  # Timeout
    
    def _wait_upload_complete(self, user_id: str, tab_id: str, timeout: int = 300) -> bool:
        """Chờ video upload + processing xong."""
        start = time.time()
        while time.time() - start < timeout:
            try:
                snap = self.browser.snapshot(user_id, tab_id)
                content = snap.get("snapshot", "").lower()
                url = snap.get("url", "")
                
                # Upload dialog đã đóng = xong
                if "studio.youtube.com" in url and "upload" not in url.lower():
                    return True
                
                # Tìm text "Video published" hoặc tương tự
                if "video published" in content or "your video is" in content:
                    return True
                
                # Processing progress
                if "processing" in content:
                    self.log("Đang processing...", "info")
                
                # Kiểm tra nếu dialog đã close
                if "upload" not in content and "publish" not in content:
                    return True
                    
            except:
                pass
            
            time.sleep(5)
        
        return False
    
    def _extract_video_id(self, user_id: str, tab_id: str) -> Optional[str]:
        """Thử lấy video ID từ trang sau upload."""
        try:
            snap = self.browser.snapshot(user_id, tab_id)
            content = snap.get("snapshot", "")
            url = snap.get("url", "")
            
            # URL có dạng studio.youtube.com/video/VIDEO_ID/...
            if "/video/" in url:
                parts = url.split("/video/")
                if len(parts) > 1:
                    vid_id = parts[1].split("/")[0]
                    return vid_id
            
            # Thử tìm trong link chia sẻ
            result = self.browser.evaluate(user_id, tab_id, """
                (() => {
                    const links = document.querySelectorAll('a[href*="youtu.be"], a[href*="watch?v="]');
                    for (const l of links) {
                        const match = l.href.match(/(?:youtu\\.be\\/|watch\\?v=)([\\w-]+)/);
                        if (match) return match[1];
                    }
                    return null;
                })()
            """)
            return result.get("result")
            
        except:
            return None
    
    def login_channel(self, channel_id: str):
        """Mở browser để user login thủ công cho 1 kênh."""
        self.log(f"Mở YouTube login cho channel: {channel_id}")
        
        result = self.browser.open_tab(channel_id, "https://accounts.google.com")
        tab_id = result.get("targetId") or result.get("tabId")
        
        self.log("Browser đã mở — hãy login thủ công!", "warning")
        self.log(f"Tab ID: {tab_id}")
        
        return {"tab_id": tab_id, "channel_id": channel_id}
