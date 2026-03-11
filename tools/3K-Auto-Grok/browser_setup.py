import os
import sys
import time
import subprocess
import re

# --- FIX: PATCH DISTUTILS FOR PYTHON 3.12+ ---
# undetected_chromedriver still uses 'distutils.version.LooseVersion'
# which was removed in Python 3.12. We verify and patch it.
try:
    import distutils.version
except ImportError:
    try:
        # Attempt to use setuptools' vendored distutils
        import setuptools
        import types
        
        # Create virtual distutils module
        if 'distutils' not in sys.modules:
            sys.modules['distutils'] = types.ModuleType('distutils')
            
        # Create virtual distutils.version module
        if 'distutils.version' not in sys.modules:
            v_mod = types.ModuleType('distutils.version')
            
            # Polyfill LooseVersion from setuptools (or packaging)
            from setuptools._distutils.version import LooseVersion
            v_mod.LooseVersion = LooseVersion
            
            sys.modules['distutils.version'] = v_mod
            sys.modules['distutils'].version = v_mod
            
    except Exception as e:
         print(f"Warning: Could not patch distutils: {e}")

import undetected_chromedriver as uc

def _detect_chrome_version():
    """Auto-detect installed Chrome major version from registry."""
    try:
        result = subprocess.run(
            ['reg', 'query', r'HKCU\SOFTWARE\Google\Chrome\BLBeacon', '/v', 'version'],
            capture_output=True, text=True, timeout=5
        )
        match = re.search(r'(\d+)\.\d+\.\d+\.\d+', result.stdout)
        if match:
            ver = int(match.group(1))
            print(f"🔍 Chrome version detected: {ver}")
            return ver
    except Exception as e:
        print(f"⚠️ Cannot detect Chrome version: {e}")
    return None  # Let undetected_chromedriver figure it out

def _clean_profile_locks(profile_dir):
    """Remove stale lock/singleton files that prevent Chrome from using the profile."""
    lock_files = [
        'lockfile',
        os.path.join('Default', 'LOCK'),
        'SingletonLock',
        'SingletonSocket',
        'SingletonCookie',
    ]
    for lf in lock_files:
        lock_path = os.path.join(profile_dir, lf)
        if os.path.exists(lock_path):
            try:
                os.remove(lock_path)
                print(f"🧹 Removed stale lock: {lf}")
            except OSError as e:
                print(f"⚠️ Cannot remove lock {lf}: {e}")

def get_driver(profile_path=None):
    """
    Khởi tạo trình duyệt Chrome với profile cố định và các cấu hình tối ưu.
    """
    # Lấy đường dẫn thư mục hiện tại và tạo đường dẫn profile
    if profile_path:
        profile_dir = profile_path
    else:
        current_dir = os.getcwd()
        profile_dir = os.path.join(current_dir, "ChromeProfile")
    
    # Tạo thư mục profile nếu chưa tồn tại (tùy chọn, chrome thường tự tạo)
    if not os.path.exists(profile_dir):
        os.makedirs(profile_dir)
        print(f"Created profile directory: {profile_dir}")
    
    # Clean stale locks from previous sessions / crashes
    _clean_profile_locks(profile_dir)
    
    # Auto-detect Chrome version instead of hardcoding
    chrome_version = _detect_chrome_version()
    
    options = uc.ChromeOptions()
    options.add_argument(f"--user-data-dir={profile_dir}")
    # Prevent blank page issues after account switches / crashes
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-popup-blocking")
    
    # Retry logic
    max_retries = 3
    for attempt in range(max_retries):
        try:
            print(f"🔧 Đang khởi tạo Driver (Lần {attempt+1}/{max_retries})...")
            
            # Recreate options every time to avoid reuse error
            options = uc.ChromeOptions()
            options.add_argument(f"--user-data-dir={profile_dir}")
            
            # Use auto-detected version or let UC figure it out
            driver_kwargs = {'options': options}
            if chrome_version:
                driver_kwargs['version_main'] = chrome_version
            
            driver = uc.Chrome(**driver_kwargs)
            return driver
        except Exception as e:
            print(f"⚠️ Lỗi khởi tạo lần {attempt+1}: {e}")
            if attempt == max_retries - 1:
                print("❌ Không thể khởi tạo Driver sau nhiều lần thử. Hãy kiểm tra xem có Chrome nào đang treo không.")
                try:
                    subprocess.run("taskkill /F /IM chrome.exe /T", shell=True)
                    print("🧹 Đã thử Kill Chrome processes. Bạn hãy chạy lại tool.")
                except: pass
                raise e
            time.sleep(2)
            
    return None

def main():
    """
    Hàm chạy thử module.
    """
    print("Đang khởi tạo trình duyệt...")
    driver = None
    try:
        driver = get_driver()
        
        target_url = "https://grok.com/"
        print(f"Đang mở: {target_url}")
        driver.get(target_url)
        
        print("Vui lòng đăng nhập thủ công, sau đó tắt tool")
        
        # Giữ trình duyệt mở để người dùng thao tác
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\nĐã dừng tool.")
    except Exception as e:
        print(f"\nCó lỗi xảy ra: {e}")
    finally:
        if driver:
            try:
                driver.quit()
            except:
                pass

if __name__ == "__main__":
    main()
