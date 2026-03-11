"""
Grok Headless Worker - Copy CHÍNH XÁC logic từ gui_main.py (3K Auto Grok)
Các hàm process_image_logic, wait_and_click_upscale_button, extract_video_url,
download_video đều copy 1:1 từ gui_main.py — tool chạy mượt nhất.
"""
import os
import sys
import time
import glob
import json
import requests

# Fix encoding for Windows Console
if sys.stdout.encoding != 'utf-8':
    try:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except: pass

# === Import browser_setup từ 3K Auto Grok ===
GROK_TOOL_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "tools", "3K-Auto-Grok"))
sys.path.insert(0, GROK_TOOL_PATH)

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from browser_setup import get_driver

# --- CONFIGURATION ---
TARGET_URL = "https://grok.com/imagine"
PROFILES_ROOT = os.path.join(GROK_TOOL_PATH, "Profiles")


class GrokHeadlessWorker:
    """
    Worker chạy Grok — copy CHÍNH XÁC logic từ gui_main.py.
    process_image_logic, wait_and_click_upscale_button, extract_video_url,
    download_video đều giống hệt GUI tool.
    """
    
    def __init__(self, profile_name="1", use_upscale=True, log_callback=None, super_mode=False):
        self.profile_name = str(profile_name)
        self.profile_path = os.path.join(PROFILES_ROOT, self.profile_name)
        self.use_upscale = use_upscale
        self.super_mode = super_mode
        self.log_callback = log_callback
        self.driver = None
        self.stop_requested = False
    
    def log(self, msg, level="info"):
        """Log ra console + callback (nếu có)"""
        print(f"  [GROK] {msg}")
        if self.log_callback:
            try:
                self.log_callback(msg, level)
            except: pass

    def request_stop(self):
        self.stop_requested = True

    def _navigate_and_wait(self, url, timeout=60, label=""):
        """Navigate to URL and VERIFY page actually loaded (not blank)."""
        start = time.time()
        attempt = 0
        while time.time() - start < timeout:
            attempt += 1
            try:
                self.driver.get(url)
                # Wait for page to start loading
                time.sleep(3)
                
                # Poll for page readiness
                for _ in range(15):  # Max ~15 seconds polling
                    try:
                        ready = self.driver.execute_script("return document.readyState")
                        cur_url = self.driver.current_url
                        
                        if ready == 'complete' and 'grok.com' in cur_url:
                            # Page loaded — verify key elements exist
                            has_textarea = len(self.driver.find_elements(By.TAG_NAME, "textarea")) > 0
                            has_file_input = len(self.driver.find_elements(By.XPATH, "//input[@type='file']")) > 0
                            
                            if has_textarea or has_file_input:
                                if label: self.log(f"✅ {label}: Trang đã sẵn sàng (attempt {attempt})")
                                return True
                    except: pass
                    time.sleep(1)
                
                # Page loaded but elements not found — might be login page
                cur_url = self.driver.current_url
                self.log(f"⚠️ Trang load xong nhưng không thấy elements. URL: {cur_url} (attempt {attempt})")
                
                # Check for login / error page
                try:
                    body_text = self.driver.find_element(By.TAG_NAME, "body").text[:200]
                    if body_text.strip():
                        self.log(f"   📄 Nội dung: {body_text[:100]}")
                except: pass
                
            except Exception as e:
                self.log(f"⚠️ Lỗi navigate (attempt {attempt}): {e}")
            
            # Retry after short delay
            if time.time() - start < timeout:
                self.log(f"🔄 Thử lại navigate... (attempt {attempt + 1})")
                time.sleep(3)
        
        self.log(f"❌ Không thể load trang sau {timeout}s")
        return False

    # ============================================================
    # extract_video_url_from_page — COPY NGUYÊN TỪ gui_main.py
    # ============================================================
    def extract_video_url_from_page(self):
        """Logic tìm URL video đa luồng: Meta, Video Tag, Source, Link"""
        # 1. Check Video Tags directly (Src attribute)
        try:
            videos = self.driver.find_elements(By.TAG_NAME, "video")
            for v in reversed(videos): # Check mới nhất trước
                src = v.get_attribute("src")
                if src and src.startswith("http"): return src
                
                # Check <source> children
                sources = v.find_elements(By.TAG_NAME, "source")
                for s in sources:
                    s_src = s.get_attribute("src")
                    if s_src and s_src.startswith("http"): return s_src
        except: pass

        # 2. Check Anchor tags with download attribute or video extensions
        try:
            links = self.driver.find_elements(By.TAG_NAME, "a")
            for a in links:
                href = a.get_attribute("href")
                if href and (".mp4" in href or ".m3u8" in href):
                    return href
                if a.get_attribute("download"):
                    return href
        except: pass

        # 3. Check Meta Tags (Legacy but sometimes works)
        try:
            for x in ["//meta[@property='og:video']", "//meta[@property='og:video:secure_url']", "//meta[@name='twitter:player:stream']"]:
                try: 
                    val = self.driver.find_element(By.XPATH, x).get_attribute("content")
                    if val and val.startswith("http"): return val
                except: continue
        except: pass

        return None

    # ============================================================
    # download_video_with_context — COPY NGUYÊN TỪ gui_main.py
    # ============================================================
    def download_video_with_context(self, url, path):
        """Download video với progress bar & support cookies (Retry if 403)"""
        def _try_download(use_cookies=True):
            try:
                s = requests.Session()
                if use_cookies:
                    # Copy Cookies & User-Agent from Selenium
                    selenium_cookies = self.driver.get_cookies()
                    for cookie in selenium_cookies:
                        s.cookies.set(cookie['name'], cookie['value'])
                    
                    user_agent = self.driver.execute_script("return navigator.userAgent;")
                    s.headers.update({
                        "User-Agent": user_agent,
                        "Referer": "https://grok.com/",
                        "Origin": "https://grok.com"
                    })
                else:
                    # Clean session (Public URL often fails with wrong cookies)
                    s.headers.update({"User-Agent": "Mozilla/5.0"})

                response = s.get(url, stream=True, timeout=120)
                
                if response.status_code == 200:
                    with open(path, 'wb') as f:
                        for chunk in response.iter_content(8192):
                            if self.stop_requested:
                                 f.close(); os.remove(path); return False
                            f.write(chunk)
                    
                    if os.path.getsize(path) > 1024:
                        self.log(f"✅ Tải thành công ({'Cookies' if use_cookies else 'No Auth'}): {os.path.basename(path)}")
                        return True
                    else:
                        self.log("❌ File quá nhỏ.")
                else:
                    return response.status_code
            except Exception as e:
                return e
            return False

        # Attempt 1: With Cookies
        self.log(f"📥 Bắt đầu tải: {os.path.basename(path)}...")
        res = _try_download(use_cookies=True)
        if res is True: return True
        
        # Attempt 2: Without Cookies (Fix 403 for public links)
        if res == 403 or res == 401:
            self.log(f"⚠️ Gặp lỗi {res}. Thử tải không cần Cookies...")
            res2 = _try_download(use_cookies=False)
            if res2 is True: return True
            
        self.log(f"❌ Thất bại cuối cùng khi tải video. (Code: {res})")
        return False

    # ============================================================
    # wait_and_click_upscale_button — COPY NGUYÊN TỪ gui_main.py
    # (Đây là bản cải tiến 190 dòng, KHÔNG PHẢI bản đơn giản autorun)
    # ============================================================
    def wait_and_click_upscale_button(self, timeout=900):
        """
        Tìm và bấm nút Upscale trên Grok (trong menu More options), chờ hoàn tất.
        """
        try:
            self.log("⏳ Đang tìm nút Upscale (trong menu More options)...")
            btn_upscale = None
            menu_opened = False  # Flag to track if menu has been opened
            start_wait = time.time()
            
            # Step 1: Open Menu (More options) if needed
            while time.time() - start_wait < 60:
                if self.stop_requested: return False
                
                # Check directly first - Look for the div containing Upscale text + SVG
                try:
                    upscale_divs = self.driver.find_elements(By.XPATH, 
                        "//div[contains(., 'Upscale') and contains(@class, 'flex')]"
                    )
                    self.log(f"   🐛 Tìm thấy {len(upscale_divs)} div có 'Upscale' và class 'flex'")
                    
                    for idx, div in enumerate(upscale_divs):
                        if div.is_displayed():
                            tag = div.tag_name
                            classes = div.get_attribute("class")
                            self.log(f"   🐛 Candidate[{idx+1}]: <{tag} class='{classes}'>")
                            
                            btn_candidate = None
                            
                            # 1. Try to find parent button
                            try:
                                parent_btn = div.find_element(By.XPATH, "./ancestor::button[1]")
                                if parent_btn.is_displayed():
                                    btn_candidate = parent_btn
                                    self.log(f"   ✅ Tìm thấy parent button")
                            except: pass
                            
                            # 2. If no parent button, use the div itself
                            if not btn_candidate:
                                self.log(f"   ℹ️ Không thấy parent button, sẽ click vào text/div")
                                btn_candidate = div
                            
                            if btn_candidate:
                                btn_upscale = btn_candidate
                                break
                except Exception as e:
                    self.log(f"   ⚠️ Lỗi khi tìm Upscale element: {e}")
                
                if btn_upscale: break
                
                # Try to find "More options" button - ONLY if menu hasn't been opened yet
                if not menu_opened:
                    try:
                        more_opts = self.driver.find_elements(By.XPATH, "//button[@aria-label='More options']")
                        if not more_opts:
                             more_opts = self.driver.find_elements(By.XPATH, "//*[local-name()='svg' and contains(@class, 'lucide-ellipsis')]/ancestor::button")
                        
                        if more_opts:
                             # Click the visible one
                             for m in more_opts:
                                 if m.is_displayed():
                                     self.log("   👆 Mở menu 'More options'...")
                                     self.driver.execute_script("arguments[0].scrollIntoView(true);", m)
                                     time.sleep(0.5)
                                     m.click()
                                     menu_opened = True  # Mark menu as opened
                                     time.sleep(2)  # Wait longer for menu to fully render
                                     
                                     # DEBUG: Log what's in the menu after opening
                                     try:
                                         self.log("   🐛 DEBUG: Kiểm tra nội dung menu...")
                                         upscale_elements = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'Upscale')]")
                                         self.log(f"   🐛 Tìm thấy {len(upscale_elements)} elements có chữ 'Upscale'")
                                         for eidx, elem in enumerate(upscale_elements[:3]):
                                             tag = elem.tag_name
                                             classes = elem.get_attribute("class")
                                             visible = elem.is_displayed()
                                             self.log(f"   🐛   [{eidx+1}] <{tag}> class='{classes}' visible={visible}")
                                     except Exception as dbg_err:
                                         self.log(f"   🐛 Debug error: {dbg_err}")
                                     
                                     break
                    except: pass
                
                time.sleep(2)
                
                # If menu has been opened and we've waited a bit, give more detailed feedback
                if menu_opened and time.time() - start_wait > 10:
                    elapsed = int(time.time() - start_wait)
                    if elapsed % 10 == 0:
                        self.log(f"   ⏳ Vẫn đang tìm nút Upscale sau khi mở menu... ({elapsed}s)")

            if not btn_upscale:
                # One last check after clicking menu
                self.log("   🔍 Kiểm tra lần cuối...")
                try:
                    upscale_divs = self.driver.find_elements(By.XPATH, 
                        "//div[contains(., 'Upscale') and contains(@class, 'flex')]"
                    )
                    for div in upscale_divs:
                        if div.is_displayed():
                            try:
                                parent_btn = div.find_element(By.XPATH, "./ancestor::button[1]")
                                if parent_btn.is_displayed():
                                    btn_upscale = parent_btn
                                    self.log("   ✅ Lần cuối: Tìm thấy parent button")
                                    break
                            except Exception as e:
                                self.log(f"   ℹ️ Lần cuối: Click div trực tiếp (no parent)")
                                btn_upscale = div
                                break
                except Exception as e:
                    self.log(f"   ❌ Lỗi final check: {e}")
            
            if not btn_upscale:
                if menu_opened:
                    self.log("⚠️ Đã mở menu nhưng không tìm thấy nút Upscale. Có thể nút chưa khả dụng.")
                else:
                    self.log("⚠️ Không tìm thấy nút More options hoặc menu.")
                return False
                
            # Step 2: Click Upscale
            self.log("👆 Click chọn 'Upscale video'...")
            self.driver.execute_script("arguments[0].scrollIntoView(true);", btn_upscale)
            time.sleep(1)
            btn_upscale.click()
            
            # Step 3: Wait for finish
            self.log("⏳ Đang upscale video trên Grok (Max 15 phút)...")
            upscale_start = time.time()
            time.sleep(5)
            
            while time.time() - upscale_start < timeout:
                if self.stop_requested: return False
                
                # Monitor for "Upscaling" text
                processing = None
                try:
                    processing = self.driver.find_elements(By.XPATH, "//div[contains(text(), 'Upscaling')]")
                    if processing and processing[0].is_displayed():
                        time.sleep(5); continue
                except: pass
                
                # Logging progress
                spent = int(time.time() - upscale_start)
                if spent % 60 == 0: self.log(f"   ... Đã chờ {spent//60} phút.")
                
                # If we waited 30s+ and no processing indicator → done
                if spent > 30 and not processing:
                     self.log("✅ Upscale hoàn tất (giả định).")
                     return True
                     
                time.sleep(2)

            self.log("⚠️ Upscale timeout (15 phút). Tiếp tục download.")
            return False

        except Exception as e:
            self.log(f"❌ Lỗi Upscale logic: {e}")
            return False

    # ============================================================
    # process_image_logic — COPY NGUYÊN TỪ gui_main.py
    # (Đây là hàm xử lý chính, bao gồm 3 signal wait, popup handler)
    # ============================================================
    def process_image_logic(self, image_path, output_folder, video_prompt="Animate this"):
        try:
            # Check page
            if "grok.com/imagine" not in self.driver.current_url:
                self.driver.get(TARGET_URL); time.sleep(3)
            
            old_count = len(self.driver.find_elements(By.TAG_NAME, "video"))
            
            # Get previous URL state for comparison
            prev_url = self.extract_video_url_from_page()

            # Upload
            self.log(f"Uploading {os.path.basename(image_path)}...")
            try:
                fi = WebDriverWait(self.driver, 5).until(EC.presence_of_element_located((By.XPATH, "//input[@type='file']")))
                fi.send_keys(image_path)
            except:
                # Click upload btn fallback
                try: 
                    self.driver.find_element(By.XPATH, "//button[contains(., 'Upload')]").click()
                    time.sleep(1)
                    self.driver.find_element(By.XPATH, "//input[@type='file']").send_keys(image_path)
                except: return False
            
            time.sleep(5)
            # Prompt — thử nhiều selector, log chi tiết nếu không tìm thấy
            box = None
            prompt_selectors = [
                (By.TAG_NAME, "textarea"),
                (By.CSS_SELECTOR, "div[contenteditable='true']"),
                (By.CSS_SELECTOR, "input[type='text']"),
                (By.XPATH, "//div[@role='textbox']"),
            ]
            
            for sel_by, sel_val in prompt_selectors:
                try:
                    box = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((sel_by, sel_val))
                    )
                    if box and box.is_displayed():
                        break
                    box = None
                except:
                    box = None
            
            if box:
                try:
                    box.send_keys(video_prompt) 
                    time.sleep(1)
                    box.send_keys(Keys.ENTER)
                except Exception as e:
                    self.log(f"⚠️ Tìm thấy khung nhập nhưng không gõ được: {e}")
                    return False
            else:
                # === CHẨN ĐOÁN CHI TIẾT ===
                cur_url = self.driver.current_url
                self.log(f"⚠️ Không tìm thấy khung nhập prompt!")
                self.log(f"   🔍 URL hiện tại: {cur_url}")
                try:
                    body_text = self.driver.find_element(By.TAG_NAME, "body").text[:200]
                    self.log(f"   🔍 Nội dung trang: {body_text}")
                except: pass
                # Phát hiện login wall / rate limit
                try:
                    page_src = self.driver.page_source[:2000].lower()
                    if 'sign in' in page_src or 'log in' in page_src or 'login' in page_src:
                        self.log("   ❌ PHÁT HIỆN: Trang yêu cầu đăng nhập! Nick mới có thể chưa login.")
                    if 'rate limit' in page_src or 'too many' in page_src:
                        self.log("   ❌ PHÁT HIỆN: Rate limit! Grok đang giới hạn tần suất.")
                    if 'upgrade' in page_src or 'premium' in page_src or 'subscribe' in page_src:
                        self.log("   ❌ PHÁT HIỆN: Có thể cần tài khoản Premium cho Imagine!")
                except: pass
                return False
            
            # 1. Wait for Initial Video and/or Upscale Button
            self.log("⏳ Đang đợi Grok sinh video gốc...")
            wait_init_start = time.time()
            video_spawned = False
            
            while time.time() - wait_init_start < 180: # Max 3m for initial
                 if self.stop_requested: return False
                 
                 # Signal A: Video count increased
                 if len(self.driver.find_elements(By.TAG_NAME, "video")) > old_count:
                     video_spawned = True
                     self.log("   ✅ Phát hiện Video element mới.")
                     break
                 
                 # Signal B: Upscale button appeared (Strong indicator of success)
                 try:
                     upscale_btns = self.driver.find_elements(By.XPATH, 
                         "//div[contains(@class, 'flex') and contains(., 'Upscale') and .//svg[contains(@class, 'lucide-expand')]] | "
                         "//button[.//div[contains(@class, 'flex') and .//svg[contains(@class, 'lucide-expand')]]]"
                     )
                     if any(btn.is_displayed() for btn in upscale_btns):
                         video_spawned = True
                         self.log("   ✅ Phát hiện nút Upscale (Video đã xong).")
                         break
                 except: pass

                 # Signal C: New URL detected (Fastest)
                 curr_url = self.extract_video_url_from_page()
                 if curr_url and curr_url != prev_url:
                     video_spawned = True
                     self.log("   ✅ Phát hiện URL video mới (Fast Detect).")
                     break
                 
                 time.sleep(2)
            
            if not video_spawned:
                self.log("❌ Timeout: Không thấy video gốc (hoặc lỗi Grok).")
                if self.extract_video_url_from_page():
                     self.log("   ⚠️ Nhưng tìm thấy URL video! Tiếp tục...")
                else:
                     return False
            
            # === STEP: Check for "Which video do you prefer to keep?" popup ===
            self.log("🔍 Kiểm tra popup lựa chọn video...")
            time.sleep(2)
            try:
                popup_heading = self.driver.find_elements(By.XPATH, 
                    "//h3[contains(@class, 'text-xl') and contains(@class, 'font-bold') and contains(text(), 'Which video do you prefer to keep?')]"
                )
                if popup_heading and popup_heading[0].is_displayed():
                    self.log("   ✅ Phát hiện popup 'Which video do you prefer to keep?'. Đang bấm Skip...")
                    skip_btn = self.driver.find_elements(By.XPATH, 
                        "//button[contains(@class, 'rounded-full') and @data-slot='button' and contains(., 'Skip')]"
                    )
                    if skip_btn and skip_btn[0].is_displayed():
                        skip_btn[0].click()
                        self.log("   ✅ Đã bấm Skip.")
                        time.sleep(2)
            except Exception as e:
                self.log(f"   ℹ️ Không có popup: {e}")

                
            # 2. Native Upscale (Optional)
            if self.use_upscale:
                time.sleep(3) # Wait UI stabilize
                self.wait_and_click_upscale_button()
            
            # 3. Extract & Download (Wait for URL)
            self.log("⏳ Đang tìm link tải...")
            start = time.time()
            url = None
            
            while time.time() - start < 60:
                if self.stop_requested: return False
                
                curr = self.driver.find_elements(By.TAG_NAME, "video")
                if curr:
                    try:
                        vid_candidate = curr[-1]
                        src = vid_candidate.get_attribute("src")
                        if src and ("blob:" in src or "mediaconnect" in src or "mp4" in src):
                             pass
                    except: pass
                
                extracted = self.extract_video_url_from_page()
                if extracted:
                    url = extracted
                    break
                time.sleep(2)
            
            if not url:
                url = self.extract_video_url_from_page()

            if not url:
                self.log("❌ Không tìm thấy URL video cuối cùng.")
                return False
                
            self.log(f"🔗 Detected URL: {url[:50]}...")
            if url:
                name = os.path.splitext(os.path.basename(image_path))[0]
                out_p = os.path.join(output_folder, f"{name}.mp4")
                
                if self.download_video_with_context(url, out_p):
                    return True
                return False
            return False
            
        except Exception as e:
            self.log(f"Err logic: {e}")
            return False

    # ============================================================
    # _process_image_super — Flow cho tài khoản SUPER GROK
    # Khác biệt: Bấm nút Generate, bỏ upscale, bấm nút Download
    # ============================================================
    def _process_image_super(self, image_path, output_folder, video_prompt="Animate this"):
        try:
            if "grok.com" not in self.driver.current_url:
                self.driver.get(TARGET_URL); time.sleep(3)
            
            old_count = len(self.driver.find_elements(By.TAG_NAME, "video"))

            # Upload (giống Free)
            self.log(f"Uploading {os.path.basename(image_path)}...")
            try:
                fi = WebDriverWait(self.driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, "//input[@type='file']"))
                )
                fi.send_keys(image_path)
            except:
                try: 
                    self.driver.find_element(By.XPATH, "//button[contains(., 'Upload')]").click()
                    time.sleep(1)
                    self.driver.find_element(By.XPATH, "//input[@type='file']").send_keys(image_path)
                except: 
                    self.log("❌ Không tìm thấy nút upload!")
                    return False
            
            time.sleep(5)
            
            # Nhập prompt
            box = None
            for sel_by, sel_val in [
                (By.TAG_NAME, "textarea"),
                (By.CSS_SELECTOR, "div[contenteditable='true']"),
                (By.XPATH, "//div[@role='textbox']"),
            ]:
                try:
                    box = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((sel_by, sel_val))
                    )
                    if box and box.is_displayed(): break
                    box = None
                except:
                    box = None
            
            if not box:
                self.log("⚠️ [SUPER] Không tìm thấy khung nhập prompt!")
                return False
            
            box.send_keys(video_prompt)
            time.sleep(1)
            
            # === SUPER: Bấm nút Generate (KHÔNG Enter) ===
            self.log("🔘 [SUPER] Bấm nút Generate...")
            generate_clicked = False
            for xpath in [
                "//article//div[4]/button",
                "//main//article//button[contains(@class, 'bg-')]",
                "//button[@type='submit']",
            ]:
                try:
                    btns = self.driver.find_elements(By.XPATH, xpath)
                    for btn in btns:
                        if btn.is_displayed() and btn.is_enabled():
                            btn.click()
                            generate_clicked = True
                            self.log("   ✅ Đã bấm Generate")
                            break
                    if generate_clicked: break
                except: pass
            
            if not generate_clicked:
                self.log("   ⚠️ Không tìm nút Generate, thử Enter...")
                box.send_keys(Keys.ENTER)
            
            # === Đợi video (KHÔNG upscale) ===
            self.log("⏳ [SUPER] Đang đợi video...")
            wait_start = time.time()
            video_ready = False
            
            while time.time() - wait_start < 240:
                if self.stop_requested: return False
                if len(self.driver.find_elements(By.TAG_NAME, "video")) > old_count:
                    video_ready = True
                    self.log("   ✅ Video xuất hiện!")
                    break
                extracted = self.extract_video_url_from_page()
                if extracted:
                    video_ready = True
                    self.log("   ✅ URL video tìm thấy!")
                    break
                time.sleep(3)
            
            if not video_ready:
                self.log("❌ [SUPER] Timeout 4 phút.")
                return False
            
            time.sleep(3)
            
            # === Download ===
            name = os.path.splitext(os.path.basename(image_path))[0]
            out_p = os.path.join(output_folder, f"{name}.mp4")
            
            # Cách 1: Extract URL (tin cậy nhất)
            url = self.extract_video_url_from_page()
            if url:
                self.log(f"🔗 URL: {url[:60]}...")
                if self.download_video_with_context(url, out_p):
                    return True
            
            # Cách 2: Bấm nút Download trên trang
            self.log("📥 [SUPER] Thử bấm nút Download...")
            for xpath in [
                "//article//div[4]/div[2]/button[3]",
                "//button[contains(., 'Download')]",
                "//button[.//svg[contains(@class, 'download')]]",
            ]:
                try:
                    btns = self.driver.find_elements(By.XPATH, xpath)
                    for btn in btns:
                        if btn.is_displayed() and btn.is_enabled():
                            btn.click()
                            self.log("   ✅ Đã bấm Download")
                            time.sleep(5)
                            url2 = self.extract_video_url_from_page()
                            if url2 and self.download_video_with_context(url2, out_p):
                                return True
                            break
                except: pass
            
            self.log("❌ [SUPER] Không thể tải video.")
            return False
            
        except Exception as e:
            self.log(f"Err Super: {e}")
            return False

    # ============================================================
    # process_project — Kết nối pipeline AMVD với logic gui_main.py
    # ============================================================
    def process_project(self, project_dir: str, storyboard: dict = None) -> dict:
        """
        Xử lý 1 project AMVD → video.
        Dùng CHÍNH XÁC process_image_logic từ gui_main.py.
        """
        project_dir = os.path.abspath(project_dir)
        image_dir = os.path.join(project_dir, "images")
        video_dir = os.path.join(project_dir, "videos")
        if not os.path.exists(video_dir):
            os.makedirs(video_dir)
        
        # Đọc storyboard
        if storyboard is None:
            sb_file = os.path.join(project_dir, "storyboard.json")
            if os.path.exists(sb_file):
                with open(sb_file, "r", encoding="utf-8") as f:
                    storyboard = json.load(f)
        
        # Build prompt map (id → cameraMovement)
        prompt_map = {}
        if storyboard and 'segments' in storyboard:
            for seg in storyboard['segments']:
                idx = seg.get('id', 0)
                camera = seg.get('cameraMovement', 'Animate this')
                prompt_map[idx] = camera
        
        # Tìm ảnh
        images = sorted(
            glob.glob(os.path.join(glob.escape(image_dir), "*.png")) + 
            glob.glob(os.path.join(glob.escape(image_dir), "*.jpg"))
        )
        
        if not images:
            self.log("❌ Không tìm thấy ảnh nào trong images/", "error")
            return {"success": 0, "failed": 0, "videos": []}
        
        self.log(f"🚀 Bắt đầu xử lý {len(images)} ảnh → video | Profile: {self.profile_name} | Upscale: {'ON' if self.use_upscale else 'OFF'}")
        
        MAX_RETRIES = 2  # Số lần retry tối đa cho file lỗi
        
        # === MỞ BROWSER (GIỐNG gui_main.py) ===
        driver = None
        success_count = 0
        video_paths = []
        failed_images = []  # Track ảnh bị lỗi: [(img_path, scene_id, prompt)]
        
        try:
            self.log(f"🌐 Khởi động Browser ({self.profile_name})...")
            driver = get_driver(self.profile_path)
            self.driver = driver
            
            # Navigate and verify page loaded (thay vì sleep cứng)
            if not self._navigate_and_wait(TARGET_URL, timeout=60, label="Khởi động"):
                self.log("❌ Không thể mở trang Grok Imagine. Kiểm tra đăng nhập!")
                raise RuntimeError("Grok page failed to load")
            
            # === LƯỢT ĐẦU: Xử lý tất cả ảnh ===
            for img_idx, img_path in enumerate(images, 1):
                if self.stop_requested:
                    self.log("🛑 ĐÃ DỪNG THEO YÊU CẦU.")
                    break
                
                img_name = os.path.basename(img_path)
                img_stem = os.path.splitext(img_name)[0]
                filename = img_stem + ".mp4"
                out_path = os.path.join(video_dir, filename)
                
                # Skip if already exists
                if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
                    self.log(f"⏭️ [{img_idx}/{len(images)}] Đã có file: {filename}. Bỏ qua.")
                    success_count += 1
                    video_paths.append(out_path)
                    continue

                # Lấy prompt từ storyboard
                try:
                    scene_id = int(img_stem.replace("scene_", ""))
                except:
                    scene_id = img_idx
                p_vid = prompt_map.get(scene_id, "Animate this")
                
                self.log(f"\n--- [{img_idx}/{len(images)}] {img_name} ---")
                self.log(f"   📝 Prompt: {p_vid}")

                # === Chọn flow theo loại tài khoản ===
                if self.super_mode:
                    success = self._process_image_super(img_path, video_dir, video_prompt=p_vid)
                else:
                    success = self.process_image_logic(img_path, video_dir, video_prompt=p_vid)
                
                if success:
                    self.log(f"✅ Hoàn thành: {filename}", "success")
                    success_count += 1
                    video_paths.append(out_path)
                else:
                    self.log(f"❌ Lỗi tạo video: {img_name}", "error")
                    failed_images.append((img_path, scene_id, p_vid))
                
                # Check stop again before sleep
                if self.stop_requested: break
                
                # Về trang imagine — verify load
                self._navigate_and_wait(TARGET_URL, timeout=30)
            
            # === RETRY: Thử lại các file bị lỗi ===
            for retry_round in range(1, MAX_RETRIES + 1):
                if not failed_images or self.stop_requested:
                    break
                
                self.log(f"\n🔄 ===== RETRY LẦN {retry_round}/{MAX_RETRIES}: {len(failed_images)} file lỗi =====")
                
                # Refresh browser trước khi retry
                try:
                    self._navigate_and_wait(TARGET_URL, timeout=30)
                except:
                    # Browser có thể đã crash, thử khởi tạo lại
                    self.log("🌐 Browser lỗi, khởi tạo lại...")
                    try:
                        if self.driver: self.driver.quit()
                    except: pass
                    driver = get_driver(self.profile_path)
                    self.driver = driver
                    self._navigate_and_wait(TARGET_URL, timeout=60, label="Retry browser")
                
                still_failed = []
                
                for retry_idx, (img_path, scene_id, p_vid) in enumerate(failed_images, 1):
                    if self.stop_requested:
                        still_failed.extend(failed_images[retry_idx - 1:])
                        break
                    
                    img_name = os.path.basename(img_path)
                    img_stem = os.path.splitext(img_name)[0]
                    filename = img_stem + ".mp4"
                    out_path = os.path.join(video_dir, filename)
                    
                    # Kiểm tra lại — có thể đã tạo được ở retry trước
                    if os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
                        self.log(f"⏭️ Retry [{retry_idx}/{len(failed_images)}] {filename} đã có. Bỏ qua.")
                        success_count += 1
                        video_paths.append(out_path)
                        continue
                    
                    self.log(f"\n🔄 Retry [{retry_idx}/{len(failed_images)}] {img_name} (Lần {retry_round})")
                    self.log(f"   📝 Prompt: {p_vid}")
                    
                    if self.super_mode:
                        success = self._process_image_super(img_path, video_dir, video_prompt=p_vid)
                    else:
                        success = self.process_image_logic(img_path, video_dir, video_prompt=p_vid)
                    
                    if success:
                        self.log(f"✅ Retry OK: {filename}", "success")
                        success_count += 1
                        video_paths.append(out_path)
                    else:
                        self.log(f"❌ Retry thất bại: {img_name}", "error")
                        still_failed.append((img_path, scene_id, p_vid))
                    
                    if self.stop_requested: break
                    
                    self._navigate_and_wait(TARGET_URL, timeout=30)
                
                failed_images = still_failed
                
                if not failed_images:
                    self.log(f"🎉 Retry lần {retry_round} thành công! Tất cả file đã OK.")
                    break
            
            # Kết thúc
            if failed_images:
                self.log(f"⚠️ Vẫn còn {len(failed_images)} file lỗi sau {MAX_RETRIES} lần retry.")
            
            self.log("✅ Đã xử lý xong. Đóng trình duyệt...")
            
        except Exception as e:
            import traceback
            self.log(f"❌ Lỗi Critical: {e}", "error")
            traceback.print_exc()
        finally:
            # Reset driver on exit (GIỐNG gui_main.py)
            try:
                if self.driver: self.driver.quit()
            except: pass
            self.driver = None
        
        final_failed = len(failed_images)
        self.log(f"=== KẾT QUẢ: {success_count}/{len(images)} video thành công, {final_failed} thất bại ===")
        
        return {
            "success": success_count,
            "failed": final_failed,
            "videos": video_paths
        }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Grok Headless Worker - Tạo video từ ảnh AMVD")
    parser.add_argument("project_dir", help="Đường dẫn project AMVD (chứa images/ và storyboard.json)")
    parser.add_argument("--profile", default="1", help="Profile Chrome (mặc định: 1)")
    parser.add_argument("--no-upscale", action="store_true", help="Tắt upscale")
    args = parser.parse_args()
    
    worker = GrokHeadlessWorker(
        profile_name=args.profile,
        use_upscale=not args.no_upscale
    )
    result = worker.process_project(args.project_dir)
    print(f"\n📊 Kết quả: {result}")
