import os
import time
import io
from google import genai
from google.genai import types
from PIL import Image


# ===== DANH SÁCH MODEL CŨ CẦN REPLACE =====
DEPRECATED_MODELS = [
    "gemini-pro-vision",
    "gemini-1.5-flash",
    "imagen-3.0-generate-001",
    "gemini-pro",
    "gemini-2.0-flash-experimental"
]

# ===== DANH SÁCH MODELS HỖ TRỢ IMAGE GENERATION =====
IMAGE_GEN_KEYWORDS = [
    "imagen",
    "veo",
    "image-generation",
    "generate-001"
]


def list_available_models(api_key):
    """
    List tất cả models có sẵn từ Google Generative AI.
    Filter những model hỗ trợ image generation dựa trên tên model.
    """
    try:
        print("=" * 70)
        print("🔍 KIỂM TRA MODELS CÓ SẴN (Step-by-Step)")
        print("=" * 70)
        
        client = genai.Client(api_key=api_key)
        models = client.models.list()
        
        image_gen_models = []
        all_models = []
        
        # Keywords để nhận diện model tạo ảnh
        keywords = ["imagen", "veo", "image-generation", "image-preview"]
        
        for model in models:
            m_name = model.name
            all_models.append(m_name)
            
            # Filter by name match
            if any(k in m_name.lower() for k in keywords):
                image_gen_models.append(m_name)
        
        # Sort ưu tiên: Imagen > Veo > Others
        # Imagen 4 > Imagen 3, etc.
        image_gen_models.sort(key=lambda x: (
            0 if "imagen-4" in x else 
            1 if "imagen-3" in x else 
            2 if "imagen" in x else 
            3 if "veo" in x else 
            4
        ))

        print(f"📋 Tìm thấy {len(image_gen_models)} models tạo ảnh tiềm năng:")
        for m in image_gen_models:
            print(f"   ✅ {m}")
            
        return image_gen_models, all_models
        
    except Exception as e:
        print(f"❌ Lỗi khi list models: {e}")
        return [], []


def generate_image(api_key, prompt, output_folder, model_name=None, aspect_ratio="1:1", quality="Standard", reference_images=None):
    """
    Tạo ảnh từ văn bản sử dụng Gemini (Imagen/Veo).
    """
    try:
        # ===== Logic Prompt Enhancement theo Quality =====
        quality_prompts = {
            "Standard": "",
            "HD (1K)": ", high definition, detailed, 1k resolution",
            "Full HD (2K)": ", 2k resolution, highly detailed, sharp focus, crystal clear",
            "Ultra HD (4K)": ", 4k resolution, ultra detailed, masterpiece, best quality, 8k, photorealistic"
        }
        suffix = quality_prompts.get(quality, "")
        if suffix:
            prompt = f"{prompt}{suffix}"
            print(f"✨ Enhanced Prompt ({quality}): {prompt}")
        # ===== BƯỚC 1: Auto-detect model =====
        # Lấy danh sách thực tế từ API để chắc chắn model tồn tại
        candidates, _ = list_available_models(api_key)
        
        target_model = model_name
        
        # Nếu model_name được chỉ định nhưng không có trong list khả dụng => Warning & Fallback
        if target_model:
             # Check loose match (e.g. user passed "imagen-3.0" but listing says "models/imagen-3.0...")
             found = False
             for c in candidates:
                 if target_model in c:
                     target_model = c
                     found = True
                     break
             if not found:
                 print(f"⚠️  Model yêu cầu '{target_model}' không tìm thấy trong tài khoản. Sẽ chọn model tốt nhất khác.")
                 target_model = None

        # Nếu chưa có model (hoặc đã reset về None), chọn cái đầu tiên trong list ưu tiên
        if not target_model:
            if candidates:
                target_model = candidates[0]
                print(f"ℹ️  Đã tự động chọn model tốt nhất: {target_model}")
            else:
                print("❌ Không tìm thấy bất kỳ model tạo ảnh nào (Imagen/Veo) cho API key này.")
                return None

        print(f"--- [Generate] Prompt: {prompt[:40]}... | Model: {target_model} ---")
        
        client = genai.Client(api_key=api_key)
        
        # ===== BƯỚC 2: Gửi Request =====
        print(f"🔄 Đang gửi request tới API ({target_model})...")
        
        # ===== BƯỚC 1: Loop thử từng model =====
        result_response = None
        used_model = None

        for attempt_model in candidates:
            if not attempt_model: continue
            print(f"🔄 Đang thử model: {attempt_model}")
            
            try:
                # Cấu hình
                cfg = types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio=aspect_ratio,
                    output_mime_type="image/png",
                )
                
                resp = client.models.generate_images(
                    model=attempt_model,
                    prompt=prompt,
                    config=cfg,
                )
                
                if resp.generated_images:
                    result_response = resp
                    used_model = attempt_model
                    print(f"✅ Thành công với model: {attempt_model}")
                    break # Success!
                    
            except Exception as e:
                print(f"❌ Thất bại với {attempt_model}: {e}")
                continue
        
        if not result_response:
             print("❌ Tất cả các model đều thất bại.")
             return None

        # ===== BƯỚC 2: Xử lý kết quả =====
        print("✅ Bắt đầu lưu ảnh...")
        
        if not os.path.exists(output_folder):
            os.makedirs(output_folder)
            
        timestamp = int(time.time())
        safe_prompt = "".join(c for c in prompt if c.isalnum() or c.isspace())[:30]
        safe_prompt = safe_prompt.replace(" ", "_").strip("_")
        filename = f"gen_{safe_prompt}_{timestamp}.png"
        output_path = os.path.join(output_folder, filename)
        
        try:
            img_obj = result_response.generated_images[0]
            if img_obj.image and img_obj.image.image_bytes:
                img_bytes = img_obj.image.image_bytes
                img = Image.open(io.BytesIO(img_bytes))
                img.save(output_path, "PNG")
                
                if os.path.exists(output_path):
                    print(f"✅ Đã lưu: {output_path}")
                    return output_path
            else:
                print("❌ Dữ liệu ảnh không hợp lệ.")
                return None
                
        except Exception as e:
            print(f"❌ Lỗi lưu ảnh: {e}")
            return None

    except Exception as e:
        import traceback
        print(f"\n❌ LỖI CHUNG:")
        traceback.print_exc()
        return None


# ===== WRAPPER FUNCTION CHO GUI (BACKWARD COMPATIBLE) =====
def create_image_from_prompt(api_key, prompt, output_folder, aspect_ratio="1:1", quality="Standard", reference_images=None, model_name=None):
    """
    Wrapper function dễ dùng cho GUI.
    """
    return generate_image(
        api_key=api_key,
        prompt=prompt,
        output_folder=output_folder,
        model_name=model_name,
        aspect_ratio=aspect_ratio,
        quality=quality, # ✅ Pass quality param
        reference_images=reference_images
    )


# ===== TEST FUNCTION =====
def test_generate_image():
    """Test function để kiểm tra generate_image hoạt động"""
    
    # ⚠️ Thay YOUR_API_KEY bằng API key thực tế
    api_key = "AIzaSyCTXmDUJbj8HX1xKS02w66c7IgT2AZ3ym4"
    output_folder = "./output"
    
    print("\n" + "=" * 70)
    print("🚀 TEST 1: AUTO-DETECT MODEL & TẠO ẢNH")
    print("=" * 70)
    
    # Test 1: model_name=None (auto-detect)
    result = generate_image(
        api_key=api_key,
        prompt="A serene landscape with mountains and a lake at sunset, oil painting style",
        output_folder=output_folder,
        model_name=None,  # ✅ Auto-detect
        aspect_ratio="1:1",
        reference_images=None
    )
    
    if result:
        print(f"\n✅ TEST 1 THÀNH CÔNG!")
        print(f"   Ảnh đã lưu tại: {result}")
    else:
        print(f"\n❌ TEST 1 THẤT BẠI!")
    
    # Test 2: model_name là cũ (sẽ auto-detect model mới)
    print("\n" + "=" * 70)
    print("🚀 TEST 2: FALLBACK TỰ ĐỘNG KHI MODEL CŨ")
    print("=" * 70)
    
    result2 = generate_image(
        api_key=api_key,
        prompt="A beautiful sunset over the ocean",
        output_folder=output_folder,
        model_name="gemini-pro-vision",  # ❌ Model cũ
        aspect_ratio="1:1",
        reference_images=None
    )
    
    if result2:
        print(f"\n✅ TEST 2 THÀNH CÔNG!")
        print(f"   Ảnh đã lưu tại: {result2}")
    else:
        print(f"\n❌ TEST 2 THẤT BẠI!")


if __name__ == "__main__":
    test_generate_image()
