"""
AMVD Worker - Công cụ xử lý Storyboard và Image Generation (Python Engine)
Thay thế phiên bản Web cũ, hỗ trợ chạy ngầm và đa luồng.
Cập nhật: Dùng google.genai SDK mới + model name chuẩn.
"""
import os
import sys
import json
import time
import base64
import threading
from pathlib import Path
from google import genai
from google.genai import types
from PIL import Image
import io

class AMVDWorker:
    def __init__(self, settings: dict):
        self.settings = settings
        self.api_key = settings.get('gemini_api_key')
        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
        else:
            self.client = None
        
        self.output_root = Path(os.path.dirname(__file__)).parent / "output" / "amvd_output"
        self.output_root.mkdir(parents=True, exist_ok=True)

    def process_audio(self, audio_path: str, style_preset: str, concept: str = 'music', img_model: str = 'gemini-2.5-flash-image', segment_duration: int = 5, prompt_excel_path: str = None):
        """Xử lý một bài nhạc: Phân tích -> Tạo Storyboard -> Vẽ ảnh
        
        Args:
            prompt_excel_path: Optional path to Excel/CSV file with manual prompts.
                              When provided, bypasses AI storyboard generation.
        """
        audio_file = Path(audio_path)
        project_name = audio_file.stem
        project_dir = self.output_root / project_name
        project_dir.mkdir(parents=True, exist_ok=True)
        
        print(f"[AMVD] Đang xử lý project: {project_name} | Style: {style_preset} | Model: {img_model}")
        
        # Copy audio to project dir for later stages (Youtube Master)
        import shutil
        target_audio = project_dir / audio_file.name
        if not target_audio.exists():
            shutil.copy2(audio_path, target_audio)
        
        if not self.client:
            raise ValueError("Chưa cấu hình API key! Kiểm tra gemini_api_key trong settings.json")
        
        try:
            # 1. Phân tích Audio — RESUME: dùng lại storyboard nếu đã có
            storyboard_file = project_dir / "storyboard.json"
            if storyboard_file.exists():
                try:
                    with open(storyboard_file, 'r', encoding='utf-8') as f:
                        storyboard = json.load(f)
                    if storyboard and 'segments' in storyboard and len(storyboard['segments']) > 0:
                        print(f"  [AMVD] ♻️ RESUME: Dùng lại storyboard có sẵn ({len(storyboard['segments'])} cảnh)")
                    else:
                        storyboard = None  # File lỗi, tạo lại
                except (json.JSONDecodeError, OSError):
                    storyboard = None  # File hỏng, tạo lại
            else:
                storyboard = None
            
            if storyboard is None:
                if prompt_excel_path:
                    # Use manual prompts from Excel/CSV
                    segments = self._load_prompts_from_excel(prompt_excel_path)
                    storyboard = {
                        'mood': 'manual',
                        'tempo': 'manual',
                        'durationSeconds': 0,
                        'segments': segments
                    }
                    print(f"  [AMVD] Loaded {len(segments)} prompts from Excel")
                else:
                    storyboard = self._analyze_audio(audio_path, style_preset, concept, segment_duration=segment_duration)
                
                if not storyboard or 'segments' not in storyboard:
                    raise ValueError("AI không tạo được storyboard hợp lệ")
                
                # Lưu storyboard.json
                with open(storyboard_file, "w", encoding="utf-8") as f:
                    json.dump(storyboard, f, indent=2, ensure_ascii=False)
            
            # 2. Tạo ảnh đa luồng — RESUME: tự skip ảnh đã có
            self._generate_images_parallel(storyboard['segments'], project_dir, img_model)
            
            return {"success": True, "project_dir": str(project_dir), "segments": len(storyboard['segments'])}
            
        except Exception as e:
            print(f"[AMVD] Lỗi xử lý {project_name}: {str(e)}")
            return {"success": False, "error": str(e)}

    def _analyze_audio(self, audio_path, style_prompt, concept, segment_duration=5):
        """Gọi Gemini để nghe nhạc và viết kịch bản hình ảnh (Dùng SDK mới)"""
        model_name = 'gemini-2.5-flash'
        print(f"  [AMVD] Đang gọi model {model_name} để phân tích...")
        
        # Upload file audio qua SDK mới
        print(f"  [AMVD] Đang tải audio lên Gemini AI...")
        audio_file = self.client.files.upload(file=audio_path)
        
        # Style mặc định nếu trống
        visual_style = style_prompt or "Cinematic, Photorealistic, High Contrast"

        # System instructions 
        system_prompt = f"""
  Role: You are an AI Visual Director and Art Style Specialist.
  
  Goal: Create a visual storyboard for a Music Video based on the user's chosen style: "{visual_style}".
  
  CRITICAL RULES FOR IMAGE PROMPTS:
  1. STYLE CONSISTENCY: 
     - First, define a specific "Art Style Description" and a 3-5 color "Color Palette" based on "{visual_style}".
     - EVERY generated 'imagePrompt' MUST start with this description.
  
  2. COMPOSITION RULE (Natural Split-Screen):
     - All images must use a split composition to allow space for lyrics.
     - LEFT 30% (Negative Space): DO NOT use solid flat colors. Use "Heavily blurred background elements", "Soft out-of-focus area", or "Minimalist textures belonging to the environment". It must look natural.
     - RIGHT 70% (Main Focus): The sharp, detailed subject illustrating the lyrics/beat.

  3. SCENE CONTENT (IMPORTANT):
     - MINIMIZE scenes with people or groups of people. 
     - PREFER: Landscapes, environment shots, close-ups of objects, medium shots of scenery, or long-distance shots.
     - Why: These types of scenes result in better video generation quality with less distortion.
  
  Process:
  1. ANALYZE INPUT: Listen to audio for mood, tempo, lyrics.
  2. SEGMENT: Split into {segment_duration}-second segments.
  3. GENERATE: Create the JSON output.
  
  Output Format:
  Return the result strictly as a JSON object.
  """
        
        # Schema chuẩn để ép AI trả về đúng JSON
        generation_config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema={
                "type": "OBJECT",
                "properties": {
                    "mood": {"type": "STRING"},
                    "tempo": {"type": "STRING"},
                    "durationSeconds": {"type": "NUMBER"},
                    "segments": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "id": {"type": "INTEGER"},
                                "timestamp": {"type": "STRING"},
                                "lyric": {"type": "STRING"},
                                "imagePrompt": {"type": "STRING"},
                                "cameraMovement": {"type": "STRING"}
                            },
                            "required": ["id", "timestamp", "lyric", "imagePrompt", "cameraMovement"]
                        }
                    }
                },
                "required": ["mood", "tempo", "durationSeconds", "segments"]
            }
        )
        
        response = self.client.models.generate_content(
            model=model_name,
            contents=[audio_file, system_prompt, "Analyze this audio and generate the visual script based on the system instructions."],
            config=generation_config
        )
        
        try:
            # Lấy text sạch từ response
            text = response.text
            data = json.loads(text)
            print(f"  [AMVD] {model_name} đã tạo xong kịch bản ({len(data.get('segments', []))} cảnh)")
            return data
        except Exception as e:
            # Debug log nếu AI trả về format lạ
            print(f"  [AMVD] Lỗi parse JSON. Response gốc: {response.text[:200]}")
            raise ValueError(f"AI trả về dữ liệu không đúng định dạng: {str(e)}")

    def _generate_images_parallel(self, segments, project_dir, img_model='gemini-2.5-flash-image', max_retries=3):
        """Vẽ ảnh đa luồng + retry ảnh lỗi"""
        image_dir = project_dir / "images"
        image_dir.mkdir(exist_ok=True)
        
        # Track kết quả
        results_lock = threading.Lock()
        success_list = []
        failed_list = []
        
        # Limit concurrency to avoid rate limits
        semaphore = threading.Semaphore(3) 

        # Count existing images for resume summary
        skipped_count = 0

        def worker(segment):
            nonlocal skipped_count
            with semaphore:
                prompt = segment['imagePrompt']
                idx = segment['id']
                img_path = image_dir / f"scene_{idx:03d}.png"
                
                # RESUME: Skip nếu ảnh đã tồn tại và > 1KB (file hợp lệ)
                if img_path.exists() and img_path.stat().st_size > 1024:
                    with results_lock:
                        success_list.append(idx)
                        skipped_count += 1
                    return
                
                for attempt in range(1, max_retries + 1):
                    try:
                        img_data = self._call_image_gen(prompt, img_model)
                        with open(img_path, "wb") as f:
                            f.write(img_data)
                        print(f"  [AMVD] ✓ Đã vẽ xong ảnh {idx} (16:9) | Model: {img_model}" + (f" (lần {attempt})" if attempt > 1 else ""))
                        with results_lock:
                            success_list.append(idx)
                        return  # Thành công, thoát vòng retry
                    except Exception as e:
                        if attempt < max_retries:
                            wait_time = attempt * 3  # Chờ 3s, 6s, 9s trước khi retry
                            print(f"  [AMVD] ⚠ Lỗi vẽ ảnh {idx} (lần {attempt}/{max_retries}): {e}")
                            print(f"  [AMVD]   → Đợi {wait_time}s rồi thử lại...")
                            time.sleep(wait_time)
                        else:
                            print(f"  [AMVD] ✗ Thất bại vẽ ảnh {idx} sau {max_retries} lần: {e}")
                            with results_lock:
                                failed_list.append({"id": idx, "prompt": prompt, "error": str(e)})

        threads = []
        for seg in segments:
            t = threading.Thread(target=worker, args=(seg,))
            threads.append(t)
            t.start()
            time.sleep(1) 

        for t in threads:
            t.join()
        
        # Log tổng kết
        total = len(segments)
        new_count = len(success_list) - skipped_count
        summary_parts = [f"{len(success_list)}/{total} thành công"]
        if skipped_count > 0:
            summary_parts.append(f"♻️ {skipped_count} có sẵn")
        if new_count > 0:
            summary_parts.append(f"🆕 {new_count} mới")
        if len(failed_list) > 0:
            summary_parts.append(f"❌ {len(failed_list)} thất bại")
        print(f"  [AMVD] === KẾT QUẢ VẼ ẢNH: {', '.join(summary_parts)} ===")
        if failed_list:
            for f in failed_list:
                print(f"  [AMVD]   ✗ Ảnh {f['id']}: {f['error'][:80]}")
        
        # Lưu danh sách lỗi vào file để retry sau
        if failed_list:
            failed_file = project_dir / "failed_images.json"
            with open(failed_file, "w", encoding="utf-8") as fp:
                json.dump(failed_list, fp, indent=2, ensure_ascii=False)
            print(f"  [AMVD] 📝 Đã lưu danh sách ảnh lỗi vào: {failed_file}")
        
        return {"success": success_list, "failed": failed_list}
    
    def retry_failed_images(self, project_dir: str, img_model: str = 'gemini-2.5-flash-image', max_retries: int = 3):
        """Tạo lại các ảnh bị lỗi từ danh sách failed_images.json"""
        project_dir = Path(project_dir)
        failed_file = project_dir / "failed_images.json"
        storyboard_file = project_dir / "storyboard.json"
        
        if not failed_file.exists():
            print(f"[AMVD] Không tìm thấy file ảnh lỗi: {failed_file}")
            return {"success": [], "failed": []}
        
        with open(failed_file, "r", encoding="utf-8") as f:
            failed_list = json.load(f)
        
        if not failed_list:
            print(f"[AMVD] Không có ảnh lỗi cần tạo lại!")
            return {"success": [], "failed": []}
        
        print(f"[AMVD] 🔄 Đang tạo lại {len(failed_list)} ảnh bị lỗi...")
        
        # Tạo segments từ failed list
        segments = [{"id": item["id"], "imagePrompt": item["prompt"]} for item in failed_list]
        
        result = self._generate_images_parallel(segments, project_dir, img_model, max_retries)
        
        # Cập nhật lại file lỗi (xóa ảnh đã retry thành công)
        if result["failed"]:
            with open(failed_file, "w", encoding="utf-8") as f:
                json.dump(result["failed"], f, indent=2, ensure_ascii=False)
        else:
            # Xóa file lỗi nếu đã sửa hết
            failed_file.unlink(missing_ok=True)
            print(f"[AMVD] ✓ Đã tạo lại tất cả ảnh thành công!")
        
        return result

    def _call_image_gen(self, prompt, model_name='gemini-2.5-flash-image'):
        """Gọi model vẽ ảnh 16:9 (Gemini 2.5 Flash Image hoặc Gemini 3 Pro Image Preview)"""
        try:
            # Try new SDK first (google-genai >= 1.15+), fall back for older versions
            try:
                config = types.GenerateContentConfig(
                    response_modalities=['Image'],
                    image_config=types.ImageConfig(
                        aspect_ratio="16:9",
                    ),
                )
            except AttributeError:
                # Fallback for older SDK: no ImageConfig, embed aspect ratio in prompt
                print(f"  [AMVD] ⚠ SDK cũ không hỗ trợ ImageConfig, dùng prompt thay thế")
                prompt = f"[Aspect ratio: 16:9, widescreen landscape orientation] {prompt}"
                config = types.GenerateContentConfig(
                    response_modalities=['Image'],
                )
            
            response = self.client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config
            )
            
            # Logic extract ảnh từ response
            if response.candidates and response.candidates[0].content.parts:
                for part in response.candidates[0].content.parts:
                    if part.inline_data:
                        return part.inline_data.data
                    
            # Nếu AI trả về text thay vì ảnh
            resp_text = ""
            try:
                resp_text = response.text[:100] if response.text else "No response"
            except:
                resp_text = "Cannot read response"
            print(f"  [AMVD] AI ({model_name}) trả về text thay vì ảnh: {resp_text}...")
            raise ValueError(f"Model {model_name} chưa trả về file ảnh trực tiếp")
                    
        except Exception as e:
            print(f"  [AMVD] Lỗi khi gọi API vẽ ảnh ({model_name}): {e}")
            raise

    def _get_system_prompt(self, concept, visual_style):
        if concept == 'music':
            return f"Vibe: Music Video. Style: {visual_style}. Rule: Left 30% blur for lyrics, Right 70% subject."
        elif concept == 'film':
            return f"Vibe: Cinematic Storytelling. Style: {visual_style}. Deep shadows, emotional framing."
        return f"Vibe: Documentary/Science. Style: {visual_style}. Clear, illustrative, clean."

    def _load_prompts_from_excel(self, excel_path):
        """Load image prompts from Excel (.xlsx) or CSV (.csv) file.

        Expected columns: id, imagePrompt
        Optional columns: timestamp, lyric, cameraMovement

        Returns: list of segment dicts matching storyboard format.
        """
        ext = os.path.splitext(excel_path)[1].lower()

        if ext == '.csv':
            import csv
            rows = []
            with open(excel_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    rows.append(row)
        elif ext in ('.xlsx', '.xls'):
            import openpyxl
            wb = openpyxl.load_workbook(excel_path, read_only=True)
            ws = wb.active
            headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
            rows = []
            for row in ws.iter_rows(min_row=2, values_only=True):
                row_dict = {h: v for h, v in zip(headers, row) if h is not None}
                rows.append(row_dict)
            wb.close()
        else:
            raise ValueError(f"Unsupported file format: {ext}. Use .xlsx or .csv")

        segments = []
        for i, row in enumerate(rows):
            prompt = row.get('imagePrompt', '') or row.get('prompt', '') or row.get('image_prompt', '')
            if not prompt or not str(prompt).strip():
                continue
            seg = {
                'id': int(row.get('id', i + 1)),
                'imagePrompt': str(prompt).strip(),
                'timestamp': str(row.get('timestamp', '')),
                'lyric': str(row.get('lyric', '')),
                'cameraMovement': str(row.get('cameraMovement', 'static'))
            }
            segments.append(seg)

        if not segments:
            raise ValueError(f"No valid prompts found in {os.path.basename(excel_path)}")

        print(f"  [AMVD] Loaded {len(segments)} prompts from {os.path.basename(excel_path)}")
        return segments

if __name__ == "__main__":
    # Test nhanh
    test_settings = {"gemini_api_key": "YOUR_KEY"}
    # worker = AMVDWorker(test_settings)
    # worker.process_audio("path/to/audio.mp3", "Anime Style")
