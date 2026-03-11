# 3K CapMaster (POC)

Tool tự động hoá thay thế Audio / Video nền trong CapCut Template.
Sử dụng thư viện [pyCapCut](https://github.com/GuanYixuan/pyCapCut).

## Cài đặt

```bash
pip install -r requirements.txt
```

## Cách sử dụng

### Bước 1: Tìm đường dẫn CapCut Drafts

Mở **CapCut** → **Settings** (⚙️) → **Draft Location**

Đường dẫn thường là:
```
C:\Users\<tên_user>\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft
```

> **Tip:** Script sẽ tự động tìm nếu bạn để `CAPCUT_DRAFTS_DIR = None`

### Bước 2: Chuẩn bị Template

1. Mở CapCut, tạo 1 project mới (hoặc dùng project có sẵn)
2. Thêm video/ảnh nền + audio + effects/filters tuỳ ý
3. Ghi nhớ **tên project** (hiển thị trong CapCut)

### Bước 3: Sửa Config trong `3k_bridge.py`

Mở file `3k_bridge.py`, sửa phần **CONFIG** ở đầu file:

```python
# Đường dẫn thư mục Drafts (để None = auto-detect)
CAPCUT_DRAFTS_DIR = None

# Tên project template trong CapCut
TEMPLATE_NAME = "My Template"         # ← Sửa tên template

# File nhạc mới
NEW_AUDIO_PATH = r"D:\Music\song.mp3" # ← Sửa đường dẫn nhạc

# Video/ảnh nền mới (None = không thay)
NEW_VIDEO_PATH = None                 # ← Sửa nếu cần thay nền
```

### Bước 4: Chạy

```bash
cd D:\K\3K-CapMaster
python 3k_bridge.py
```

### Bước 5: Kiểm tra kết quả

1. Mở CapCut
2. Tìm draft mới tên `3K_Output_<template>_<timestamp>`
3. Kiểm tra:
   - ✅ Audio đã thay đổi
   - ✅ Timeline co giãn theo bài hát mới
   - ✅ Effects/Filters vẫn còn
4. Export video nếu OK!

## Tính năng

| Chức năng | Method | Chi tiết |
|-----------|--------|----------|
| Thay Audio | `replace_material_by_seg` | `ExtendMode.push_tail` → timeline tự co giãn |
| Thay Video/Ảnh nền | `replace_material_by_seg` | Giữ nguyên Effects & Filters |
| Xuất Draft mới | `duplicate_as_template` | Tiền tố `3K_Output_` + timestamp |

## Lưu ý

- Cần có **CapCut Desktop** đã cài trên máy
- Template phải tồn tại trong thư mục Drafts
- File audio/video phải là đường dẫn tuyệt đối
- Sau khi chạy script, có thể cần **restart CapCut** để thấy draft mới
