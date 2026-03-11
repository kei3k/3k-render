"""
3K CapMaster Bridge  -  Core Module (importable)
===============================================
Các hàm core có thể import từ worker hoặc CLI.
"""

import os
import json
import shutil
import tempfile
import traceback
from pathlib import Path
from datetime import datetime

import pycapcut as cc
from pycapcut import ShrinkMode, ExtendMode
from pycapcut import util as _cc_util

# --- Monkey-patch: fix Python 3.14 lazy annotations (PEP 649) ---
# pyCapCut's assign_attr_with_json uses raw cls.__annotations__ which
# doesn't resolve lazy annotations in Python 3.14+. This patch uses
# typing.get_type_hints() instead, and falls back gracefully.
import typing as _typing

def _patched_assign_attr_with_json(obj, attrs, json_data):
    """Patched version that handles Python 3.14 lazy annotations."""
    type_hints = {}
    try:
        type_hints = _typing.get_type_hints(obj.__class__)
    except Exception:
        # Fallback: merge __annotations__ from MRO
        for cls in obj.__class__.__mro__:
            if '__annotations__' in cls.__dict__:
                ann = cls.__dict__['__annotations__']
                if callable(ann):
                    try:
                        ann = ann()
                    except Exception:
                        ann = {}
                type_hints.update(ann)

    for attr in attrs:
        if attr in type_hints:
            hint = type_hints[attr]
            if hasattr(hint, 'import_json'):
                obj.__setattr__(attr, hint.import_json(json_data[attr]))
            else:
                obj.__setattr__(attr, hint(json_data[attr]))
        else:
            # No type hint  -  assign raw value
            obj.__setattr__(attr, json_data[attr])

_cc_util.assign_attr_with_json = _patched_assign_attr_with_json
# --- End monkey-patch ---

OUTPUT_PREFIX = "3K_Output_"

# Default values for keys that pyCapCut requires but some templates lack
_REQUIRED_DEFAULTS = {
    "fps": 30,
    "duration": 0,
    "canvas_config": {"width": 1080, "height": 1920, "ratio": "original"},
}


def ensure_draft_keys(drafts_dir, template_name):
    """Patch draft_content.json with required keys if missing.

    Some CapCut templates (especially those created by newer versions)
    omit top-level keys like 'fps', 'duration', and 'canvas_config'
    that the pyCapCut library expects.

    Uses string-level manipulation instead of full JSON parsing to
    avoid performance issues with large draft files.

    Returns True if the file was patched, False if no changes needed.
    """
    json_path = os.path.join(drafts_dir, template_name, "draft_content.json")
    if not os.path.isfile(json_path):
        return False

    with open(json_path, "r", encoding="utf-8") as f:
        raw = f.read()

    has_fps = '"fps"' in raw
    print(f"  [DEBUG] ensure_draft_keys: file size={len(raw)}, has_fps={has_fps}")

    # Quick check: if "fps" already exists as a key, skip
    if '"fps"' in raw:
        return False

    # Build snippet of missing keys to inject
    patches = {}
    for key, default in _REQUIRED_DEFAULTS.items():
        # Check if the key exists anywhere in the raw JSON
        if f'"{key}"' not in raw:
            patches[key] = default

    if not patches:
        return False

    # Build JSON fragment to inject right after the opening '{'
    import json as _json
    fragment_parts = []
    for k, v in patches.items():
        fragment_parts.append(f'"{k}": {_json.dumps(v)}')
    fragment = ", ".join(fragment_parts) + ", "

    # Find the first '{' and inject after it
    brace_pos = raw.find("{")
    if brace_pos == -1:
        return False

    patched_raw = raw[:brace_pos + 1] + fragment + raw[brace_pos + 1:]

    with open(json_path, "w", encoding="utf-8") as f:
        f.write(patched_raw)

    print(f"  [PATCH] Added missing keys ({', '.join(patches.keys())}) to '{template_name}/draft_content.json'")
    return True


def auto_detect_drafts_dir():
    """Tự động tìm thư mục CapCut Drafts trên Windows."""
    candidates = [
        r"D:\CAPCUT\CapCut Drafts",  # Custom install location
    ]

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
    """Liệt kê tất cả template (draft) có sẵn."""
    templates = []
    if not drafts_dir or not os.path.isdir(drafts_dir):
        return templates

    for item in sorted(os.listdir(drafts_dir)):
        draft_path = os.path.join(drafts_dir, item)
        content_file = os.path.join(draft_path, "draft_content.json")
        if os.path.isdir(draft_path) and os.path.isfile(content_file):
            templates.append(item)

    return templates


# --- Whisper Lyrics ----------------------------------------

_whisper_model = None  # Lazy-loaded singleton


def _get_whisper_model(model_size="base"):
    """Lazy-load faster-whisper model (singleton to avoid reloading)."""
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        print(f"  [WHISPER] Loading model '{model_size}'...")
        _whisper_model = WhisperModel(model_size, device="cpu", compute_type="int8")
        print(f"  [WHISPER] Model loaded!")
    return _whisper_model


def _whisper_to_lines(audio_path, model_size="base"):
    """Use Whisper with word-level timestamps to create synced lyrics groups.

    Groups words into ~2.5s segments matching template layout while
    syncing to actual singing timing.
    """
    import re

    model = _get_whisper_model(model_size)
    print(f"  [WHISPER] Transcribing: {os.path.basename(audio_path)}")
    segments, info = model.transcribe(audio_path, beam_size=5, word_timestamps=True)
    print(f"  [WHISPER] Detected language: {info.language} (prob={info.language_probability:.2f})")

    # Collect all words with timestamps
    all_words = []
    for seg in segments:
        if seg.words:
            for word in seg.words:
                text = word.word.strip()
                if text:
                    all_words.append((text, word.start, word.end))

    if not all_words:
        print(f"  [WHISPER] [WARN] No words detected")
        return []

    # Group words into ~2.5s segments (matching template layout)
    TARGET_DUR = 2.5   # target seconds per group
    MAX_DUR = 5.0      # cap duration (avoid long gaps)
    MIN_WORDS = 2
    MAX_WORDS = 8

    groups = []
    cur_words = []
    cur_start = None

    for text, start, end in all_words:
        if cur_start is None:
            cur_start = start
        cur_words.append(text)

        duration = end - cur_start
        if (duration >= TARGET_DUR and len(cur_words) >= MIN_WORDS) or len(cur_words) >= MAX_WORDS:
            # Cap duration
            actual_dur = min(duration, MAX_DUR)
            start_us = int(cur_start * 1_000_000)
            end_us = int((cur_start + actual_dur) * 1_000_000)
            groups.append((" ".join(cur_words), start_us, end_us))
            cur_words = []
            cur_start = None

    # Last group
    if cur_words and cur_start is not None:
        duration = min(all_words[-1][2] - cur_start, MAX_DUR)
        start_us = int(cur_start * 1_000_000)
        end_us = int((cur_start + duration) * 1_000_000)
        groups.append((" ".join(cur_words), start_us, end_us))

    print(f"  [WHISPER] [OK] {len(groups)} lyrics lines extracted")
    return groups


def _load_lyrics_file(lyrics_path):
    """Load lyrics from a TXT or SRT file.
    Returns list of (text, start_us, end_us) tuples.
    For TXT files (no timing), timestamps are None.
    """
    ext = os.path.splitext(lyrics_path)[1].lower()

    with open(lyrics_path, "r", encoding="utf-8") as f:
        content = f.read()

    if ext == ".srt":
        import re
        results = []
        for block in content.strip().split("\n\n"):
            block_lines = block.strip().split("\n")
            if len(block_lines) >= 3:
                text = " ".join(block_lines[2:]).strip()
                if not text:
                    continue
                # Parse timestamp: 00:00:30,000 --> 00:00:43,000
                ts_match = re.match(
                    r'(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})',
                    block_lines[1].strip()
                )
                if ts_match:
                    g = [int(x) for x in ts_match.groups()]
                    start_us = ((g[0]*3600 + g[1]*60 + g[2]) * 1000 + g[3]) * 1000
                    end_us = ((g[4]*3600 + g[5]*60 + g[6]) * 1000 + g[7]) * 1000
                    results.append((text, start_us, end_us))
                else:
                    results.append((text, None, None))
        print(f"  [LYRICS] Loaded {len(results)} lines from SRT: {os.path.basename(lyrics_path)}")
        return results
    else:
        # Plain text: no timing info
        lines = [line.strip() for line in content.strip().split("\n") if line.strip()]
        results = [(line, None, None) for line in lines]
        print(f"  [LYRICS] Loaded {len(results)} lines from TXT: {os.path.basename(lyrics_path)}")
        return results


def _correct_lyrics_with_gemini(whisper_lines, song_name, api_key):
    """Cross-reference Whisper output with original lyrics found by Gemini.

    Args:
        whisper_lines: list of (text, start_us, end_us) from Whisper
        song_name: song name extracted from audio filename
        api_key: Gemini API key

    Returns:
        Corrected list of (text, start_us, end_us) tuples (same timing, fixed text)
    """
    from google import genai

    client = genai.Client(api_key=api_key)

    # Build Whisper text for comparison
    whisper_text = "\n".join(f"{i+1}. {line[0]}" for i, line in enumerate(whisper_lines))

    prompt = f"""You are a lyrics correction assistant.

TASK:
1. Find the original lyrics for the song: "lyrics {song_name}"
2. Compare with the Whisper transcription below and fix any misheard words.
3. This is a REMIX/COVER so the timing and phrasing may differ — only fix obviously wrong words.
4. Keep the same number of lines and similar line lengths.

WHISPER OUTPUT:
{whisper_text}

RULES:
- Return ONLY the corrected lyrics, one line per number (same format as input)
- Keep the numbering: 1. ..., 2. ..., 3. ...
- If a line seems correct, keep it as-is
- Do NOT add or remove lines
- Do NOT add any explanation
"""

    print(f"  [GEMINI] Searching original lyrics for: {song_name}")

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )
        corrected_text = response.text.strip()
    except Exception as e:
        print(f"  [GEMINI] [WARN] API call failed: {e}")
        return whisper_lines

    # Parse corrected lines
    corrected = []
    for line in corrected_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        # Remove numbering: "1. text" -> "text"
        import re
        match = re.match(r'^\d+\.\s*(.+)$', line)
        if match:
            corrected.append(match.group(1).strip())

    if len(corrected) != len(whisper_lines):
        print(f"  [GEMINI] [WARN] Line count mismatch: Whisper={len(whisper_lines)}, Gemini={len(corrected)}")
        # Try to use as many as possible
        if len(corrected) < len(whisper_lines):
            # Pad with original
            corrected.extend([w[0] for w in whisper_lines[len(corrected):]])
        else:
            corrected = corrected[:len(whisper_lines)]

    # Re-combine with original timing
    result = []
    fixes = 0
    for i, (orig_text, start_us, end_us) in enumerate(whisper_lines):
        new_text = corrected[i] if i < len(corrected) else orig_text
        if new_text != orig_text:
            fixes += 1
        result.append((new_text, start_us, end_us))

    print(f"  [GEMINI] [OK] Corrected {fixes}/{len(whisper_lines)} lines")
    return result



def replace_lyrics_in_json(draft_json_path, lyrics_data):
    """Replace lyrics by directly modifying the saved draft_content.json.

    CapCut text material chain:
      segment.material_id -> text_templates[].id
      text_templates[].text_info_resources[0].text_material_id -> texts[].id
      texts[].content -> {"text": "...", "styles": [...]}

    Args:
        draft_json_path: path to draft_content.json
        lyrics_data: list of (text, start_us, end_us) tuples
    """
    with open(draft_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Find text track
    text_track = None
    for t in data.get("tracks", []):
        if t.get("type") == "text":
            text_track = t
            break

    if text_track is None:
        print(f"  [LYRICS] [WARN] No text track in saved draft")
        return

    segments = text_track.get("segments", [])
    text_templates = data.get("materials", {}).get("text_templates", [])
    texts = data.get("materials", {}).get("texts", [])
    num_segments = len(segments)
    num_lines = len(lyrics_data)

    # Build lookups
    tt_by_id = {m["id"]: m for m in text_templates}
    tx_by_id = {m["id"]: m for m in texts}

    print(f"  [LYRICS] Draft: {num_segments} segs, {len(text_templates)} templates, {len(texts)} texts, {num_lines} lyrics")

    replaced = 0

    for i in range(num_segments):
        seg = segments[i]
        mat_id = seg.get("material_id", "")

        # Step 1: segment -> text_template
        tt = tt_by_id.get(mat_id)
        if tt is None:
            continue

        # Step 2: text_template -> text material ID
        tir = tt.get("text_info_resources", [])
        if not tir:
            continue
        text_mat_id = tir[0].get("text_material_id", "")
        if not text_mat_id:
            continue

        # Step 3: text material ID -> texts[] content
        tx = tx_by_id.get(text_mat_id)
        if tx is None:
            continue

        if i < num_lines:
            # Replace with lyrics text + sync timing
            new_text, start_us, end_us = lyrics_data[i]
            new_text = new_text.strip()
            if not new_text:
                continue

            try:
                content = json.loads(tx["content"])
                content["text"] = new_text

                new_len = len(new_text)
                for style in content.get("styles", []):
                    style["range"] = [0, new_len]

                tx["content"] = json.dumps(content, ensure_ascii=False)
                tx["recognize_text"] = new_text
                replaced += 1
            except Exception as e:
                print(f"  [LYRICS] [WARN] Seg {i}: {e}")
                continue

            # Adjust timing from Whisper
            if start_us is not None and end_us is not None:
                ttr = seg.get("target_timerange", {})
                ttr["start"] = start_us
                ttr["duration"] = end_us - start_us
                seg["target_timerange"] = ttr
        else:
            # Clear extra segments with space
            try:
                content = json.loads(tx["content"])
                content["text"] = " "
                for style in content.get("styles", []):
                    style["range"] = [0, 1]
                tx["content"] = json.dumps(content, ensure_ascii=False)
                tx["recognize_text"] = " "
            except Exception:
                pass

    # Save modified JSON
    with open(draft_json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    print(f"  [LYRICS] [OK] Replaced {replaced}/{num_segments} segs (template timing preserved)")



# --- Main Process -----------------------------------------

def process_job(draft_folder, template_name, audio_path, video_path=None,
                auto_lyrics=False, lyrics_file=None, lyrics_correction=False,
                gemini_api_key=None, job_num=None, total=None):
    """
    Xử lý 1 job: load template -> replace audio -> replace video -> replace lyrics -> save.

    Args:
        auto_lyrics: If True, use Whisper to auto-transcribe lyrics
        lyrics_file: Path to custom TXT/SRT file (overrides auto_lyrics)
        lyrics_correction: If True, use Gemini to correct Whisper output
        gemini_api_key: Gemini API key for lyrics correction

    Returns:
        (output_name, success): Tuple
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    audio_name = Path(audio_path).stem
    output_name = f"{OUTPUT_PREFIX}{template_name}_{audio_name}_{timestamp}"

    progress = f"[{job_num}/{total}]" if job_num else ""
    print(f"\n{'-' * 60}")
    print(f"  {progress} Processing...")
    print(f"  Template : {template_name}")
    print(f"  Audio    : {os.path.basename(audio_path)}")
    if video_path:
        print(f"  Video    : {os.path.basename(video_path)}")
    print(f"  Output   : {output_name}")
    print()

    try:
        # Patch the original template first
        ensure_draft_keys(draft_folder.folder_path, template_name)

        # Duplicate template
        src = os.path.join(draft_folder.folder_path, template_name)
        dst = os.path.join(draft_folder.folder_path, output_name)
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst)

        ensure_draft_keys(draft_folder.folder_path, output_name)

        # Load template
        print(f"  [LOAD] Template: '{template_name}' -> '{output_name}'")
        script = draft_folder.load_template(output_name)
        print(f"         [OK] Loaded!")

        # Replace audio
        print(f"  [AUDIO] {os.path.basename(audio_path)}")
        new_audio = cc.AudioMaterial(audio_path)
        audio_track = script.get_imported_track(cc.TrackType.audio, index=0)
        script.replace_material_by_seg(
            audio_track, 0, new_audio,
            source_timerange=None,
            handle_shrink=ShrinkMode.cut_tail,
            handle_extend=ExtendMode.push_tail
        )
        print(f"          [OK] Audio replaced, timeline auto-adjusted!")

        # Replace video (if provided)
        if video_path:
            if os.path.isdir(video_path):
                video_files = sorted(
                    [os.path.join(video_path, f) for f in os.listdir(video_path)
                     if f.lower().endswith(('.mp4', '.mov', '.avi', '.mkv'))]
                )
                if not video_files:
                    raise FileNotFoundError(f"No video files found in: {video_path}")
                print(f"  [VIDEO] Folder: {os.path.basename(video_path)} ({len(video_files)} clips)")
            else:
                video_files = [video_path]
                print(f"  [VIDEO] {os.path.basename(video_path)}")

            video_track = script.get_imported_track(cc.TrackType.video, index=0)
            num_segments = len(video_track.segments)
            print(f"          Template has {num_segments} video segment(s)")

            for seg_idx in range(num_segments):
                file_idx = min(seg_idx, len(video_files) - 1)
                clip_path = video_files[file_idx]
                new_material = cc.VideoMaterial(clip_path)
                script.replace_material_by_seg(
                    video_track, seg_idx, new_material,
                    source_timerange=None,
                    handle_shrink=ShrinkMode.cut_tail,
                    handle_extend=ExtendMode.push_tail
                )
                print(f"          [OK] Seg {seg_idx + 1}/{num_segments} <- {os.path.basename(clip_path)}")

            print(f"          [OK] All {num_segments} video segment(s) replaced!")

            # Trim video to match audio duration
            audio_duration = new_audio.duration
            audio_secs = audio_duration / 1_000_000
            print(f"  [TRIM] Audio duration: {audio_secs:.1f}s ({audio_duration}us)")

            trimmed = 0
            kept = 0
            for seg_idx in range(len(video_track.segments) - 1, -1, -1):
                seg = video_track.segments[seg_idx]
                seg_start = seg.target_timerange.start
                if seg_start >= audio_duration:
                    video_track.segments.pop(seg_idx)
                    trimmed += 1
                else:
                    kept += 1

            if trimmed > 0:
                print(f"  [TRIM] Removed {trimmed} video segment(s) beyond audio, kept {kept}")

            if "tracks" in script.content:
                for t in script.content["tracks"]:
                    if t.get("type") == "video":
                        orig_segs = t.get("segments", [])
                        t["segments"] = [
                            s for s in orig_segs
                            if s.get("target_timerange", {}).get("start", 0) < audio_duration
                        ]

            print(f"  [TRIM] [OK] Video trimmed to match audio duration")

        # Save (pyCapCut part done - audio/video replaced)
        script.save()
        print(f"  [SAVE] [OK] Draft saved!")

        # Post-save: Replace lyrics directly in JSON
        draft_json = os.path.join(dst, "draft_content.json")
        lyrics_data = None

        if lyrics_file:
            try:
                print(f"  [LYRICS] Using custom file: {os.path.basename(lyrics_file)}")
                lyrics_data = _load_lyrics_file(lyrics_file)
            except Exception as e:
                print(f"  [LYRICS] [WARN] Custom lyrics failed: {e}")
                traceback.print_exc()
        elif auto_lyrics:
            try:
                print(f"  [LYRICS] Auto-lyrics enabled  -  transcribing...")
                lyrics_data = _whisper_to_lines(audio_path)
                if not lyrics_data:
                    print(f"  [LYRICS] [WARN] Whisper produced no text  -  lyrics unchanged")
                    lyrics_data = None
                elif lyrics_correction and gemini_api_key:
                    # Cross-reference with original lyrics via Gemini
                    song_name = Path(audio_path).stem
                    try:
                        lyrics_data = _correct_lyrics_with_gemini(
                            lyrics_data, song_name, gemini_api_key
                        )
                    except Exception as e:
                        print(f"  [LYRICS] [WARN] Gemini correction failed: {e}")
            except Exception as e:
                print(f"  [LYRICS] [WARN] Auto-lyrics failed: {e}")
                traceback.print_exc()

        if lyrics_data:
            try:
                replace_lyrics_in_json(draft_json, lyrics_data)
            except Exception as e:
                print(f"  [LYRICS] [WARN] Lyrics replacement failed: {e}")
                traceback.print_exc()

        # Post-save: Trim text segments beyond audio duration
        if video_path and audio_duration:
            try:
                with open(draft_json, "r", encoding="utf-8") as f:
                    data = json.load(f)
                trimmed_text = 0
                for t in data.get("tracks", []):
                    if t.get("type") == "text":
                        orig = len(t.get("segments", []))
                        t["segments"] = [
                            s for s in t.get("segments", [])
                            if s.get("target_timerange", {}).get("start", 0) < audio_duration
                        ]
                        trimmed_text = orig - len(t["segments"])
                if trimmed_text > 0:
                    # Also remove orphan text materials
                    used_ids = set()
                    for t in data.get("tracks", []):
                        if t.get("type") == "text":
                            for s in t.get("segments", []):
                                used_ids.add(s.get("material_id", ""))
                    data["materials"]["text_templates"] = [
                        m for m in data.get("materials", {}).get("text_templates", [])
                        if m["id"] in used_ids
                    ]
                    with open(draft_json, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False)
                    print(f"  [TRIM] Removed {trimmed_text} text segment(s) beyond audio")
            except Exception as e:
                print(f"  [TRIM] [WARN] Text trim failed: {e}")

        return output_name, True
    except Exception as e:
        print(f"  [ERROR] [FAIL] {e}")
        traceback.print_exc()
        return output_name, False


