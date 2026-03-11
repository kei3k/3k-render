"""Mở Chrome debug mode - giữ mở để inspect giao diện Grok Super."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from browser_setup import get_driver, _clean_profile_locks

profile_name = sys.argv[1] if len(sys.argv) > 1 else "2"
profile_path = os.path.join(os.path.dirname(__file__), "Profiles", profile_name)

if not os.path.exists(profile_path):
    os.makedirs(profile_path)
    print(f"📂 Tạo profile mới: {profile_name}")

_clean_profile_locks(profile_path)

print(f"🌐 Đang mở Chrome DEBUG với profile '{profile_name}'...")
driver = get_driver(profile_path)
driver.get("https://grok.com/imagine")
print(f"✅ Chrome đã mở. Anh hãy:")
print(f"   1. Login nick Super nếu chưa login")
print(f"   2. Mô tả cho em giao diện khác gì")
print(f"   3. Nhấn Enter ở đây khi xong")
input("\n⏎ Nhấn Enter để đóng Chrome...")
try: driver.quit()
except: pass
