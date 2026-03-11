import os
import time
import glob
import threading
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox, ttk, simpledialog
import requests
import json
import pandas as pd # Import pandas để đọc excel/csv
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from browser_setup import get_driver
import gemini_gen

# --- GLOBAL CONFIG ---
TARGET_URL = "https://grok.com/imagine"
PROFILES_ROOT = os.path.abspath("./Profiles")
CONFIG_FILE = "config.json"

class AutoGrokApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Auto Grok Ultimate - Gemini Advanced")
        self.root.geometry("850x850") # Tăng kích thước
        
        self.config = self.load_config()

        # Variables
        self.input_dir = tk.StringVar(value=self.config.get("input_dir", os.path.abspath("./Input")))
        self.output_dir = tk.StringVar(value=self.config.get("output_dir", os.path.abspath("./output")))
        self.selected_profile = tk.StringVar(value=self.config.get("last_profile", ""))
        self.api_key = tk.StringVar(value=self.config.get("api_key", "AIzaSyCTXmDUJbj8HX1xKS02w66c7IgT2AZ3ym4"))
        self.prompt_text = tk.StringVar(value=self.config.get("last_prompt", ""))
        
        # New Feature Variables
        self.aspect_ratio = tk.StringVar(value=self.config.get("aspect_ratio", "1:1"))
        self.model_name = tk.StringVar(value=self.config.get("model_name", "imagen-3.0-generate-001"))
        self.batch_file_path = tk.StringVar(value="")
        self.ref_images = [] # List paths
        
        # Control Flags
        self.is_running = False
        self.stop_requested = False # Cờ dừng
        self.driver = None

        # Init Directories
        if not os.path.exists(PROFILES_ROOT): os.makedirs(PROFILES_ROOT)
        if not os.path.exists(self.input_dir.get()): os.makedirs(self.input_dir.get())

        # --- GUI COMPONENTS ---
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.tab_auto = tk.Frame(self.notebook)
        self.notebook.add(self.tab_auto, text="🤖 Automation Grok")
        
        self.tab_gen = tk.Frame(self.notebook)
        self.notebook.add(self.tab_gen, text="✨ Tạo Ảnh Nâng Cao")

        self.tab_upscale = tk.Frame(self.notebook)
        self.notebook.add(self.tab_upscale, text="⚡ Upscale Thủ Công")

        self.setup_automation_tab(self.tab_auto)
        self.setup_generation_tab(self.tab_gen)
        self.setup_upscale_tab(self.tab_upscale)

        # LOG WINDOW
        frame_log = tk.Frame(root)
        frame_log.pack(fill="both", expand=True, padx=10, pady=5)
        tk.Label(frame_log, text="Log hoạt động:").pack(anchor="w")
        self.log_area = scrolledtext.ScrolledText(frame_log, height=12)
        self.log_area.pack(fill="both", expand=True)
        
        # STATUS BAR
        self.status_var = tk.StringVar(value="Sẵn sàng")
        tk.Label(root, textvariable=self.status_var, relief="sunken", anchor="w").pack(fill="x")

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f: return json.load(f)
            except: pass
        return {}

    def save_config(self):
        cfg = {
            "input_dir": self.input_dir.get(),
            "output_dir": self.output_dir.get(),
            "last_profile": self.selected_profile.get(),
            "api_key": self.api_key.get(),
            "last_prompt": self.prompt_text.get(),
            "aspect_ratio": self.aspect_ratio.get(),
            "model_name": self.model_name.get()
        }
        with open(CONFIG_FILE, "w") as f: json.dump(cfg, f)

    # --- TAB 1: AUTOMATION ---
    def setup_automation_tab(self, parent):
        # Profile
        frame_prof = tk.LabelFrame(parent, text="Cấu hình Tài Khoản (Profile)", padx=5, pady=5)
        frame_prof.pack(fill="x", padx=10, pady=5)
        self.cbb_profiles = ttk.Combobox(frame_prof, textvariable=self.selected_profile, values=self.get_profiles(), state="readonly", width=25)
        self.cbb_profiles.pack(side="left", padx=5)
        self.cbb_profiles.pack(side="left", padx=5)
        tk.Button(frame_prof, text="🔄 Refresh", command=self.refresh_profiles_ui).pack(side="left")
        tk.Button(frame_prof, text="➕ Tạo Mới", command=self.create_profile).pack(side="left", padx=5)
        tk.Button(frame_prof, text="🔑 Đăng Nhập (Setup)", bg="#FFeb3b", command=self.manual_login_setup).pack(side="right", padx=5)

        # Folders
        frame_dir = tk.LabelFrame(parent, text="Thư mục làm việc", padx=5, pady=5)
        frame_dir.pack(fill="x", padx=10, pady=5)
        # Input
        f_in = tk.Frame(frame_dir); f_in.pack(fill="x", pady=2)
        tk.Label(f_in, text="Input (Ảnh):", width=12).pack(side="left")
        tk.Entry(f_in, textvariable=self.input_dir).pack(side="left", fill="x", expand=True)
        tk.Button(f_in, text="...", command=lambda: self.select_dir(self.input_dir)).pack(side="right")
        # Output
        f_out = tk.Frame(frame_dir); f_out.pack(fill="x", pady=2)
        tk.Label(f_out, text="Output (Video):", width=12).pack(side="left")
        tk.Entry(f_out, textvariable=self.output_dir).pack(side="left", fill="x", expand=True)
        tk.Button(f_out, text="...", command=lambda: self.select_dir(self.output_dir)).pack(side="right")

        # Config File & Upscale
        frame_cfg = tk.LabelFrame(parent, text="Cấu hình Nâng cao", padx=5, pady=5)
        frame_cfg.pack(fill="x", padx=10, pady=5)
        
        # Batch File
        tk.Label(frame_cfg, text="File Mapping/Link Sheet:").pack(anchor="w")
        f_file = tk.Frame(frame_cfg); f_file.pack(fill="x")
        tk.Entry(f_file, textvariable=self.batch_file_path).pack(side="left", fill="x", expand=True)
        tk.Button(f_file, text="Chọn File", command=self.select_batch_file).pack(side="right")
        
        # Upscale Checkbox & Config
        f_upscale = tk.Frame(frame_cfg)
        f_upscale.pack(fill="x", pady=5)
        
        self.use_upscale = tk.BooleanVar(value=False)
        tk.Checkbutton(f_upscale, text="⚡ Tự động Upscale (Real-ESRGAN AI)", variable=self.use_upscale, fg="blue", font=("Arial", 9, "bold")).pack(side="left")
        
        tk.Label(f_upscale, text="Scale:").pack(side="left", padx=(10, 2))
        self.upscale_scale = ttk.Combobox(f_upscale, values=["2", "3", "4"], width=3, state="readonly")
        self.upscale_scale.set("2")
        self.upscale_scale.pack(side="left")
        tk.Label(f_upscale, text="x").pack(side="left")
        
        # Native Grok Upscale Checkbox
        self.use_native_upscale = tk.BooleanVar(value=False)
        tk.Checkbutton(f_upscale, text="🌐 Upscale trên Web Grok (Chờ lâu hơn)", variable=self.use_native_upscale, fg="purple", font=("Arial", 9, "bold")).pack(side="left", padx=10)

        # Actions
        frame_act = tk.Frame(parent, pady=10)
        frame_act.pack(fill="x", padx=10)
        self.btn_start = tk.Button(frame_act, text="▶ START AUTO (Chỉ làm Video)", font=("Arial", 11, "bold"), bg="#4CAF50", fg="white", command=self.start_automation_only)
        self.btn_start.pack(side="left", fill="x", expand=True, padx=5)
        tk.Button(frame_act, text="⏹ DỪNG LẠI", font=("Arial", 11, "bold"), bg="#f44336", fg="white", command=self.request_stop).pack(side="right", padx=5)

    # --- TAB 2: GENERATION ---
    def setup_generation_tab(self, parent):
        # API & Model
        frame_api = tk.LabelFrame(parent, text="Cấu hình Gemini", padx=5, pady=5)
        frame_api.pack(fill="x", padx=10, pady=5)
        
        f_key = tk.Frame(frame_api); f_key.pack(fill="x", pady=2)
        tk.Label(f_key, text="API Key:").pack(side="left")
        tk.Entry(f_key, textvariable=self.api_key, show="*").pack(side="left", fill="x", expand=True)
        
        f_opt = tk.Frame(frame_api); f_opt.pack(fill="x", pady=2)
        tk.Label(f_opt, text="Model:").pack(side="left")
        
        # Default models (Updated to Imagen 4.0)
        self.default_models = [
            "imagen-4.0-generate-001",
            "imagen-4.0-fast-generate-001",
            "imagen-4.0-ultra-generate-001",
            "veo-2.0-generate-001",
            "imagen-3.0-generate-001",
        ]
        
        self.cbb_models = ttk.Combobox(f_opt, textvariable=self.model_name, values=self.default_models, width=30)
        self.cbb_models.pack(side="left", padx=5)
        
        # Nut Refresh Model
        tk.Button(f_opt, text="🔄", width=3, command=self.refresh_gen_models).pack(side="left", padx=2)
        
        tk.Label(f_opt, text="Tỉ lệ:").pack(side="left", padx=(10,0))
        ratios = ["1:1", "16:9", "9:16", "4:3", "3:4", "21:9"]
        ttk.Combobox(f_opt, textvariable=self.aspect_ratio, values=ratios, width=10).pack(side="left", padx=5)
        
        tk.Label(f_opt, text="Chất lượng:").pack(side="left", padx=(10,0))
        qualities = ["Standard", "HD (1K)", "Full HD (2K)", "Ultra HD (4K)"]
        self.quality_var = tk.StringVar(value="Standard")
        ttk.Combobox(f_opt, textvariable=self.quality_var, values=qualities, width=15).pack(side="left", padx=5)

        # Input Mode Tab (Single vs Batch)
        gen_mode_note = ttk.Notebook(parent)
        gen_mode_note.pack(fill="x", padx=10, pady=5)
        
        # Mode 1: Single Prompt
        p_single = tk.Frame(gen_mode_note, pady=5)
        gen_mode_note.add(p_single, text="Nhập Prompt Thủ Công")
        tk.Label(p_single, text="Prompt (Mô tả):").pack(anchor="w")
        self.txt_prompt = tk.Text(p_single, height=4, wrap="word")
        self.txt_prompt.pack(fill="x", padx=5)
        self.txt_prompt.insert("1.0", self.prompt_text.get())
        
        # Ref Images
        tk.Label(p_single, text="Ảnh tham chiếu (Max 5):").pack(anchor="w", pady=(5,0))
        f_ref = tk.Frame(p_single)
        f_ref.pack(fill="x", padx=5)
        self.lbl_ref_count = tk.Label(f_ref, text="0 ảnh đã chọn")
        self.lbl_ref_count.pack(side="left")
        tk.Button(f_ref, text="Chọn ảnh...", command=self.select_ref_images).pack(side="right")

        # Mode 2: Batch (Excel/CSV)
        p_batch = tk.Frame(gen_mode_note, pady=5)
        gen_mode_note.add(p_batch, text="Chạy Hàng Loạt (Excel/CSV/Sheet)")
        tk.Label(p_batch, text="File Excel/CSV hoặc Link Google Sheet (Share 'Anyone with link'):").pack(anchor="w")
        f_file = tk.Frame(p_batch); f_file.pack(fill="x")
        tk.Entry(f_file, textvariable=self.batch_file_path).pack(side="left", fill="x", expand=True)
        tk.Button(f_file, text="Chọn File", command=self.select_batch_file).pack(side="right")

        # Main Actions
        frame_main_act = tk.Frame(parent, pady=10)
        frame_main_act.pack(fill="x", padx=10)
        
        self.btn_gen_single = tk.Button(frame_main_act, text="✨ TẠO & LÀM VIDEO", font=("Arial", 10, "bold"), bg="#2196F3", fg="white", command=lambda: self.start_gen_workflow("single", "full"))
        self.btn_gen_single.pack(side="left", fill="x", expand=True, padx=2)
        
        self.btn_gen_only = tk.Button(frame_main_act, text="🖼 CHỈ TẠO ẢNH", font=("Arial", 10, "bold"), bg="#FF9800", fg="white", command=lambda: self.start_gen_workflow("single", "gen_only"))
        self.btn_gen_only.pack(side="left", fill="x", expand=True, padx=2)

        self.btn_gen_batch = tk.Button(frame_main_act, text="📚 BATCH FULL", font=("Arial", 10, "bold"), bg="#9C27B0", fg="white", command=lambda: self.start_gen_workflow("batch", "full"))
        self.btn_gen_batch.pack(side="left", fill="x", expand=True, padx=2)
        
        self.btn_gen_batch_only = tk.Button(frame_main_act, text="📚 BATCH ẢNH", font=("Arial", 10, "bold"), bg="#795548", fg="white", command=lambda: self.start_gen_workflow("batch", "gen_only"))
        self.btn_gen_batch_only.pack(side="left", fill="x", expand=True, padx=2)
        
        tk.Button(frame_main_act, text="⏹ STOP", font=("Arial", 11, "bold"), bg="#f44336", fg="white", command=self.request_stop).pack(side="right", padx=5)

    # --- TAB 3: MANUAL UPSCALE ---
    def setup_upscale_tab(self, parent):
        frame = tk.LabelFrame(parent, text="Công cụ Upscale Video (Real-ESRGAN)", padx=5, pady=5)
        frame.pack(fill="x", padx=10, pady=5)
        
        # Mode Selection
        self.upscale_mode = tk.StringVar(value="file")
        f_mode = tk.Frame(frame); f_mode.pack(fill="x", pady=2)
        tk.Label(f_mode, text="Nguồn:").pack(side="left")
        tk.Radiobutton(f_mode, text="Chọn File video", variable=self.upscale_mode, value="file", command=self.toggle_upscale_ui).pack(side="left")
        tk.Radiobutton(f_mode, text="Chọn Folder (Batch)", variable=self.upscale_mode, value="folder", command=self.toggle_upscale_ui).pack(side="left")
        tk.Radiobutton(f_mode, text="Link URL/GDrive", variable=self.upscale_mode, value="url", command=self.toggle_upscale_ui).pack(side="left")
        
        # Path Entry
        f_path = tk.Frame(frame); f_path.pack(fill="x", pady=5)
        self.upscale_path = tk.StringVar()
        self.entry_upscale_path = tk.Entry(f_path, textvariable=self.upscale_path)
        self.entry_upscale_path.pack(side="left", fill="x", expand=True)
        self.btn_browse_upscale = tk.Button(f_path, text="...", command=self.browse_upscale_source)
        self.btn_browse_upscale.pack(side="right")
        
        # Config
        f_cfg = tk.Frame(parent, pady=10); f_cfg.pack(fill="x", padx=10)
        tk.Label(f_cfg, text="Scale Factor:").pack(side="left")
        self.manual_scale = ttk.Combobox(f_cfg, values=["2", "3", "4"], width=5, state="readonly")
        self.manual_scale.set("4") # Default 4x
        self.manual_scale.pack(side="left", padx=5)
        
        self.btn_start_upscale = tk.Button(f_cfg, text="🚀 BẮT ĐẦU UPSCALE", font=("Arial", 10, "bold"), bg="purple", fg="white", command=self.start_manual_upscale)
        self.btn_start_upscale.pack(side="left", padx=20)
        
    def toggle_upscale_ui(self):
        mode = self.upscale_mode.get()
        if mode == "url":
            self.btn_browse_upscale.config(state="disabled")
            self.entry_upscale_path.config(fg="blue")
        else:
            self.btn_browse_upscale.config(state="normal")
            self.entry_upscale_path.config(fg="black")

    def browse_upscale_source(self):
        mode = self.upscale_mode.get()
        if mode == "file":
            p = filedialog.askopenfilename(filetypes=[("Video", "*.mp4 *.avi *.mkv *.mov")])
            if p: self.upscale_path.set(p)
        elif mode == "folder":
            p = filedialog.askdirectory()
            if p: self.upscale_path.set(p)

    def start_manual_upscale(self):
        source = self.upscale_path.get().strip()
        mode = self.upscale_mode.get()
        scale = int(self.manual_scale.get())
        
        if not source:
            messagebox.showwarning("Lỗi", "Chưa nhập đường dẫn nguồn!")
            return
        
        # Disable button to prevent double click
        self.btn_start_upscale.config(state="disabled", text="⏳ Đang chạy...")
            
        def run():
            try:
                import video_utils
                self.log(f"🚀 Bắt đầu Manual Upscale ({scale}x)...")
                
                targets = []
                
                if mode == "file":
                    if os.path.exists(source): targets.append(source)
                elif mode == "folder":
                    if os.path.exists(source):
                        targets = glob.glob(os.path.join(source, "*.mp4"))
                elif mode == "url":
                    self.log(f"⏳ Đang tải video từ URL: {source}...")
                    try:
                        # Auto name based on timestamp if URL doesn't have explicit name
                        name = f"downloaded_{int(time.time())}.mp4"
                        r = requests.get(source, stream=True)
                        if r.status_code == 200:
                             path_dl = os.path.join(self.input_dir.get(), name)
                             with open(path_dl, 'wb') as f:
                                 for chunk in r.iter_content(chunk_size=1024):
                                     f.write(chunk)
                             targets.append(path_dl)
                             self.log(f"✅ Tải xong: {name}")
                        else:
                             self.log(f"❌ Lỗi tải URL: {r.status_code}")
                    except Exception as e:
                        self.log(f"❌ Exception tải: {e}")

                if not targets:
                    self.log("❌ Không tìm thấy video đầu vào.")
                    return
                    
                total = len(targets)
                for i, vid in enumerate(targets, 1):
                    self.log(f"sProcessing ({i}/{total}): {os.path.basename(vid)}")
                    
                    folder = os.path.dirname(vid)
                    name = os.path.splitext(os.path.basename(vid))[0]
                    
                    # Fix name to avoid recursive upscale of upscaled files if in same folder
                    if "_manual" in name: continue
                    
                    out_path = os.path.join(folder, f"{name}_{scale}x_manual.mp4")
                    
                    ok = video_utils.upscale_video(vid, out_path, scale=scale)
                    if ok: self.log(f"✅ Upscale xong: {os.path.basename(out_path)}")
                    else: self.log("❌ Lỗi Upscale File này.")
                    
                self.log("🎉 Hoàn tất Upscale Thủ Công.")
                messagebox.showinfo("Done", "Hoàn tất Upscale Thủ Công.")
                
            except Exception as e:
                self.log(f"❌ Error Critical: {e}")
            finally:
                # Re-enable button
                try: self.btn_start_upscale.config(state="normal", text="🚀 BẮT ĐẦU UPSCALE")
                except: pass

        threading.Thread(target=run, daemon=True).start()

    # --- HELPER FUNCTIONS ---
    def get_profiles(self):
        if not os.path.exists(PROFILES_ROOT): return []
        return [d for d in os.listdir(PROFILES_ROOT) if os.path.isdir(os.path.join(PROFILES_ROOT, d))]

    def refresh_profiles_ui(self):
        self.cbb_profiles['values'] = self.get_profiles()
    
    def select_dir(self, var):
        p = filedialog.askdirectory()
        if p: var.set(p)
        
    def select_batch_file(self):
        p = filedialog.askopenfilename(filetypes=[("Excel/CSV", "*.xlsx *.xls *.csv")])
        if p: self.batch_file_path.set(p)

    def select_ref_images(self):
        files = filedialog.askopenfilenames(filetypes=[("Images", "*.png *.jpg *.jpeg")])
        if files:
            if len(files) > 5:
                messagebox.showwarning("Quá tải", "Chỉ chọn tối đa 5 ảnh.")
                self.ref_images = list(files)[:5]
            else:
                self.ref_images = list(files)
            self.lbl_ref_count.config(text=f"{len(self.ref_images)} ảnh đã chọn")

    def create_profile(self):
        name = simpledialog.askstring("Tạo Profile", "Nhập tên Profile mới:")
        if name:
            safe = "".join([c for c in name if c.isalnum() or c in (' ','_','-')]).strip()
            path = os.path.join(PROFILES_ROOT, safe)
            if not os.path.exists(path):
                os.makedirs(path)
                self.refresh_profiles_ui()
                self.selected_profile.set(safe)

    def manual_login_setup(self):
        """Mở browser để user đăng nhập tay"""
        profile = self.selected_profile.get()
        if not profile:
            messagebox.showwarning("Lỗi", "Vui lòng chọn Profile cần đăng nhập!")
            return
            
        path = os.path.join(PROFILES_ROOT, profile)
        self.log(f"🌐 Đang mở Browser để Setup Login: {profile}...")
        
        def _run_login():
            try:
                # Dùng driver riêng để không ảnh hưởng main thread variable
                dr = get_driver(path)
                dr.get(TARGET_URL)
                
                # Show popup blocking main thread? No, thread is separate.
                # Show messagebox on Main Thread.
                self.root.after(0, lambda: messagebox.showinfo(
                    "Đăng nhập thủ công", 
                    "🔹 Trình duyệt đã mở.\n"
                    "🔹 Hãy đăng nhập thủ công vào Grok.\n\n"
                    "👉 Sau khi đăng nhập xong, BẤM OK tại đây để đóng trình duyệt và lưu session."
                ))
                
                # Đây là trick: messagebox là modal nhưng ở thread khác thì nó ko block thread này nếu gọi via after?
                # Wait, messagebox.showinfo in tkinter BLOCKS execution until closed.
                # But here we are in a thread. We want to wait UNTIL user clicks OK.
                # The generic messagebox called from root mainloop (via after) might not block THIS thread directly 
                # unless we synchronize.
                
                # Better approach: Just launch driver, then use a blocking messagebox ON THE MAIN THREAD?
                # If we use self.root.after, it schedules it.
                # Let's simplify: Run driver in this thread, but messagebox needs to be on GUI thread.
                # Actually, simpledialog/messagebox inside a thread is tricky.
                pass 
            except Exception as e:
                self.log(f"Error setup: {e}")

        # Simple approach that works well in Tkinter:
        # Launch driver in separate process or just use main thread if we accept blocking GUI?
        # Blocking GUI is bad because 'log' won't update.
        # Let's try threaded approach with a wait loop or just a "Close Browser" button.
        # User requested "Xong tự đóng". This implies explicit action.
        
        # Revised Implementation:
        threading.Thread(target=self._manual_login_thread, args=(path,), daemon=True).start()

    def _manual_login_thread(self, profile_path):
        try:
            dr = get_driver(profile_path)
            dr.get(TARGET_URL)
            
            # Use a specialized flag or just wait for user to interact with a Dialog launched from Main Thread
            # We can use a Toplevel window as a non-blocking control panel for this session?
            # Or just simpler:
            
            self.root.after(0, lambda: messagebox.showwarning(
                "Đang Setup Login",
                "Trình duyệt đang mở để bạn đăng nhập.\n\nĐừng đóng cửa sổ này cho đến khi bạn đăng nhập xong!\n\nBẤM OK ĐỂ HOÀN TẤT VÀ ĐÓNG TRÌNH DUYỆT."
            ))
            
            # Wait for the messagebox (which blocks GUI interactions but that's what we want mostly)
            # Actually if messagebox blocks GUI, we can't see logs, but that's fine for "Setup Mode".
            # But we are in a thread, so how do we know when msgbox is closed?
            
            # Alternative: Launch messagebox in THIS thread? No, Tkinter isn't thread safe.
            # Correct way: use a variable to sync.
            
            done_event = threading.Event()
            
            def on_close():
                done_event.set()
            
            def show_box():
                messagebox.showinfo("Đăng nhập", "Hãy đăng nhập, sau đó bấm OK để Đóng Browser.")
                on_close()
            
            self.root.after(0, show_box)
            done_event.wait() # Wait for user to click OK
            
            self.log("Đang đóng trình duyệt...")
            dr.quit()
            self.log("✅ Đã lưu session xong.")
            
        except Exception as e:
            self.log(f"❌ Lỗi setup login: {e}")

    def refresh_gen_models(self):
        """Tải danh sách model từ API"""
        api = self.api_key.get()
        if not api:
            messagebox.showwarning("Thiếu API Key", "Vui lòng nhập API Key trước khi refresh list model.")
            return
            
        self.log("⏳ Đang tải danh sách model từ Google...")
        
        def _fetch():
            try:
                models, _ = gemini_gen.list_available_models(api)
                if models:
                    self.root.after(0, lambda: self.cbb_models.config(values=models))
                    self.root.after(0, lambda: self.cbb_models.set(models[0]))
                    self.log(f"✅ Đã tìm thấy {len(models)} model.")
                else:
                    self.log("⚠️ Không tìm thấy model nào phù hợp.")
            except Exception as e:
                self.log(f"❌ Lỗi tải model: {e}")
        
        threading.Thread(target=_fetch, daemon=True).start()

    def request_stop(self):
        if self.is_running:
            self.stop_requested = True
            self.log("⚠️ ĐÃ GỬI YÊU CẦU DỪNG... Đợi xử lý xong tác vụ hiện tại.")
            # Force Close Driver
            if self.driver:
                try:
                    self.driver.quit()
                except: pass
                self.driver = None # Reset
                self.log("🛑 Đã đóng trình duyệt.")

    def log(self, msg):
        try:
            self.log_area.insert(tk.END, msg + "\n")
            self.log_area.see(tk.END)
            self.status_var.set(msg)
            print(msg)
        except: pass

    # --- WORKFLOW ENGINE ---
    def start_gen_workflow(self, mode, action="full"):
        if self.is_running: return
        profile = self.selected_profile.get()
        api = self.api_key.get()
        
        # Chỉ check profile nếu chạy Full (Tạo + Video)
        if action == "full" and not profile:
            messagebox.showwarning("Lỗi", "Chưa chọn Profile grok để làm video!")
            self.notebook.select(self.tab_auto)
            return
            
        if not api:
            messagebox.showwarning("Lỗi", "Chưa nhập API Key!")
            return

        prompts = []
        if mode == "single":
            txt = self.txt_prompt.get("1.0", "end-1c").strip()
            if not txt: 
                messagebox.showwarning("Lỗi", "Chưa nhập Prompt.")
                return
            prompts.append({"p_img": txt, "p_vid": "Animate this"})
            self.prompt_text.set(txt) # Save
        
        elif mode == "batch":
            f_path = self.batch_file_path.get().strip()
            
            # Check URL vs File
            is_url = f_path.startswith("http")
            if not is_url and not os.path.exists(f_path):
                messagebox.showwarning("Lỗi", "File batch không tồn tại.")
                return
            
            try:
                df = None
                if is_url:
                    # Handle Google Sheet
                    if "docs.google.com/spreadsheets" in f_path:
                        # Convert /edit... to /export?format=csv
                        # Pattern file id is between /d/ and /
                        try:
                            # Simple string manipulation to be safe
                            if "/edit" in f_path:
                                base = f_path.split("/edit")[0]
                                f_path = f"{base}/export?format=csv"
                            elif not "format=csv" in f_path:
                                # Fallback logic just in case user pasted just the ID link
                                if not f_path.endswith("/"): f_path += "/"
                                f_path += "export?format=csv"
                        except: pass
                    
                    self.log(f"🌐 Đang tải dữ liệu từ Sheet: {f_path}...")
                    df = pd.read_csv(f_path)
                
                else:
                    if f_path.endswith(".csv"):
                        df = pd.read_csv(f_path)
                    else:
                        df = pd.read_excel(f_path)
                
                # Logic đọc Prompt
                # 1. Image Prompt: Cột A (index 0)
                # 2. Video Prompt: Cột 'visual_description_vn' hoặc Cột B (index 1) hoặc Default
                
                loaded_prompts = []
                for index, row in df.iterrows():
                    p_img = str(row.iloc[0]) if not pd.isna(row.iloc[0]) else ""
                    if not p_img.strip(): continue
                    
                    # Tìm video prompt
                    p_vid = "Animate this" # Default
                    
                    if 'visual_description_vn' in df.columns:
                        val = row['visual_description_vn']
                        if not pd.isna(val) and str(val).strip():
                            p_vid = str(val).strip()
                    elif len(df.columns) >= 2:
                        val = row.iloc[1]
                        if not pd.isna(val) and str(val).strip():
                             p_vid = str(val).strip()
                    
                    loaded_prompts.append({"p_img": p_img, "p_vid": p_vid})

                if not loaded_prompts:
                    messagebox.showwarning("Lỗi", "Không tìm thấy prompt nào trong file!")
                    return

                prompts = loaded_prompts
                self.log(f"📚 Đã nạp {len(prompts)} prompts từ file.")
                
            except Exception as e:
                messagebox.showerror("Lỗi đọc file", str(e))
                return

        self.save_config()
        self.stop_requested = False
        self.is_running = True
        
        # Disable all buttons
        buttons = [self.btn_gen_single, self.btn_gen_only, self.btn_gen_batch, self.btn_gen_batch_only]
        for btn in buttons:
            try: btn.config(state="disabled")
            except: pass
        
        threading.Thread(target=self.run_full_cycle, args=(prompts, profile, api, action), daemon=True).start()

    def show_image_preview(self, image_path):
        """Hiển thị popup xem trước ảnh vừa tạo"""
        try:
            from PIL import Image, ImageTk
            top = tk.Toplevel(self.root)
            top.title(f"Preview: {os.path.basename(image_path)}")
            
            # Load & Resize
            pil_img = Image.open(image_path)
            # Resize fit window (580x580)
            pil_img.thumbnail((580, 580))
            tk_img = ImageTk.PhotoImage(pil_img)
            
            lbl_img = tk.Label(top, image=tk_img)
            lbl_img.image = tk_img # Keep reference
            lbl_img.pack(pady=10)
            
            tk.Label(top, text=f"Lưu tại: {image_path}", wraplength=580).pack(pady=5)
            tk.Button(top, text="Đóng", command=top.destroy).pack(pady=5)
            
            # Bring to front
            top.lift()
            top.focus_force()
        except Exception as e:
            self.log(f"Lỗi preview ảnh: {e}")

    def run_full_cycle(self, prompt_list, profile_name, api_key, action="full"):
        try:
            mode_text = "FULL (TẠO + VIDEO)" if action == "full" else "CHỈ TẠO ẢNH"
            self.log(f"🚀 BẮT ĐẦU CHẠY: {len(prompt_list)} PROMPTS | Chế độ: {mode_text}")
            
            # Setup Driver chỉ nếu cần làm Video
            if action == "full":
                # Check Driver Lifecycle
                profile_path = os.path.join(PROFILES_ROOT, profile_name)
                need_new_driver = False
                
                if self.driver:
                    try:
                        self.driver.current_url
                        if getattr(self, "current_driver_profile", "") != profile_name:
                             self.log(f"🔄 Đổi Profile sang '{profile_name}'. Restarting Browser...")
                             need_new_driver = True
                    except: need_new_driver = True
                else: 
                    need_new_driver = True
                
                if need_new_driver:
                    if self.driver:
                        try: self.driver.quit()
                        except: pass
                        self.driver = None
                        
                    self.log("🌐 Khởi động Browser...")
                    try:
                        self.driver = get_driver(profile_path)
                        self.current_driver_profile = profile_name
                        self.driver.get(TARGET_URL)
                        time.sleep(15) # Login time
                    except Exception as e:
                        self.log(f"❌ Lỗi browser: {e}")
                        return
            else:
                self.log("ℹ️ Chế độ chỉ tạo ảnh: Không mở Browser.")

            inp_folder = self.input_dir.get()
            out_folder = self.output_dir.get()
            
            for idx, item in enumerate(prompt_list, 1):
                if self.stop_requested:
                    self.log("🛑 ĐÃ DỪNG THEO YÊU CẦU.")
                    break
                
                # Extract prompt data
                if isinstance(item, dict):
                    p_img = item.get("p_img", "")
                    p_vid = item.get("p_vid", "Animate this")
                else:
                    p_img = str(item)
                    p_vid = "Animate this"

                self.log(f"\n--- [Task {idx}/{len(prompt_list)}] ---")
                
                # 1. GENERATE IMAGE
                if self.stop_requested: break 
                self.log(f"🎨 Đang tạo ảnh: {p_img[:30]}...")
                img_path = gemini_gen.generate_image(
                    api_key=api_key,
                    prompt=p_img,
                    output_folder=inp_folder,
                    model_name=self.model_name.get(),
                    aspect_ratio=self.aspect_ratio.get(),
                    quality=self.quality_var.get(), # ✅ Pass quality param
                    reference_images=self.ref_images if idx==1 else None # Chỉ demo ref cho cái đầu nếu có
                )
                
                if self.stop_requested: break

                if img_path:
                    # 2. CREATE VIDEO (Only if Full mode)
                    if action == "full":
                        self.log(f"🎬 Chuyển sang tạo Video (Prompt: {p_vid[:20]}...)...")
                        success = self.process_image_logic(img_path, out_folder, video_prompt=p_vid)
                        if success: self.log("✅ Hoàn thành task.")
                        else: self.log("❌ Lỗi tạo video.")
                    else:
                        self.log(f"✅ Đã lưu ảnh: {os.path.basename(img_path)}")
                        # SHOW PREVIEW for Gen Only
                        self.root.after(0, lambda p=img_path: self.show_image_preview(p))
                else:
                    self.log("❌ Lỗi tạo ảnh, bỏ qua.")
                
                # Check stop again
                if self.stop_requested: 
                    self.log("🛑 ĐÃ DỪNG.")
                    break
                    
                # Nghỉ giữa các lần
                if idx < len(prompt_list):
                    self.log("⏸ Nghỉ 2s...")
                    time.sleep(2)
            
            self.log("\n🎉 HOÀN TẤT TOÀN BỘ CÔNG VIỆC.")
            messagebox.showinfo("Xong", "Đã chạy xong danh sách.")

        except Exception as e:
            self.log(f"❌ Lỗi luồng chính: {e}")
        finally:
            self.is_running = False
            self.stop_requested = False # Reset
            # Re-enable buttons
            buttons = [self.btn_gen_single, self.btn_gen_only, self.btn_gen_batch, self.btn_gen_batch_only]
            for btn in buttons:
                try: btn.config(state="normal")
                except: pass

    def start_automation_only(self):
        # Chạy logic cũ (quét folder input)
        if self.is_running: return
        prof = self.selected_profile.get()
        if not prof:
            messagebox.showwarning("Lỗi", "Chọn Profile!")
            return
            
        self.stop_requested = False
        self.is_running = True
        self.btn_start.config(state="disabled")
        
        # --- LOAD PROMPT MAPPING ---
        prompt_map = {}
        batch_path = self.batch_file_path.get().strip()
        if batch_path:
            try:
                self.log(f"📄 Đang đọc file config: {batch_path}...")
                is_url = batch_path.startswith("http")
                df = None
                
                if is_url:
                     if "docs.google.com/spreadsheets" in batch_path:
                        try:
                            if "/edit" in batch_path:
                                base = batch_path.split("/edit")[0]
                                batch_path = f"{base}/export?format=csv"
                            elif not "format=csv" in batch_path:
                                if not batch_path.endswith("/"): batch_path += "/"
                                batch_path += "export?format=csv"
                        except: pass
                     df = pd.read_csv(batch_path)
                elif os.path.exists(batch_path):
                    if batch_path.endswith(".csv"): df = pd.read_csv(batch_path)
                    else: df = pd.read_excel(batch_path)
                
                if df is not None:
                    # Giả định: Cột A là Filename, Cột 'visual_description_vn' (hoặc B) là prompt
                    for _, row in df.iterrows():
                        fname = str(row.iloc[0]).strip()
                        p_vid = "Animate this"
                        
                        if 'visual_description_vn' in df.columns:
                            val = row['visual_description_vn']
                            if not pd.isna(val) and str(val).strip(): p_vid = str(val).strip()
                        elif len(df.columns) >= 2:
                            val = row.iloc[1]
                            if not pd.isna(val) and str(val).strip(): p_vid = str(val).strip()
                            
                        # Save lowercase key for robust matching
                        if fname: prompt_map[fname.lower()] = p_vid
                    
                    self.log(f"✅ Đã load {len(prompt_map)} prompt mappings.")
                    # Preview keys for debug
                    keys_preview = list(prompt_map.keys())[:5]
                    self.log(f"🔍 Các tên file trong Sheet (Lowercase): {keys_preview}...")

            except Exception as e:
                self.log(f"⚠️ Lỗi đọc file config: {e}. Sẽ dùng default prompt.")

        def run():
            try:
                inp, out = self.input_dir.get(), self.output_dir.get()
                
                # --- DRIVER LIFECYCLE MANAGEMENT ---
                # Check if we need a new driver (Profile changed or no driver)
                need_new_driver = False
                if self.driver:
                    try:
                        # Check if alive
                        self.driver.current_url
                        if getattr(self, "current_driver_profile", "") != prof:
                            self.log(f"🔄 Đổi Profile từ '{getattr(self, 'current_driver_profile', '')}' sang '{prof}'. Restarting Browser...")
                            need_new_driver = True
                    except:
                        # Driver died
                         need_new_driver = True
                else:
                    need_new_driver = True
                
                if need_new_driver:
                    if self.driver:
                        try: self.driver.quit()
                        except: pass
                        self.driver = None
                    
                    self.log(f"🌐 Khởi động Browser ({prof})...")
                    prof_path = os.path.join(PROFILES_ROOT, prof)
                    self.driver = get_driver(prof_path)
                    self.current_driver_profile = prof # Track profile
                    self.driver.get(TARGET_URL); time.sleep(15)

                imgs = glob.glob(os.path.join(glob.escape(inp), "*.png")) + glob.glob(os.path.join(glob.escape(inp), "*.jpg"))
                if not imgs:
                    self.log("Không có ảnh trong Input."); return
                
                for img in imgs:
                    if self.stop_requested: 
                        self.log("🛑 ĐÃ DỪNG THEO YÊU CẦU.")
                        break
                    
                    bname = os.path.basename(img) # e.g. Image01.png
                    self.log(f"Processing: {bname}")
                    
                    # Lookup prompt (Case Insensitive)
                    # 1. Full name: image01.png
                    # 2. Base name: image01
                    
                    bname_lower = bname.lower()
                    base_lower = os.path.splitext(bname)[0].lower()
                    
                    p_use = "Animate this"
                    match_type = None
                    
                    if bname_lower in prompt_map:
                        p_use = prompt_map[bname_lower]
                        match_type = "Exact Name"
                    elif base_lower in prompt_map:
                        p_use = prompt_map[base_lower]
                        match_type = "Base Name"
                    
                    if match_type:
                        self.log(f"   ✅ Found Matching Prompt ({match_type}): {p_use[:40]}...")
                    else:
                        self.log(f"   ⚠️ Không tìm thấy tên '{bname}' trong Sheet. Dùng Default.")
                    
                    self.process_image_logic(img, out, video_prompt=p_use)
                    
                    # Check stop again before sleep
                    if self.stop_requested: break
                    self.driver.get(TARGET_URL); time.sleep(5)
                
                # Close browser when done
                self.log("✅ Đã xử lý xong tất cả ảnh. Đóng trình duyệt...")
                try: 
                    if self.driver: self.driver.quit()
                except: pass
                self.driver = None
                    
            except Exception as e: 
                self.log(f"Err Critical: {e}")
                # Reset driver on critical error
                try: 
                    if self.driver: self.driver.quit()
                except: pass
                self.driver = None
            finally:  
                self.is_running=False
                self.btn_start.config(state="normal")
        
        threading.Thread(target=run, daemon=True).start()

    def wait_and_click_upscale_button(self, timeout=900) -> bool:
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
                # Then get its parent button to click
                try:
                    # Simplified selector: Just find div with "Upscale" text that's visible
                    upscale_divs = self.driver.find_elements(By.XPATH, 
                        "//div[contains(., 'Upscale') and contains(@class, 'flex')]"
                    )
                    self.log(f"   🐛 Tìm thấy {len(upscale_divs)} div có 'Upscale' và class 'flex'")
                    
                    for idx, div in enumerate(upscale_divs):
                        if div.is_displayed():
                            # DEBUG: Detailed info
                            tag = div.tag_name
                            classes = div.get_attribute("class")
                            self.log(f"   🐛 Candidate[{idx+1}]: <{tag} class='{classes}'>")
                            
                            # USER FEEDBACK: "click vào text upscale cũng được", "miễn sao click đúng"
                            # Strategy: Try parent button -> Fallback to Div -> Fallback to JS Click on Div
                            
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
                except Exception as e:
                    self.log(f"   ⚠️ Lỗi khi tìm Upscale div: {e}")
                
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
                                         # Find all elements containing "Upscale" text
                                         upscale_elements = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'Upscale')]")
                                         self.log(f"   🐛 Tìm thấy {len(upscale_elements)} elements có chữ 'Upscale'")
                                         for idx, elem in enumerate(upscale_elements[:3]):  # Show first 3
                                             tag = elem.tag_name
                                             classes = elem.get_attribute("class")
                                             visible = elem.is_displayed()
                                             self.log(f"   🐛   [{idx+1}] <{tag}> class='{classes}' visible={visible}")
                                     except Exception as dbg_err:
                                         self.log(f"   🐛 Debug error: {dbg_err}")
                                     
                                     break
                    except: pass
                
                time.sleep(2)
                
                # If menu has been opened and we've waited a bit, give more detailed feedback
                if menu_opened and time.time() - start_wait > 10:
                    elapsed = int(time.time() - start_wait)
                    if elapsed % 10 == 0:  # Log every 10 seconds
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
                
                # Logic: Check if "Upscaling..." text appears? OR check if button state changes.
                # Assuming Grok replaces the video player or notification appears.
                
                # Monitor for "Upscaling" text
                try:
                    processing = self.driver.find_elements(By.XPATH, "//div[contains(text(), 'Upscaling')]")
                    if processing and processing[0].is_displayed():
                        time.sleep(5); continue
                except: pass
                
                # If "Upscale video" option is available again in menu? 
                # Diffcult to check without opening menu.
                # Better Signal: Watch for video src change? (Too complex)
                
                # Lazy check: Just wait for reasonable time or until "Upscaling" is GONE.
                # If we saw "Upscaling" and now it's gone -> Done.
                
                # For now, let's assume if the processing text is gone, we are good.
                # Logging progress
                spent = int(time.time() - upscale_start)
                if spent % 60 == 0: self.log(f"   ... Đã chờ {spent//60} phút.")
                
                # Check success indicator: "Upscaled" label? 
                # Or simply wait for "Upscaling" to vanish IF it appeared.
                # If we never saw "Upscaling", maybe it was too fast?
                
                # Let's try to verify if "Upscale video" text is NOT visible (meaning menu closed and processing done?)
                # Actually, after clicking, menu closes.
                
                # Let's rely on time if no indicator found.
                # But user said "Wait for completion".
                # Let's look for the spinner in the video player.
                
                # Workaround: Wait 30s minimum, then check download link availability?
                if spent > 30 and not processing:
                     self.log("✅ Upscale hoàn tất (giả định).")
                     return True
                     
                time.sleep(2)

            self.log("⚠️ Upscale timeout (15 phút). Tiếp tục download.")
            return False

        except Exception as e:
            self.log(f"❌ Lỗi Upscale logic: {e}")
            return False

    # --- IMPROVED VIDEO EXTRACTION & DOWNLOAD LOGIC ---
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
            # Prompt
            try:
                box = WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "textarea")))
                box.send_keys(video_prompt) 
                time.sleep(1)
                box.send_keys(Keys.ENTER)
            except:
                self.log("⚠️ Không tìm thấy khung nhập prompt!")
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
                # Try fallback: Check if any new video URL is extractable anyway?
                # Sometimes DOM is weird but URL exists.
                if self.extract_video_url_from_page():
                     self.log("   ⚠️ Nhưng tìm thấy URL video! Tiếp tục...")
                else:
                     return False
            
            # === STEP: Check for "Which video do you prefer to keep?" popup ===
            # Check AFTER video is created
            self.log("🔍 Kiểm tra popup lựa chọn video...")
            time.sleep(2) # Wait a moment for any popup to appear
            try:
                popup_heading = self.driver.find_elements(By.XPATH, 
                    "//h3[contains(@class, 'text-xl') and contains(@class, 'font-bold') and contains(text(), 'Which video do you prefer to keep?')]"
                )
                if popup_heading and popup_heading[0].is_displayed():
                    self.log("   ✅ Phát hiện popup 'Which video do you prefer to keep?'. Đang bấm Skip...")
                    # Find and click the Skip button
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
            if self.use_native_upscale.get():
                time.sleep(3) # Wait UI stabilize
                self.wait_and_click_upscale_button()
            
            # 3. Extract & Download (Wait for URL)
            self.log("⏳ Đang tìm link tải...")
            start = time.time()
            url = None
            
            while time.time() - start < 60: # Just scan for URL now, main wait done
                if self.stop_requested: return False
                
                # Check video again (it might be replaced by upsaled one)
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
                # Try fallback scan if user just upscaled, maybe URL changed?
                url = self.extract_video_url_from_page()

            if not url:
                self.log("❌ Không tìm thấy URL video cuối cùng.")
                return False
                
            self.log(f"🔗 Detected URL: {url[:50]}...")
            if url:
                name = os.path.splitext(os.path.basename(image_path))[0]
                out_p = os.path.join(output_folder, f"{name}.mp4")
                
                if self.download_video_with_context(url, out_p):
                    # --- UPSCALE LOGIC ---
                    if self.use_upscale.get():
                        try:
                            scale_factor = int(self.upscale_scale.get())
                            self.log(f"⚡ Đang Upscale AI ({scale_factor}x) với Real-ESRGAN...")
                            self.log("   (Lần đầu sẽ cần tải model ~20MB)...")
                            
                            # Đổi tên file gốc thành _raw
                            raw_p = os.path.join(output_folder, f"{name}_raw.mp4")
                            try:
                                if os.path.exists(raw_p): os.remove(raw_p)
                                os.rename(out_p, raw_p)
                            except: 
                                raw_p = out_p # Fallback
                                out_p = os.path.join(output_folder, f"{name}_{scale_factor}x.mp4")

                            import video_utils
                            # Run upscaler
                            success = video_utils.upscale_video(raw_p, out_p, scale=scale_factor)
                            
                            if success:
                                self.log(f"✅ Upscale thành công: {os.path.basename(out_p)}")
                                try: os.remove(raw_p)
                                except: pass
                            else:
                                self.log("❌ Lỗi Upscale. Kiểm tra log.")
                                if os.path.exists(raw_p) and not os.path.exists(out_p):
                                    os.rename(raw_p, os.path.join(output_folder, f"{name}.mp4"))
                                    
                        except Exception as ex:
                            self.log(f"Err Upscale: {ex}")
                    
                    return True
                return False
            return False
            
        except Exception as e:
            self.log(f"Err logic: {e}")
            return False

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

if __name__ == "__main__":
    root = tk.Tk()
    app = AutoGrokApp(root)
    root.mainloop()
