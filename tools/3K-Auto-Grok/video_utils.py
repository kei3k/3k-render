import os
import sys
import shutil
import zipfile
import requests
import subprocess
import glob
from moviepy.editor import VideoFileClip, ImageSequenceClip

# Config
REAL_ESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip"
TOOL_DIR = "RealESRGAN"
EXE_NAME = "realesrgan-ncnn-vulkan.exe"

def download_and_setup_tool():
    """Download and extract Real-ESRGAN if not exists"""
    tool_path = os.path.join(os.getcwd(), TOOL_DIR, EXE_NAME)
    if os.path.exists(tool_path):
        return tool_path

    print(f"📥 Downloading Real-ESRGAN from {REAL_ESRGAN_URL}...")
    try:
        if not os.path.exists(TOOL_DIR): os.makedirs(TOOL_DIR)
        
        zip_path = os.path.join(TOOL_DIR, "tool.zip")
        response = requests.get(REAL_ESRGAN_URL, stream=True)
        with open(zip_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
                
        print("📦 Extracting tool...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(TOOL_DIR)
            
        # Cleanup
        os.remove(zip_path)
        
        # Move executable to root of TOOL_DIR if nested
        # The zip usually contains a folder, we need to find the exe
        for root, dirs, files in os.walk(TOOL_DIR):
            if EXE_NAME in files:
                return os.path.join(root, EXE_NAME)
                
        return tool_path
    except Exception as e:
        print(f"❌ Error setup tool: {e}")
        return None

def upscale_video(input_path, output_path, scale=2, model_name="realesrgan-x4plus"):
    """
    Upscale video using Real-ESRGAN CLI.
    1. Extract frames (ffmpeg/moviepy)
    2. Upscale frames (realesrgan exe)
    3. Merge frames (ffmpeg/moviepy)
    """
    exe_path = download_and_setup_tool()
    if not exe_path or not os.path.exists(exe_path):
        print("❌ Real-ESRGAN executable not found.")
        return False
        
    import uuid
    unique_id = str(uuid.uuid4())[:8]
    temp_in = f"temp_frames_in_{unique_id}"
    temp_out = f"temp_frames_out_{unique_id}"
    
    # Create dirs
    os.makedirs(temp_in, exist_ok=True)
    os.makedirs(temp_out, exist_ok=True)
    
    try:
        print(f"🎞️ Extracting frames from {os.path.basename(input_path)}...")
        clip = VideoFileClip(input_path)
        fps = clip.fps
        # Save frames as png
        clip.write_images_sequence(os.path.join(temp_in, "frame_%05d.png"), fps=fps, logger=None)
        audio = clip.audio
        clip.close()
        
        print(f"🚀 Upscaling frames ({scale}x)... This uses GPU/CPU.")
        # Command: realesrgan-ncnn-vulkan.exe -i input_dir -o output_dir -n model -s scale
        cmd = [
            exe_path,
            "-i", temp_in,
            "-o", temp_out,
            "-n", model_name,
            "-s", str(scale),
            "-f", "png"
        ]
        
        # Open subprocess without window (CREATE_NO_WINDOW)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, startupinfo=startupinfo)
        stdout, stderr = process.communicate()
        
        if process.returncode != 0:
            print(f"❌ Real-ESRGAN Error: {stderr.decode()}")
            raise Exception("Upscale failed")
            
        print("🎬 Re-encoding video...")
        # Check if frames exist
        upscaled_frames = sorted(glob.glob(os.path.join(temp_out, "*.png")))
        if not upscaled_frames:
            raise Exception("No upscaled frames found.")
            
        # Create new clip
        new_clip = ImageSequenceClip(upscaled_frames, fps=fps)
        if audio:
            new_clip = new_clip.set_audio(audio)
            
        new_clip.write_videofile(
            output_path,
            fps=fps,
            codec='libx264',
            audio_codec='aac',
            bitrate="20000k", # Very High Bitrate for 4K
            preset='medium',
            threads=4,
            logger=None
        )
        
        new_clip.close()
        print(f"✅ Upscale done: {output_path}")
        return True
        
    except Exception as e:
        print(f"❌ Error during upscale processing: {e}")
        return False
    finally:
        # Cleanup
        if os.path.exists(temp_in): shutil.rmtree(temp_in)
        if os.path.exists(temp_out): shutil.rmtree(temp_out)
