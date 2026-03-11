import pandas as pd
import os

# 1. Mẫu cho Batch Tạo Mới (Gen ảnh -> Làm video)
df_new = pd.DataFrame([
    ["Mô tả ảnh con mèo cute", "Con mèo đang nhảy múa"],
    ["Phong cảnh thiên nhiên hùng vĩ", "Mây trôi và nước chảy"]
], columns=["Image Prompt", "Video Prompt"])

# 2. Mẫu cho Mapping File (Ảnh có sẵn -> Làm video)
df_map = pd.DataFrame([
    ["image_01.png", "Làm cho nó chuyển động"],
    ["image_02.jpg", "Zoom in vào nhân vật"]
], columns=["File Name", "Video Prompt"])

try:
    with pd.ExcelWriter("Mau_Input_Prompts.xlsx") as writer:
        df_new.to_excel(writer, sheet_name="Tao_Moi_Batch", index=False)
        df_map.to_excel(writer, sheet_name="Map_File_Co_San", index=False)
    print("✅ Đã tạo file 'Mau_Input_Prompts.xlsx'")
except Exception as e:
    print(f"❌ Lỗi: {e}")
