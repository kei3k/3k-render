# 3K Render Orchestrator

GUI quản lý pipeline render video tự động: **AMVD → Grok → YouTube Master → Upload**

## 📦 Bao gồm

| Tool | Chức năng |
|------|-----------|
| **Render Orchestrator** | GUI chính, điều phối pipeline |
| **AMVD Worker** | AI Storyboard + Image Generation (Gemini) |
| **Grok Worker** | Tạo video từ ảnh (Grok Imagine) |
| **YouTube Master** | Ghép clips thành video final |
| **CapMaster** | Inject audio/video vào CapCut Template |
| **Camofox** | Upload YouTube qua browser automation |

## 🚀 Setup (máy mới)

### 1. Clone repo
```bash
git clone https://github.com/kei3k/3k-render.git
cd 3k-render
```

### 2. Install
```bash
setup.bat
```
Hoặc thủ công:
```bash
pip install -r requirements.txt
cd tools/camofox-browser && npm install
```

### 3. Cấu hình
Sửa file `config/settings.json`:
- `gemini_api_key` → API key của Gemini
- `paths.tools_root` → Đường dẫn gốc (mặc định: `./tools`)
- Các paths khác sẽ tự động dựa theo `tools_root`

### 4. Chạy
```bash
start.bat
```

## ⚙️ Cấu trúc thư mục

```
3k-render/
├── render_orchestrator.py    # GUI chính
├── workers/                  # Worker modules
├── modules/                  # Shared modules
├── gui/                      # GUI components
├── config/                   # Settings + Channels
├── templates/                # Templates
├── tools/                    # External tools (bundled)
│   ├── 3K-Auto-Grok/        # Grok video generation
│   ├── 3K-Youtube-Master/   # Video editing + merge
│   ├── 3K-CapMaster/        # CapCut template injection
│   └── camofox-browser/     # Browser automation
├── setup.bat                 # One-click install
├── start.bat                 # One-click run
└── requirements.txt          # Python dependencies
```

## 📝 Lưu ý
- **Profiles Grok**: Tạo folder `tools/3K-Auto-Grok/Profiles/1/` và login Grok thủ công lần đầu
- **Camofox**: Chạy camofox server trước render: `cd tools/camofox-browser && node server.js`
- **CapCut**: Cần cài CapCut Desktop 5.9 để dùng CapMaster

## 🔑 API Keys cần có
- **Gemini API Key** → Cho AMVD Worker (tạo storyboard + vẽ ảnh)
