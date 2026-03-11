"""
Mở Chrome với 1 profile để login Grok thủ công.
Dùng xong đóng Chrome, rồi chạy tool bình thường.

Cách dùng:
  python login_profile.py           → Mở profile "1" (mặc định)  
  python login_profile.py P1        → Mở profile "P1"
  python login_profile.py NewNick   → Tạo profile "NewNick" mới và mở
"""
import sys, os

# Thêm path
sys.path.insert(0, os.path.dirname(__file__))

from browser_setup import get_driver, _clean_profile_locks

profile_name = sys.argv[1] if len(sys.argv) > 1 else "1"
profile_path = os.path.join(os.path.dirname(__file__), "Profiles", profile_name)

if not os.path.exists(profile_path):
    os.makedirs(profile_path)
    print(f"📂 Tạo profile mới: {profile_name}")

_clean_profile_locks(profile_path)

print(f"🌐 Đang mở Chrome với profile '{profile_name}'...")
print(f"📍 Path: {profile_path}")
print(f"")
print(f"👉 Hãy login vào grok.com rồi đóng Chrome.")
print(f"   Sau đó chạy Orchestrator và chọn profile '{profile_name}'.")
print(f"")

driver = get_driver(profile_path)
driver.get("https://grok.com/imagine")

input("⏎ Nhấn Enter ở đây sau khi đã login xong để đóng Chrome...")

try:
    driver.quit()
except: pass

print("✅ Đã đóng. Giờ có thể chạy Orchestrator với profile này.")
