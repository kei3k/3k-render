"""
3K CapMaster Bridge (POC)
=========================
Tự động thay thế Audio / Video nền trong CapCut Template
sử dụng thư viện pyCapCut.

Cách dùng:
  1. python 3k_bridge.py                      → Menu tương tác (chọn template + nhạc)
  2. python 3k_bridge.py --template "Tên"     → Chỉ định 1 template
  3. python 3k_bridge.py --batch jobs.json    → Xử lý hàng loạt từ file JSON
"""

import os
import sys
import json
import glob
import argparse
from pathlib import Path
from datetime import datetime

try:
    import pycapcut as cc
    from pycapcut import trange, ShrinkMode, ExtendMode
except ImportError:
    print("[ERROR] Thư viện pycapcut chưa được cài đặt.")
    print("        Chạy: pip install pycapcut")
    sys.exit(1)

try:
    from three_k_bridge_core import ensure_draft_keys
except ImportError:
    ensure_draft_keys = None  # Fallback if core module is not available


# ═══════════════════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════════════════

# Đường dẫn thư mục CapCut Drafts (để None sẽ auto-detect)
CAPCUT_DRAFTS_DIR = None

# Tiền tố cho dự án output
OUTPUT_PREFIX = "3K_Output_"

# ═══════════════════════════════════════════════════════════════════


def auto_detect_drafts_dir():
    """Tự động tìm thư mục CapCut Drafts trên Windows."""
    candidates = []

    local_appdata = os.environ.get("LOCALAPPDATA", "")
    appdata = os.environ.get("APPDATA", "")
    userprofile = os.environ.get("USERPROFILE", "")

    if local_appdata:
        candidates.append(os.path.join(local_appdata, "CapCut", "User Data", "Projects", "com.lveditor.draft"))
        candidates.append(os.path.join(local_appdata, "CapCut Drafts"))

    if appdata:
        candidates.append(os.path.join(appdata, "CapCut", "User Data", "Projects", "com.lveditor.draft"))

    if userprofile:
        candidates.append(os.path.join(userprofile, "Documents", "CapCut Drafts"))
        candidates.append(os.path.join(userprofile, "CapCut Drafts"))

    for path in candidates:
        if os.path.isdir(path):
            return path

    return None


def list_available_templates(drafts_dir):
    """Liệt kê tất cả template (draft) có sẵn trong thư mục Drafts."""
    templates = []
    if not os.path.isdir(drafts_dir):
        return templates

    for item in sorted(os.listdir(drafts_dir)):
        draft_path = os.path.join(drafts_dir, item)
        # Mỗi draft là 1 folder chứa draft_content.json
        content_file = os.path.join(draft_path, "draft_content.json")
        if os.path.isdir(draft_path) and os.path.isfile(content_file):
            templates.append(item)

    return templates


def pick_audio_files():
    """Cho phép user nhập đường dẫn audio (hỗ trợ nhiều file, glob pattern)."""
    print("\n  Nhập đường dẫn file nhạc mới:")
    print("  Hỗ trợ: đường dẫn đơn, nhiều file cách nhau bởi ';', hoặc glob pattern (*.mp3)")
    print("  Ví dụ:  D:\\Music\\song1.mp3;D:\\Music\\song2.mp3")
    print("  Ví dụ:  D:\\Music\\*.mp3")

    raw = input("\n  Audio path: ").strip()
    if not raw:
        return []

    files = []
    for part in raw.split(";"):
        part = part.strip().strip('"').strip("'")
        if not part:
            continue
        # Check if it's a glob pattern
        if "*" in part or "?" in part:
            matched = glob.glob(part)
            files.extend(sorted(matched))
        elif os.path.isfile(part):
            files.append(part)
        elif os.path.isdir(part):
            # If it's a directory, find all audio files inside
            for ext in ("*.mp3", "*.wav", "*.flac", "*.m4a", "*.ogg", "*.aac"):
                files.extend(sorted(glob.glob(os.path.join(part, ext))))
        else:
            print(f"  ⚠️  Không tìm thấy: {part}")

    return files


def pick_video_file():
    """Cho phép user nhập đường dẫn video/ảnh nền (optional)."""
    print("\n  Nhập đường dẫn video/ảnh nền mới (Enter để bỏ qua):")
    raw = input("  Video path: ").strip().strip('"').strip("'")
    if not raw:
        return None
    if os.path.isfile(raw):
        return raw
    print(f"  ⚠️  Không tìm thấy: {raw}")
    return None


def interactive_select_templates(templates):
    """Menu chọn template(s) — hỗ trợ chọn nhiều cùng lúc."""
    print("\n  ╔══════════════════════════════════════╗")
    print("  ║     DANH SÁCH TEMPLATE CÓ SẴN       ║")
    print("  ╚══════════════════════════════════════╝")

    for i, name in enumerate(templates, 1):
        print(f"  [{i:2d}] {name}")

    print(f"\n  [A ] Chọn TẤT CẢ ({len(templates)} templates)")
    print()
    print("  Nhập số thứ tự (nhiều cái cách nhau bởi dấu phẩy, hoặc 'A' cho tất cả):")
    print("  Ví dụ: 1,3,5  hoặc  1-5  hoặc  A")

    raw = input("\n  Chọn template: ").strip()

    if raw.upper() == "A":
        return templates[:]

    selected = []
    for part in raw.split(","):
        part = part.strip()
        if "-" in part:
            # Range: 1-5
            try:
                start, end = part.split("-", 1)
                for idx in range(int(start), int(end) + 1):
                    if 1 <= idx <= len(templates):
                        selected.append(templates[idx - 1])
            except ValueError:
                print(f"  ⚠️  Không hiểu: {part}")
        else:
            try:
                idx = int(part)
                if 1 <= idx <= len(templates):
                    selected.append(templates[idx - 1])
                else:
                    print(f"  ⚠️  Số không hợp lệ: {idx}")
            except ValueError:
                print(f"  ⚠️  Không hiểu: {part}")

    return selected


# ═══════════════════════════════════════════════════════════════════
#  CORE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════

def load_template(draft_folder, template_name, output_name):
    """Tạo bản sao từ template draft để chỉnh sửa."""
    print(f"  [LOAD] Template: '{template_name}' → '{output_name}'")
    script = draft_folder.duplicate_as_template(template_name, output_name)
    print(f"         ✓ Loaded!")
    return script


def replace_audio(script, new_audio_path):
    """Thay thế audio track đầu tiên. ExtendMode.push_tail co giãn timeline."""
    print(f"  [AUDIO] {os.path.basename(new_audio_path)}")
    new_audio = cc.AudioMaterial(new_audio_path)

    audio_track = script.get_imported_track(cc.TrackType.audio, index=0)
    script.replace_material_by_seg(
        audio_track, 0, new_audio,
        source_timerange=None,
        handle_shrink=ShrinkMode.cut_tail,
        handle_extend=ExtendMode.push_tail
    )
    print(f"          ✓ Audio replaced, timeline auto-adjusted!")


def replace_background(script, new_video_path):
    """Thay thế video/ảnh nền, giữ nguyên effects/filters."""
    print(f"  [VIDEO] {os.path.basename(new_video_path)}")
    new_material = cc.VideoMaterial(new_video_path)

    video_track = script.get_imported_track(cc.TrackType.video, index=0)
    script.replace_material_by_seg(
        video_track, 0, new_material,
        source_timerange=None,
        handle_shrink=ShrinkMode.cut_tail,
        handle_extend=ExtendMode.push_tail
    )
    print(f"          ✓ Background replaced, effects preserved!")


def process_job(draft_folder, template_name, audio_path, video_path=None, job_num=None, total=None):
    """Xử lý 1 job: load template → replace audio → replace video → save."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    audio_name = Path(audio_path).stem
    output_name = f"{OUTPUT_PREFIX}{template_name}_{audio_name}_{timestamp}"

    progress = f"[{job_num}/{total}]" if job_num else ""
    print(f"\n{'─' * 60}")
    print(f"  {progress} Processing...")
    print(f"  Template : {template_name}")
    print(f"  Audio    : {os.path.basename(audio_path)}")
    if video_path:
        print(f"  Video    : {os.path.basename(video_path)}")
    print(f"  Output   : {output_name}")
    print()

    try:
        # Ensure required keys exist before pyCapCut loads the template
        if ensure_draft_keys is not None:
            ensure_draft_keys(draft_folder.folder_path, template_name)
        script = load_template(draft_folder, template_name, output_name)
        replace_audio(script, audio_path)

        if video_path:
            replace_background(script, video_path)

        script.save()
        print(f"  [SAVE] ✓ Draft saved!")
        return output_name, True
    except Exception as e:
        print(f"  [ERROR] ✗ {e}")
        return output_name, False


# ═══════════════════════════════════════════════════════════════════
#  MODES
# ═══════════════════════════════════════════════════════════════════

def mode_interactive(drafts_dir):
    """Chế độ tương tác: hiển thị menu chọn template và nhạc."""
    templates = list_available_templates(drafts_dir)
    if not templates:
        print(f"\n[ERROR] Không tìm thấy template nào trong: {drafts_dir}")
        print("        Hãy tạo ít nhất 1 project trong CapCut 5.9 trước!")
        sys.exit(1)

    # Chọn templates
    selected_templates = interactive_select_templates(templates)
    if not selected_templates:
        print("\n  Không có template nào được chọn. Thoát.")
        return

    print(f"\n  ✓ Đã chọn {len(selected_templates)} template(s): {', '.join(selected_templates)}")

    # Chọn audio
    audio_files = pick_audio_files()
    if not audio_files:
        print("\n  Không có file audio nào. Thoát.")
        return

    print(f"  ✓ Đã chọn {len(audio_files)} audio file(s)")

    # Chọn video (optional)
    video_path = pick_video_file()

    # Tính tổng số jobs
    total_jobs = len(selected_templates) * len(audio_files)
    print(f"\n{'═' * 60}")
    print(f"  SẼ TẠO {total_jobs} DRAFT(S)")
    print(f"  {len(selected_templates)} template(s) × {len(audio_files)} audio(s)")
    print(f"{'═' * 60}")

    confirm = input("\n  Bắt đầu? (Enter = Yes / N = No): ").strip().upper()
    if confirm == "N":
        print("  Đã huỷ.")
        return

    # Xử lý
    draft_folder = cc.DraftFolder(drafts_dir)
    results = []
    job_num = 0

    for template in selected_templates:
        for audio in audio_files:
            job_num += 1
            name, success = process_job(
                draft_folder, template, audio, video_path,
                job_num=job_num, total=total_jobs
            )
            results.append((name, success))

    # Summary
    print_summary(results, drafts_dir)


def mode_cli(drafts_dir, args):
    """Chế độ CLI: chỉ định template & audio qua command-line args."""
    draft_folder = cc.DraftFolder(drafts_dir)

    templates = [t.strip() for t in args.template.split(";")]
    audio_files = []
    for part in args.audio.split(";"):
        part = part.strip().strip('"').strip("'")
        if "*" in part or "?" in part:
            audio_files.extend(sorted(glob.glob(part)))
        elif os.path.isfile(part):
            audio_files.append(part)

    if not audio_files:
        print(f"[ERROR] Không tìm thấy audio file: {args.audio}")
        sys.exit(1)

    video_path = args.video if args.video and os.path.isfile(args.video) else None

    total_jobs = len(templates) * len(audio_files)
    results = []
    job_num = 0

    for template in templates:
        for audio in audio_files:
            job_num += 1
            name, success = process_job(
                draft_folder, template, audio, video_path,
                job_num=job_num, total=total_jobs
            )
            results.append((name, success))

    print_summary(results, drafts_dir)


def mode_batch(drafts_dir, batch_file):
    """
    Chế độ batch: đọc file JSON chứa danh sách jobs.

    Format jobs.json:
    [
        {
            "template": "Template A",
            "audio": "D:\\Music\\song1.mp3",
            "video": "D:\\Videos\\bg1.mp4"   (optional)
        },
        {
            "template": "Template B",
            "audio": "D:\\Music\\song2.mp3"
        }
    ]
    """
    if not os.path.isfile(batch_file):
        print(f"[ERROR] Batch file không tồn tại: {batch_file}")
        sys.exit(1)

    with open(batch_file, "r", encoding="utf-8") as f:
        jobs = json.load(f)

    if not isinstance(jobs, list) or len(jobs) == 0:
        print("[ERROR] Batch file phải chứa 1 array JSON với ít nhất 1 job.")
        sys.exit(1)

    print(f"\n  Loaded {len(jobs)} job(s) từ {batch_file}")

    draft_folder = cc.DraftFolder(drafts_dir)
    results = []

    for i, job in enumerate(jobs, 1):
        template = job.get("template")
        audio = job.get("audio")
        video = job.get("video")

        if not template or not audio:
            print(f"  [SKIP] Job {i}: thiếu 'template' hoặc 'audio'")
            continue

        if not os.path.isfile(audio):
            print(f"  [SKIP] Job {i}: audio không tồn tại: {audio}")
            continue

        if video and not os.path.isfile(video):
            print(f"  [WARN] Job {i}: video không tồn tại: {video}, bỏ qua video")
            video = None

        name, success = process_job(
            draft_folder, template, audio, video,
            job_num=i, total=len(jobs)
        )
        results.append((name, success))

    print_summary(results, drafts_dir)


def print_summary(results, drafts_dir):
    """In tổng kết."""
    success = sum(1 for _, s in results if s)
    failed = len(results) - success

    print(f"\n{'═' * 60}")
    print(f"  ✅ HOÀN TẤT: {success}/{len(results)} draft(s) thành công")
    if failed:
        print(f"  ❌ Lỗi: {failed} draft(s)")
    print(f"  📁 Vị trí: {drafts_dir}")
    print()
    print("  Tiếp theo:")
    print("  1. Mở CapCut 5.9")
    print("  2. Tìm draft(s) mới '3K_Output_...' (có thể cần refresh)")
    print("  3. Kiểm tra audio, video, effects")
    print("  4. Export video nếu OK!")
    print(f"{'═' * 60}")

    if failed:
        print("\n  Các draft bị lỗi:")
        for name, s in results:
            if not s:
                print(f"    ✗ {name}")


# ═══════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="3K CapMaster Bridge — CapCut Template Automation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python 3k_bridge.py                                          # Menu tương tác
  python 3k_bridge.py -t "Template A" -a "D:\\Music\\song.mp3"   # 1 template + 1 audio
  python 3k_bridge.py -t "A;B;C" -a "D:\\Music\\*.mp3"          # 3 templates × N audios
  python 3k_bridge.py --batch jobs.json                        # Batch từ JSON file
  python 3k_bridge.py --drafts "D:\\CapCut Drafts"              # Chỉ định Drafts folder
        """
    )
    parser.add_argument("-t", "--template", help="Tên template(s), nhiều cái cách nhau bởi ';'")
    parser.add_argument("-a", "--audio", help="Đường dẫn audio file(s), hỗ trợ ';' và glob *.mp3")
    parser.add_argument("-v", "--video", help="Đường dẫn video/ảnh nền mới (optional)")
    parser.add_argument("--batch", help="Đường dẫn file JSON chứa danh sách jobs")
    parser.add_argument("--drafts", help="Đường dẫn thư mục CapCut Drafts (thay cho auto-detect)")

    args = parser.parse_args()

    # Banner
    print("═" * 60)
    print("  🎬 3K CapMaster Bridge (POC)")
    print("  Powered by pyCapCut")
    print("═" * 60)

    # Detect drafts dir
    drafts_dir = args.drafts or CAPCUT_DRAFTS_DIR
    if drafts_dir is None:
        print("\n  Auto-detecting CapCut Drafts directory...")
        drafts_dir = auto_detect_drafts_dir()
        if drafts_dir is None:
            print("  [ERROR] Không tìm thấy thư mục CapCut Drafts!")
            print("          Dùng: python 3k_bridge.py --drafts \"<path>\"")
            print("          Hoặc kiểm tra CapCut → Settings → Draft Location")
            sys.exit(1)
    print(f"  📁 Drafts: {drafts_dir}")

    if not os.path.isdir(drafts_dir):
        print(f"  [ERROR] Thư mục không tồn tại: {drafts_dir}")
        sys.exit(1)

    # Choose mode
    if args.batch:
        mode_batch(drafts_dir, args.batch)
    elif args.template and args.audio:
        mode_cli(drafts_dir, args)
    else:
        mode_interactive(drafts_dir)


if __name__ == "__main__":
    main()
