import os
import sys
import time
import glob
import json
import pandas as pd
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from browser_setup import get_driver

# Fix encoding for Windows Console
if sys.stdout.encoding != 'utf-8':
    try:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except: pass

# --- CONFIGURATION ---
TARGET_URL = "https://grok.com/imagine"
PROFILES_ROOT = os.path.abspath("./Profiles")
INPUT_DIR = os.path.abspath("./Input")
OUTPUT_DIR = os.path.abspath("./output")
CONFIG_FILE = "config.json"
MAPPING_FILE = "Mau_Input_Prompts.xlsx" # Hoặc đường dẫn tới file Excel của anh

class AutoGrokCLI:
    def __init__(self, use_native_upscale=False):
        self.use_native_upscale = use_native_upscale
        self.profiles = self.get_profiles()
        self.prompt_map = self.load_prompt_mapping()
        
        if not os.path.exists(OUTPUT_DIR):
            os.makedirs(OUTPUT_DIR)
            
        print(f"✅ Đã tìm thấy {len(self.profiles)} profiles.")
        print(f"✅ Đã load {len(self.prompt_map)} prompt mappings.")

    def get_profiles(self):
        if not os.path.exists(PROFILES_ROOT):
            return []
        return [d for d in os.listdir(PROFILES_ROOT) if os.path.isdir(os.path.join(PROFILES_ROOT, d))]

    def load_prompt_mapping(self):
        prompt_map = {}
        if os.path.exists(MAPPING_FILE):
            try:
                if MAPPING_FILE.endswith(".csv"):
                    df = pd.read_csv(MAPPING_FILE)
                else:
                    df = pd.read_excel(MAPPING_FILE)
                
                for _, row in df.iterrows():
                    fname = str(row.iloc[0]).strip().lower()
                    p_vid = "Animate this"
                    
                    if 'visual_description_vn' in df.columns:
                        val = row['visual_description_vn']
                        if not pd.isna(val) and str(val).strip(): p_vid = str(val).strip()
                    elif len(df.columns) >= 2:
                        val = row.iloc[1]
                        if not pd.isna(val) and str(val).strip(): p_vid = str(val).strip()
                    
                    if fname:
                        prompt_map[fname] = p_vid
            except Exception as e:
                print(f"⚠️ Lỗi đọc file mapping: {e}")
        return prompt_map

    def extract_video_url(self, driver):
        """Logic tìm URL video đa luồng từ gui_main.py"""
        # 1. Check Video Tags directly (Src attribute)
        try:
            videos = driver.find_elements(By.TAG_NAME, "video")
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
            links = driver.find_elements(By.TAG_NAME, "a")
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
                    val = driver.find_element(By.XPATH, x).get_attribute("content")
                    if val and val.startswith("http"): return val
                except: continue
        except: pass
        return None

    def download_video_with_context(self, driver, url, path):
        """Download video với progress bar & support cookies từ gui_main.py"""
        def _try_download(use_cookies=True):
            try:
                import requests
                s = requests.Session()
                if use_cookies:
                    # Copy Cookies & User-Agent from Selenium
                    selenium_cookies = driver.get_cookies()
                    for cookie in selenium_cookies:
                        s.cookies.set(cookie['name'], cookie['value'])
                    
                    user_agent = driver.execute_script("return navigator.userAgent;")
                    s.headers.update({
                        "User-Agent": user_agent,
                        "Referer": "https://grok.com/",
                        "Origin": "https://grok.com"
                    })
                else:
                    s.headers.update({"User-Agent": "Mozilla/5.0"})

                response = s.get(url, stream=True, timeout=120)
                
                if response.status_code == 200:
                    with open(path, 'wb') as f:
                        for chunk in response.iter_content(8192):
                            f.write(chunk)
                    
                    if os.path.exists(path) and os.path.getsize(path) > 1024:
                        return True
                return response.status_code
            except Exception as e:
                return e

        # Attempt 1: With Cookies
        res = _try_download(use_cookies=True)
        if res is True: return True
        
        # Attempt 2: Without Cookies (Fix 403 for public links)
        if res == 403 or res == 401:
            res2 = _try_download(use_cookies=False)
            if res2 is True: return True
            
        print(f"   ❌ Thất bại khi tải video. (Code: {res})")
        return False

    def wait_and_upscale(self, driver, timeout=900):
        """Hàm Upscale cải tiến: Mở menu 1 lần và đợi nút xuất hiện"""
        try:
            print("   ⏳ Đang tìm nút Upscale...")
            btn_upscale = None
            menu_opened = False
            start_wait = time.time()
            
            while time.time() - start_wait < 90:
                # 1. Kiểm tra xem nút Upscale có đang hiển thị không
                # Updated selector: Find visible div with "Upscale" and class "flex"
                upscale_divs = driver.find_elements(By.XPATH, "//div[contains(., 'Upscale') and contains(@class, 'flex')]")
                
                for div in upscale_divs:
                    if div.is_displayed():
                        # Try to get parent button
                        try:
                            parent = div.find_element(By.XPATH, "./ancestor::button[1]")
                            if parent.is_displayed():
                                btn_upscale = parent
                                break
                        except: pass
                        
                        # Fallback: use div
                        btn_upscale = div
                        break
                
                if btn_upscale: 
                    print("   ✅ Đã thấy nút Upscale video.")
                    break

                # 2. Nếu chưa thấy nút và chưa thử mở menu, thì bấm nút 'More options'
                if not menu_opened:
                    more_opts = driver.find_elements(By.XPATH, "//button[@aria-label='More options'] | //*[local-name()='svg' and contains(@class, 'lucide-ellipsis')]/ancestor::button")
                    for m in more_opts:
                        if m.is_displayed():
                            print("      👆 Bấm menu 'More options'...")
                            driver.execute_script("arguments[0].click();", m)
                            menu_opened = True
                            time.sleep(2) # Đợi menu bung ra
                            break
                
                time.sleep(2)

            if not btn_upscale:
                print("   ⚠️ Không tìm thấy nút Upscale sau khi mở menu.")
                return False
                
            # Click bằng JavaScript
            print("   👆 Click 'Upscale video'...")
            driver.execute_script("arguments[0].click();", btn_upscale)
            
            print("   ⏳ Chờ Upscale (Max 15p)...")
            upscale_start = time.time()
            time.sleep(10) # Đợi trạng thái bắt đầu thay đổi
            
            last_check_time = 0
            while time.time() - upscale_start < timeout:
                try:
                    # Kiểm tra chữ "Upscaling" hoặc "Processing"
                    processing = driver.find_elements(By.XPATH, "//*[contains(text(), 'Upscaling')] | //*[contains(text(), 'Processing')]")
                    is_processing = any(x.is_displayed() for x in processing)
                    
                    if not is_processing:
                        # Đã chờ ít nhất 20s và không thấy chữ Upscaling nữa => Coi như xong
                        if time.time() - upscale_start > 20:
                            print("   ✅ Upscale hoàn tất.")
                            return True
                    
                    # Log mỗi phút cho đỡ sốt ruột
                    if int(time.time() - upscale_start) // 60 > last_check_time:
                        last_check_time = int(time.time() - upscale_start) // 60
                        print(f"      ... Đang upscale ({last_check_time} phút)...")

                except: pass
                time.sleep(5)

            return False
        except Exception as e:
            print(f"   ❌ Lỗi Upscale: {e}")
            return False

    def run(self):
        # Quét các thư mục con trong Input (Mỗi thư mục là 1 Video Project)
        project_dirs = [d for d in os.listdir(INPUT_DIR) if os.path.isdir(os.path.join(INPUT_DIR, d))]
        
        if not project_dirs:
            # Nếu không có folder con, thử quét ảnh trực tiếp trong Input (Legacy mode)
            images = glob.glob(os.path.join(glob.escape(INPUT_DIR), "*.png")) + glob.glob(os.path.join(glob.escape(INPUT_DIR), "*.jpg"))
            if not images:
                print("❌ Không tìm thấy Project (thư mục con) nào trong Input.")
                return
            project_dirs = ["."] # Dùng chính thư mục gốc

        print(f"🚀 Tìm thấy {len(project_dirs)} dự án video.")

        # --- LOAD RUN STATE ---
        state_file = "run_state.json"
        last_idx = -1
        if os.path.exists(state_file):
            try:
                with open(state_file, "r") as f:
                    last_idx = json.load(f).get("last_profile_index", -1)
            except: pass

        for p_idx, project_name in enumerate(project_dirs):
            # Lựa chọn profile cho Project này
            current_profile_idx = (last_idx + 1 + p_idx) % len(self.profiles)
            profile_name = self.profiles[current_profile_idx]
            profile_path = os.path.join(PROFILES_ROOT, profile_name)
            
            project_path = os.path.join(INPUT_DIR, project_name)
            project_output = os.path.join(OUTPUT_DIR, project_name)
            if not os.path.exists(project_output): os.makedirs(project_output)

            images = glob.glob(os.path.join(glob.escape(project_path), "*.png")) + glob.glob(os.path.join(glob.escape(project_path), "*.jpg"))
            if not images:
                print(f"⚠️ Project '{project_name}' trống, bỏ qua.")
                continue

            print(f"\n🎬 === XỬ LÝ PROJECT: {project_name} ===")
            print(f"👤 Profile: {profile_name} | 📦 Số lượng: {len(images)} ảnh.")

            driver = None
            try:
                print(f"🌐 Đang mở Browser (1 Project = 1 Cửa sổ)...")
                driver = get_driver(profile_path)
                driver.get(TARGET_URL)
                time.sleep(10)

                for img_idx, img_path in enumerate(images, 1):
                    print(f"\n   [{img_idx}/{len(images)}] Đang làm: {os.path.basename(img_path)}")
                    
                    # Skip if already exists in output
                    filename = os.path.splitext(os.path.basename(img_path))[0] + ".mp4"
                    out_path = os.path.join(project_output, filename)
                    if os.path.exists(out_path):
                        print(f"   ⏭️ Đã có file: {filename}. Bỏ qua.")
                        continue

                    if "grok.com/imagine" not in driver.current_url:
                        print("   🔗 Chuyển về trang imagine...")
                        driver.get(TARGET_URL)
                        time.sleep(3)

                    # Lấy prompt
                    bname = os.path.basename(img_path).lower()
                    base_name = os.path.splitext(bname)[0]
                    p_vid = self.prompt_map.get(bname, self.prompt_map.get(base_name, "Animate this"))
                    print(f"   📝 Prompt: {p_vid}")

                    # Upload & Action
                    try:
                        print("   📤 Đang upload ảnh...")
                        fi = WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.XPATH, "//input[@type='file']")))
                        fi.send_keys(img_path)
                        time.sleep(5)
                        
                        print("   ⌨️ Nhập prompt...")
                        box = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "textarea")))
                        box.send_keys(p_vid)
                        time.sleep(1)
                        box.send_keys(Keys.ENTER)
                        print("   🚀 Đã nhấn Enter.")
                    except Exception as e:
                        print(f"   ❌ Lỗi thao tác: {e}")
                        continue

                    # Đợi video
                    video_url = None
                    start_gen = time.time()
                    while time.time() - start_gen < 240:
                        video_url = self.extract_video_url(driver)
                        if video_url: break
                        time.sleep(5)

                    if video_url:
                        if self.use_native_upscale:
                            self.wait_and_upscale(driver)
                            video_url = self.extract_video_url(driver) or video_url

                        # Tải về bằng hàm robust từ gui_main.py
                        filename = os.path.splitext(os.path.basename(img_path))[0] + ".mp4"
                        out_path = os.path.join(project_output, filename)
                        
                        print(f"   📥 Đang tải video...")
                        if self.download_video_with_context(driver, video_url, out_path):
                            print(f"   ✅ Đã xong: {filename}")
                        else:
                            print(f"   ❌ Lỗi tải file.")
                    else:
                        print("   ❌ Timeout: Không thấy video.")
                    
                    # Về trang trắng chờ 5s
                    driver.get(TARGET_URL)
                    time.sleep(5)

                # Cập nhật state sau mỗi project thành công
                with open(state_file, "w") as f:
                    json.dump({"last_profile_index": current_profile_idx}, f)

            except Exception as e:
                import traceback
                print(f"❌ Lỗi Project: {e}")
                traceback.print_exc()
            finally:
                if driver:
                    driver.quit()
                print(f"🏁 Đã xong Project '{project_name}'. Đóng Browser.")

        print("\n🎉 HOÀN TẤT TOÀN BỘ CÔNG VIỆC.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--upscale", action="store_true", help="Sử dụng tính năng Upscale của Grok")
    args = parser.parse_args()

    app = AutoGrokCLI(use_native_upscale=args.upscale)
    app.run()
