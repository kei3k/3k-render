import os
import time
import glob
import shutil
import random
import requests
import json
import re
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from browser_setup import get_driver


# --- CẤU HÌNH ---
INPUT_DIR = r"D:\K\3K Auto Grok\Input"
OUTPUT_DIR = r"D:\K\3K Auto Grok\output"
DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Downloads")
TARGET_URL = "https://grok.com/imagine"


def get_random_sleep(min_val=2, max_val=5):
    time.sleep(random.uniform(min_val, max_val))


def extract_video_id(url):
    """
    Extract VIDEO ID từ Asset URL.
    
    ⚠️ Asset URL có 2 UUIDs:
    - UUID 1 (vị trí 1): User ID:  2c60efd8-276a-4430-a59f-1427024c4712
    - UUID 2 (vị trí 2): Video ID: ba76b1fb-9527-47c9-ab91-6349e938984b ← LẤY CÁI NÀY!
    
    Asset URL: .../users/{USER_ID}/generated/{VIDEO_ID}/generated_video.mp4
    
    Ví dụ:
    https://assets.grok.com/users/2c60efd8.../generated/ba76b1fb-9527-47c9-ab91-6349e938984b/generated_video.mp4
                                           ↑UUID1                      ↑UUID2 (LẤIY CÁI NÀY!)
    """
    if not url:
        return None
    
    # Tìm tất cả UUID trong URL
    uuid_pattern = r'([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})'
    matches = re.findall(uuid_pattern, url)
    
    print(f"   🔎 Tìm thấy {len(matches)} UUID trong URL")
    if matches:
        for i, match in enumerate(matches, 1):
            print(f"      UUID #{i}: {match}")
    
    if not matches:
        print(f"   ❌ Không tìm được UUID từ URL")
        return None
    
    if len(matches) >= 2:
        # Lấy UUID thứ 2 (Video ID)
        video_id = matches[1]
        print(f"   ✅ Chọn UUID #2 làm Video ID: {video_id}")
        return video_id
    elif len(matches) == 1:
        # Fallback: nếu chỉ có 1 UUID, dùng nó
        print(f"   ⚠️  Chỉ tìm được 1 UUID, dùng làm Video ID: {matches[0]}")
        return matches[0]
    
    return None



def download_video_with_browser_context(driver, url, output_path):
    """
    Tải video sử dụng Cookies và User-Agent của trình duyệt để tránh lỗi 403.
    """
    print(f"--> Đang tải video: {url}") # Không cắt chuỗi để user check full link
    
    try:
        # 1. Lấy Cookies và UA từ Selenium
        selenium_cookies = driver.get_cookies()
        user_agent = driver.execute_script("return navigator.userAgent;")
        
        # 2. Tạo Session và add cookies
        s = requests.Session()
        s.headers.update({
            "User-Agent": user_agent,
            "Referer": "https://grok.com/",
            "Origin": "https://grok.com"
        })
        
        for cookie in selenium_cookies:
            s.cookies.set(cookie['name'], cookie['value'])
            
        # 3. Tải file
        response = s.get(url, stream=True, timeout=30)
        
        if response.status_code == 200:
            total_size = int(response.headers.get('content-length', 0))
            print(f"   ✅ Bắt đầu tải... Kích thước: {total_size / 1024 / 1024:.2f} MB")
            
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                print(f"✅ Đã lưu file: {output_path}")
                return True
            else:
                print("❌ File tải về bị lỗi (0 byte).")
                return False
        else:
            print(f"❌ Lỗi HTTP {response.status_code} khi tải.")
            # In ra body nếu lỗi để debug (ngắn thôi)
            print(f"   Response: {response.text[:200]}")
            return False
            
    except Exception as e:
        print(f"❌ Lỗi Exception khi tải: {e}")
        return False

# Bỏ function convert public url cũ vì gây lỗi 403



def extract_video_url_from_page(driver):
    """
    Trích xuất URL video bằng nhiều cách khác nhau:
    1. Từ Meta tag (og:video, twitter:player:stream)
    2. Từ source tag bên trong thẻ video
    3. Từ attribute src của thẻ video
    4. Từ JavaScript window object (nếu có)
    """
    try:
        print("🔍 Đang tìm video URL bằng nhiều phương pháp...")
        
        # ===== CÁCH 1: Meta Tags =====
        meta_properties = [
            "//meta[@property='og:video']",
            "//meta[@property='og:video:secure_url']",
            "//meta[@property='twitter:player:stream']",
            "//meta[@name='twitter:player:stream']"
        ]
        
        for xpath in meta_properties:
            try:
                meta_element = driver.find_element(By.XPATH, xpath)
                video_url = meta_element.get_attribute("content")
                if video_url and ('.mp4' in video_url or 'video' in video_url):
                    print(f"✅ Tìm thấy URL từ Meta tag: {video_url[:70]}...")
                    return video_url
            except:
                continue
        
        # ===== CÁCH 2: Source tag bên trong video =====
        try:
            source_elements = driver.find_elements(By.XPATH, "//video/source[@src]")
            for source in source_elements:
                video_url = source.get_attribute("src")
                if video_url and '.mp4' in video_url:
                    print(f"✅ Tìm thấy URL từ source tag: {video_url[:70]}...")
                    return video_url
        except:
            pass
        
        # ===== CÁCH 3: Attribute src của video tag =====
        try:
            video_elements = driver.find_elements(By.TAG_NAME, "video")
            for video in video_elements:
                video_url = video.get_attribute("src")
                if video_url and '.mp4' in video_url:
                    print(f"✅ Tìm thấy URL từ video src: {video_url[:70]}...")
                    return video_url
        except:
            pass
        
        # ===== CÁCH 4: Poster hoặc data attributes =====
        try:
            video_element = driver.find_element(By.TAG_NAME, "video")
            # Lấy tất cả attributes
            all_attrs = driver.execute_script("""
                var video = document.querySelector('video');
                var attrs = {};
                if (video) {
                    for (var i = 0; i < video.attributes.length; i++) {
                        attrs[video.attributes[i].name] = video.attributes[i].value;
                    }
                }
                return attrs;
            """)
            print(f"   Video attributes: {all_attrs}")
        except:
            pass
        
        # ===== CÁCH 5: JavaScript window object (nếu Grok lưu URL trong JS) =====
        try:
            js_urls = driver.execute_script("""
                // Tìm trong window object
                var urls = [];
                for (var key in window) {
                    try {
                        if (typeof window[key] === 'string' && window[key].includes('.mp4')) {
                            urls.push(window[key]);
                        }
                    } catch(e) {}
                }
                return urls;
            """)
            if js_urls:
                print(f"✅ Tìm thấy URLs trong JS: {js_urls[0][:70]}...")
                return js_urls[0]
        except:
            pass
        
        print("❌ Không tìm được video URL từ bất kỳ phương pháp nào")
        return None
        
    except Exception as e:
        print(f"❌ Lỗi khi tìm video URL: {e}")
        return None


def process_image(driver, image_path):
    """Xử lý một ảnh: upload → tạo video → download"""
    img_name = os.path.basename(image_path)
    img_name_no_ext = os.path.splitext(img_name)[0]
    
    print(f"\n{'='*60}")
    print(f"🚀 BẮT ĐẦU XỬ LÝ: {img_name}")
    print(f"{'='*60}")
    
    try:
        # ===== BƯỚC 1: Truy cập URL (Chỉ access nếu chưa ở đúng trang) =====
        if "grok.com/imagine" not in driver.current_url:
            print("🌐 Truy cập trang chủ...")
            driver.get(TARGET_URL)
            WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            get_random_sleep(3, 5)
        
        # Đếm video cũ
        old_video_count = len(driver.find_elements(By.TAG_NAME, "video"))
        print(f"📊 Video hiện tại: {old_video_count}")

        # ===== BƯỚC 2: Upload ảnh =====
        print("📎 Tìm nút upload...")
        try:
            attachment_btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//*[local-name()='path' and starts-with(@d, 'M10 9V15C10 16.1046')]/ancestor::button | //button[descendant::*[local-name()='path' and starts-with(@d, 'M10 9V15C10 16.1046')]]"))
            )
            attachment_btn.click()
        except:
            print("⚠️  Không click được nút, tìm input file trực tiếp...")

        get_random_sleep(1, 2)

        # Tìm input file
        file_input = driver.find_elements(By.XPATH, "//input[@type='file']")
        uploaded = False
        
        if file_input:
            file_input[0].send_keys(image_path)
            uploaded = True
        else:
            try:
                upload_menu = WebDriverWait(driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, "//div[contains(text(), 'Upload a file')]"))
                )
                upload_menu.click()
                get_random_sleep(1)
                file_input = driver.find_elements(By.XPATH, "//input[@type='file']")
                if file_input:
                    file_input[0].send_keys(image_path)
                    uploaded = True
            except:
                pass
        
        if not uploaded:
            print("❌ Không upload được ảnh. Bỏ qua.")
            return False

        print(f"✅ Upload thành công: {img_name}")
        get_random_sleep(5, 8)

        # ===== BƯỚC 3: Gửi Prompt =====
        print("💬 Gửi lệnh...")
        textarea = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.TAG_NAME, "textarea"))
        )
        textarea.send_keys("Animate this image, cinematic motion")
        get_random_sleep(1)
        textarea.send_keys(Keys.ENTER)
        
        # ===== BƯỚC 4: Chờ video tạo xong =====
        print(f"⏳ Đang chờ video được tạo (Timeout 300s)...")
        
        # Lấy video URL ban đầu (để detect khi nào video MỚI được render)
        def get_current_video_urls(d):
            """Lấy danh sách tất cả video URL hiện tại"""
            urls = set()
            try:
                # Cách 1: từ source tag
                sources = d.find_elements(By.XPATH, "//video/source[@src]")
                for src in sources:
                    url = src.get_attribute("src")
                    if url:
                        urls.add(url)
                
                # Cách 2: từ video src attribute
                videos = d.find_elements(By.TAG_NAME, "video")
                for vid in videos:
                    src = vid.get_attribute("src")
                    if src:
                        urls.add(src)
            except:
                pass
            return urls
        
        # Lấy URL video cũ
        old_video_urls = get_current_video_urls(driver)
        print(f"   Video cũ: {len(old_video_urls)} URL")
        
        # Polling - chờ video mới xuất hiện
        video_url_cached = None
        start_time = time.time()
        timeout = 300  # 5 phút
        last_log_time = start_time
        
        while time.time() - start_time < timeout:
            try:
                current_urls = get_current_video_urls(driver)
                
                # Tìm URL mới (chưa có trong old_video_urls)
                new_urls = current_urls - old_video_urls
                
                if new_urls:
                    # Ưu tiên URL dài hơn (thường là full URL chứ không phải placeholder)
                    video_url_cached = max(new_urls, key=len)
                    elapsed = time.time() - start_time
                    print(f"✅ Video mới xuất hiện sau {elapsed:.1f}s!")
                    print(f"🎬 Asset URL ({len(video_url_cached)} ký tự): {video_url_cached}")
                    get_random_sleep(3, 5)
                    break
                
                # Log mỗi 30s
                if time.time() - last_log_time > 30:
                    elapsed = time.time() - start_time
                    print(f"   ⏳ Vẫn chờ... ({elapsed:.0f}s / {timeout}s)")
                    last_log_time = time.time()
                
                time.sleep(2)  # Check mỗi 2s
                
            except Exception as e:
                print(f"   Lỗi polling: {e}")
                time.sleep(2)
        
        if not video_url_cached:
            print(f"❌ Timeout - Không tìm thấy video mới sau {timeout}s")
            
            # Fallback: thử extract URL từ page hiện tại...
            video_url_cached = extract_video_url_from_page(driver)
            
            if not video_url_cached:
                print("   ❌ Vẫn không tìm được. Bỏ qua ảnh này.")
                return False

        # ===== BƯỚC 5: DOWNLOAD (Dùng Cookies từ Driver) =====
        print(f"\n⏬ BƯỚC 5: Download Video...")
        
        # Dùng trực tiếp Asset URL tìm được (video_url_cached)
        # Không cần convert sang public url vì ta có cookies
        
        output_path = os.path.join(OUTPUT_DIR, f"{img_name_no_ext}.mp4")
        
        if download_video_with_browser_context(driver, video_url_cached, output_path):
            print(f"🎉 ✅ XỬ LÝ XONG: {img_name}")
            return True
        else:
            print(f"❌ Download thất bại. Thử fallback tìm permalink...")
        
        # ===== BƯỚC 6: Fallback - Thử qua Permalink (Nếu bước 5 fail) =====
        print("\n🔗 BƯỚC 6: Fallback - Vào trang chi tiết...")
        try:
            # Tìm permalink
            permalink_elements = driver.find_elements(By.XPATH, "//a[contains(@href, '/post/')]")
            if not permalink_elements:
                print("❌ Không tìm thấy link bài viết nào")
                return False
            
            # Lấy link cuối cùng (bài mới nhất)
            permalink = permalink_elements[-1]
            
            # Scroll & click
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", permalink)
            get_random_sleep(1, 2)
            driver.execute_script("arguments[0].click();", permalink)
            
            # Chờ URL đổi
            WebDriverWait(driver, 15).until(EC.url_contains("/post/"))
            get_random_sleep(2, 3)
            
            print("🔄 Refresh trang...")
            driver.refresh()
            get_random_sleep(4, 6)
            
            # Lấy URL từ metadata sau refresh
            video_url_after_refresh = extract_video_url_from_page(driver)
            
            if video_url_after_refresh:
                 if download_video_with_browser_context(driver, video_url_after_refresh, output_path):
                     print(f"🎉 ✅ THÀNH CÔNG (via Permalink): {img_name_no_ext}.mp4")
                     return True
            
            print(f"❌ Fallback vẫn thất bại")
            return False
                
        except Exception as e:
            print(f"❌ Lỗi ở bước permalink: {e}")
            return False

    except Exception as e:
        print(f"❌ Lỗi nặng: {e}")
        if "invalid session id" in str(e) or "chrome not reachable" in str(e):
            raise e
        return False


def main():
    if not os.path.exists(INPUT_DIR):
        os.makedirs(INPUT_DIR)
    
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    image_files = glob.glob(os.path.join(glob.escape(INPUT_DIR), "*.jpg")) + \
                  glob.glob(os.path.join(glob.escape(INPUT_DIR), "*.png")) + \
                  glob.glob(os.path.join(glob.escape(INPUT_DIR), "*.jpeg"))
    
    if not image_files:
        print("❌ Không tìm thấy ảnh nào trong thư mục Input.")
        return

    print(f"✅ Tìm thấy {len(image_files)} ảnh.\n")
    
    driver = None
    success_count = 0
    fail_count = 0
    
    try:
        driver = get_driver()
        driver.get(TARGET_URL)
        print("💡 Vui lòng đăng nhập nếu cần (Chờ 20s)...\n")
        time.sleep(20) 
        
        for idx, img_path in enumerate(image_files, 1):
            print(f"\n[{idx}/{len(image_files)}] ", end="")
            
            # Xử lý ảnh
            if process_image(driver, img_path):
                success_count += 1
            else:
                fail_count += 1
            
            # Quay lại trang chủ để chuẩn bị cho ảnh tiếp theo
            print("🔙 Quay về Grok Imagine...")
            try:
                driver.get(TARGET_URL)
            except: pass

            if idx < len(image_files):
                print(f"\n⏸️  Nghỉ trước ảnh tiếp theo...")
                get_random_sleep(5, 8)
        
        print(f"\n{'='*60}")
        print(f"📊 KẾT QUẢ: {success_count} thành công, {fail_count} thất bại")
        print(f"📁 File output: {OUTPUT_DIR}")
        print(f"{'='*60}")
            
    except Exception as e:
        print(f"❌ Lỗi chương trình: {e}")
    finally:
        if driver:
            driver.quit()


if __name__ == "__main__":
    main()
