"""
Channel Scanner — Quét video kênh/video YouTube + AI đề xuất title/description + tạo thumbnail.
Approach hybrid:
  1. YouTube RSS feed (nhanh, không bị block)
  2. Fallback: fetch YouTube HTML → parse ytInitialData (no browser needed)
  3. Gemini AI phân tích pattern naming + Imagen tạo thumbnail.
"""
import base64
import json
import logging
import os
import re
import time
import requests
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)

# Socket timeout toàn cục — để tránh hang vô thời hạn
import socket
socket.setdefaulttimeout(15)

# Session riêng cho scanner — tránh bị YouTube block
_session = requests.Session()
_session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
})


def _safe_get(url: str, timeout: int = 10, **kwargs) -> requests.Response:
    """
    Thread-based HTTP GET với hard timeout.
    Tránh hang khi YouTube block SSL handshake (requests.timeout không đủ).
    """
    import concurrent.futures
    
    kwargs.setdefault('timeout', timeout)
    kwargs.setdefault('allow_redirects', True)
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_session.get, url, **kwargs)
        try:
            return future.result(timeout=timeout + 5)
        except concurrent.futures.TimeoutError:
            raise requests.exceptions.Timeout(
                f"Hard timeout ({timeout}s) khi tải {url[:80]}")


def _is_video_url(url: str) -> bool:
    """Kiểm tra URL là video đơn hay channel/playlist."""
    patterns = [
        r'youtube\.com/watch\?v=',
        r'youtu\.be/',
        r'youtube\.com/shorts/',
    ]
    return any(re.search(p, url) for p in patterns)


def _extract_video_id(url: str) -> str:
    """Trích xuất video ID từ URL."""
    parsed = urlparse(url)
    if parsed.hostname in ('youtu.be',):
        return parsed.path.lstrip('/')
    if parsed.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        if '/watch' in parsed.path:
            qs = parse_qs(parsed.query)
            return qs.get('v', [''])[0]
        if '/shorts/' in parsed.path:
            return parsed.path.split('/shorts/')[-1].split('/')[0]
    return ''


def _extract_channel_id(url: str) -> str:
    """
    Từ channel URL hoặc handle, lấy channel ID.
    Hỗ trợ: /channel/UCxxx, /@handle, /c/name, /user/name
    """
    parsed = urlparse(url)
    path = parsed.path.rstrip('/')
    
    # Nếu đã có channel ID trong URL
    if '/channel/UC' in path:
        parts = path.split('/channel/')
        if len(parts) > 1:
            return parts[1].split('/')[0]
    
    # Nếu là handle/@xxx hoặc /c/xxx → cần fetch HTML để lấy channel ID
    return ''


def _extract_handle(url: str) -> str:
    """Extract YouTube @handle từ URL (nếu có)."""
    parsed = urlparse(url)
    path = parsed.path.rstrip('/')
    
    # /@handle format
    if '/@' in path:
        handle = path.split('/@')[-1].split('/')[0]
        return handle
    
    return ''


def _get_channel_id_from_page(channel_url: str) -> str:
    """Fetch channel page HTML → extract channel ID từ meta tags."""
    try:
        url = channel_url.strip().rstrip('/')
        # Remove /videos suffix for main page
        url = re.sub(r'/videos$', '', url)
        
        resp = _safe_get(url, timeout=10)
        resp.raise_for_status()
        html = resp.text
        
        # Tìm channel ID từ nhiều nguồn trong HTML
        patterns = [
            r'"channelId"\s*:\s*"(UC[^"]+)"',
            r'<meta\s+itemprop="channelId"\s+content="(UC[^"]+)"',
            r'"externalId"\s*:\s*"(UC[^"]+)"',
            r'/channel/(UC[a-zA-Z0-9_-]{22})',
        ]
        for pat in patterns:
            m = re.search(pat, html)
            if m:
                return m.group(1)
    except requests.exceptions.Timeout:
        logger.warning(f"Timeout khi lấy channel ID từ page (YouTube có thể đang block)")
    except Exception as e:
        logger.warning(f"Không lấy được channel ID từ page: {e}")
    
    return ''


def _fetch_rss_videos(channel_id: str, max_videos: int = 15) -> list:
    """
    Lấy video list từ YouTube RSS feed.
    Feed URL: https://www.youtube.com/feeds/videos.xml?channel_id=UCxxx
    RSS trả về 15 video mới nhất.
    """
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    
    try:
        resp = _safe_get(rss_url, timeout=10)
        resp.raise_for_status()
        
        # Parse XML
        root = ET.fromstring(resp.text)
        ns = {
            'atom': 'http://www.w3.org/2005/Atom',
            'yt': 'http://www.youtube.com/xml/schemas/2015',
            'media': 'http://search.yahoo.com/mrss/',
        }
        
        entries = root.findall('atom:entry', ns)
        videos = []
        
        for entry in entries[:max_videos]:
            video_id = entry.find('yt:videoId', ns)
            title = entry.find('atom:title', ns)
            published = entry.find('atom:published', ns)
            
            # Media group chứa description + thumbnail
            media_group = entry.find('media:group', ns)
            description = ''
            thumb_url = ''
            if media_group is not None:
                desc_el = media_group.find('media:description', ns)
                if desc_el is not None and desc_el.text:
                    description = desc_el.text[:500]
                thumb_el = media_group.find('media:thumbnail', ns)
                if thumb_el is not None:
                    thumb_url = thumb_el.get('url', '')
            
            vid_id = video_id.text if video_id is not None else ''
            
            videos.append({
                "title": title.text if title is not None else "",
                "description": description,
                "tags": [],
                "view_count": 0,
                "upload_date": published.text[:10].replace('-', '') if published is not None and published.text else "",
                "duration": 0,
                "url": f"https://www.youtube.com/watch?v={vid_id}" if vid_id else "",
                "videoId": vid_id,
                "thumbnail_url": thumb_url,
            })
        
        return videos
    
    except ET.ParseError as e:
        logger.warning(f"RSS parse error: {e}")
        return []
    except requests.exceptions.RequestException as e:
        logger.warning(f"RSS fetch failed: {e}")
        return []


def _fetch_html_videos(channel_url: str, max_videos: int = 15) -> list:
    """
    Fallback: Fetch channel HTML → parse ytInitialData từ <script> tag.
    Không cần browser.
    """
    url = channel_url.strip().rstrip('/')
    if not url.endswith('/videos'):
        url += '/videos'
    
    try:
        resp = _safe_get(url, timeout=12)
        resp.raise_for_status()
        html = resp.text
        
        # Tìm ytInitialData trong <script>
        match = re.search(r'var\s+ytInitialData\s*=\s*(\{.+?\});', html, re.DOTALL)
        if not match:
            match = re.search(r'window\["ytInitialData"\]\s*=\s*(\{.+?\});', html, re.DOTALL)
        if not match:
            logger.warning("Không tìm thấy ytInitialData trong HTML")
            return []
        
        data = json.loads(match.group(1))
        
        # Navigate JSON structure
        tabs = data.get('contents', {}).get('twoColumnBrowseResultsRenderer', {}).get('tabs', [])
        
        videos = []
        for tab in tabs:
            content = tab.get('tabRenderer', {}).get('content', {})
            grid = content.get('richGridRenderer', {})
            items = grid.get('contents', [])
            
            if not items:
                continue
            
            for item in items[:max_videos]:
                vid = (item.get('richItemRenderer', {})
                          .get('content', {})
                          .get('videoRenderer', {}))
                if not vid:
                    continue
                
                title = ''
                runs = vid.get('title', {}).get('runs', [])
                if runs:
                    title = runs[0].get('text', '')
                
                video_id = vid.get('videoId', '')
                
                # View count
                view_text = (vid.get('viewCountText', {}).get('simpleText', '') or
                            ''.join(r.get('text', '') for r in vid.get('viewCountText', {}).get('runs', [])))
                try:
                    view_count = int(re.sub(r'[^\d]', '', view_text.split()[0])) if view_text else 0
                except:
                    view_count = 0
                
                # Thumbnail
                thumbs = vid.get('thumbnail', {}).get('thumbnails', [])
                thumb_url = thumbs[-1].get('url', '') if thumbs else ''
                
                # Duration
                length_text = vid.get('lengthText', {}).get('simpleText', '')
                
                # Published
                pub_text = vid.get('publishedTimeText', {}).get('simpleText', '')
                
                videos.append({
                    "title": title,
                    "description": "",
                    "tags": [],
                    "view_count": view_count,
                    "upload_date": pub_text,
                    "duration_text": length_text,
                    "duration": 0,
                    "url": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
                    "videoId": video_id,
                    "thumbnail_url": thumb_url,
                })
            
            if videos:
                break
        
        return videos
    
    except json.JSONDecodeError as e:
        logger.warning(f"JSON parse error: {e}")
        return []
    except requests.exceptions.RequestException as e:
        logger.warning(f"HTML fetch failed: {e}")
        return []


def scan_single_video(video_url: str) -> dict:
    """
    Lấy metadata của 1 video YouTube.
    Dùng YouTube oembed API + fetch HTML nếu cần thêm data.
    """
    video_id = _extract_video_id(video_url)
    
    # 1. Thử oembed API (nhanh, public)
    oembed_url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
    
    title = ""
    channel = ""
    thumb_url = ""
    
    try:
        r = _safe_get(oembed_url, timeout=8)
        if r.status_code == 200:
            oe = r.json()
            title = oe.get("title", "")
            channel = oe.get("author_name", "")
            thumb_url = oe.get("thumbnail_url", "")
    except:
        pass
    
    # 2. Fetch watch page để lấy thêm data (description, tags, etc.)
    description = ""
    tags = []
    view_count = 0
    upload_date = ""
    duration = 0
    channel_url = ""
    
    try:
        resp = _safe_get(f"https://www.youtube.com/watch?v={video_id}", timeout=10)
        if resp.status_code == 200:
            html = resp.text
            
            # Tìm ytInitialPlayerResponse
            match = re.search(r'var\s+ytInitialPlayerResponse\s*=\s*(\{.+?\});', html, re.DOTALL)
            if match:
                try:
                    pdata = json.loads(match.group(1))
                    vd = pdata.get('videoDetails', {})
                    micro = pdata.get('microformat', {}).get('playerMicroformatRenderer', {})
                    
                    if not title:
                        title = vd.get('title', '')
                    if not channel:
                        channel = vd.get('author', '')
                    description = (micro.get('description', {}).get('simpleText', '') or 
                                  vd.get('shortDescription', ''))[:1000]
                    tags = vd.get('keywords', [])
                    try:
                        view_count = int(vd.get('viewCount', 0))
                    except:
                        view_count = 0
                    try:
                        duration = int(vd.get('lengthSeconds', 0))
                    except:
                        duration = 0
                    upload_date = micro.get('uploadDate', micro.get('publishDate', ''))
                    channel_id = vd.get('channelId', '')
                    channel_url = f"https://www.youtube.com/channel/{channel_id}" if channel_id else ""
                    
                    if not thumb_url:
                        thumbs = vd.get('thumbnail', {}).get('thumbnails', [])
                        thumb_url = thumbs[-1].get('url', '') if thumbs else ''
                except json.JSONDecodeError:
                    pass
    except:
        pass
    
    if not title and not video_id:
        raise ValueError("Không lấy được thông tin video")
    
    return {
        "title": title or f"Video {video_id}",
        "description": description,
        "tags": tags,
        "view_count": view_count,
        "upload_date": upload_date,
        "duration": duration,
        "url": video_url,
        "thumbnail_url": thumb_url,
        "channel": channel,
        "channel_url": channel_url,
    }


# === Channel ID cache để tránh resolve lại mỗi lần ===
_CHANNEL_ID_CACHE_FILE = os.path.join(os.path.dirname(__file__), '..', 'config', 'channel_id_cache.json')

def _load_channel_id_cache() -> dict:
    try:
        with open(_CHANNEL_ID_CACHE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return {}

def _save_channel_id_cache(cache: dict):
    try:
        os.makedirs(os.path.dirname(_CHANNEL_ID_CACHE_FILE), exist_ok=True)
        with open(_CHANNEL_ID_CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache, f, indent=2)
    except:
        pass


def _resolve_channel_id_via_camofox(channel_url: str, server_url: str = "http://localhost:9377") -> str:
    """
    Dùng Camofox browser (đang chạy ở localhost:9377) để navigate đến 
    YouTube channel page và extract channelId bằng JavaScript.
    Dùng khi Python HTTP bị block (bot detection).
    """
    try:
        import requests as req
        
        # Step 1: Kiểm tra Camofox server
        try:
            health = req.get(f"{server_url}/health", timeout=3)
            if health.status_code != 200:
                logger.warning("Camofox server không healthy")
                return ''
        except:
            logger.warning("Camofox server không phản hồi")
            return ''
        
        user_id = "__scanner__"
        
        # Step 2: Mở tab đến channel URL
        logger.info(f"Camofox: navigating to {channel_url}")
        open_resp = req.post(f"{server_url}/tabs/open", json={
            "userId": user_id,
            "url": channel_url
        }, timeout=30)
        open_resp.raise_for_status()
        tab_data = open_resp.json()
        target_id = tab_data.get("targetId", "")
        
        if not target_id:
            logger.warning("Camofox: không lấy được targetId")
            return ''
        
        # Step 3: Đợi trang load
        import time
        time.sleep(3)
        
        # Step 4: Extract channelId bằng JavaScript
        js_script = """
        (function() {
            // Thử nhiều cách extract channel ID
            var meta = document.querySelector('meta[itemprop="channelId"]');
            if (meta) return meta.content;
            
            var links = document.querySelectorAll('link[rel="canonical"], link[href*="/channel/UC"]');
            for (var i = 0; i < links.length; i++) {
                var m = links[i].href.match(/\\/channel\\/(UC[a-zA-Z0-9_-]+)/);
                if (m) return m[1];
            }
            
            // Tìm trong ytInitialData
            var scripts = document.querySelectorAll('script');
            for (var i = 0; i < scripts.length; i++) {
                var text = scripts[i].textContent;
                var match = text.match(/"channelId"\\s*:\\s*"(UC[^"]+)"/);
                if (match) return match[1];
            }
            
            // Tìm trong URL sau redirect
            var m = window.location.href.match(/\\/channel\\/(UC[a-zA-Z0-9_-]+)/);
            if (m) return m[1];
            
            return '';
        })()
        """
        
        eval_resp = req.post(f"{server_url}/act", json={
            "userId": user_id,
            "targetId": target_id,
            "kind": "evaluate",
            "script": js_script
        }, timeout=15)
        eval_resp.raise_for_status()
        result = eval_resp.json()
        channel_id = result.get("result", "")
        
        # Step 5: Close tab
        try:
            req.post(f"{server_url}/tabs/close", json={
                "userId": user_id,
                "targetId": target_id
            }, timeout=5)
        except:
            pass
        
        if channel_id and channel_id.startswith("UC"):
            logger.info(f"Camofox resolved channel ID: {channel_id}")
            return channel_id
        else:
            logger.warning(f"Camofox: không tìm được channel ID (result={channel_id})")
            return ''
            
    except Exception as e:
        logger.warning(f"Camofox channel resolve failed: {e}")
        return ''


def scan_channel(channel_url: str, max_videos: int = 15) -> list:
    """
    Quét video từ kênh YouTube.
    Strategy:
      1. Lấy channel ID từ URL → RSS feed (nhanh nhất)
      2. Kiểm tra cache channel_id
      3. Fallback: dùng Camofox browser để resolve @handle → channel_id
      4. Fallback cuối: fetch HTML → parse ytInitialData (có thể bị block)
    """
    url = channel_url.strip().rstrip('/')
    
    # Bước 1: Lấy channel ID trực tiếp từ URL
    channel_id = _extract_channel_id(url)
    
    # Bước 1b: Check cache
    if not channel_id:
        handle = _extract_handle(url)
        if handle:
            cache = _load_channel_id_cache()
            cached_id = cache.get(handle.lower(), '')
            if cached_id:
                channel_id = cached_id
                logger.info(f"Found cached channel ID for @{handle}: {channel_id}")
    
    # Bước 2: Thử RSS feed nếu có channel_id
    if channel_id:
        logger.info(f"Dùng RSS feed cho channel: {channel_id}")
        videos = _fetch_rss_videos(channel_id, max_videos)
        if videos:
            logger.info(f"RSS: lấy được {len(videos)} video")
            return videos
        else:
            logger.info("RSS trống hoặc lỗi")
    
    # Bước 3: Dùng Camofox browser để resolve channel ID
    if not channel_id:
        logger.info("Thử resolve channel ID qua Camofox browser...")
        channel_id = _resolve_channel_id_via_camofox(url)
        
        if channel_id:
            # Cache lại để lần sau không cần browser
            handle = _extract_handle(url)
            if handle:
                cache = _load_channel_id_cache()
                cache[handle.lower()] = channel_id
                _save_channel_id_cache(cache)
                logger.info(f"Cached channel ID: @{handle} → {channel_id}")
            
            # Thử RSS feed
            videos = _fetch_rss_videos(channel_id, max_videos)
            if videos:
                logger.info(f"RSS (via Camofox): lấy được {len(videos)} video")
                return videos
    
    # Bước 4: Fallback HTTP (có thể bị block/timeout)
    if not channel_id:
        logger.info("Thử lấy channel ID từ page HTML (có thể chậm)...")
        channel_id = _get_channel_id_from_page(url)
        
        if channel_id:
            # Cache
            handle = _extract_handle(url)
            if handle:
                cache = _load_channel_id_cache()
                cache[handle.lower()] = channel_id
                _save_channel_id_cache(cache)
            
            videos = _fetch_rss_videos(channel_id, max_videos)
            if videos:
                return videos
    
    # Bước 5: Fallback HTML scraping
    logger.info("Thử HTML scraping (fallback cuối)...")
    try:
        videos = _fetch_html_videos(url, max_videos)
        if videos:
            logger.info(f"HTML: lấy được {len(videos)} video")
            return videos
    except:
        pass
    
    raise ValueError(
        "Không quét được kênh. Có thể:\n"
        "- URL kênh không đúng\n"
        "- Kênh không có video\n"
        "- YouTube đang block request\n"
        "- Thử dùng URL dạng: youtube.com/channel/UCxxxxx"
    )


def scan_url(url: str, max_videos: int = 15) -> list:
    """
    Smart scan: tự phát hiện video đơn hoặc channel.
    - Nếu video URL → trả về [single video info]
    - Nếu channel URL → trả về list videos
    """
    if _is_video_url(url):
        video = scan_single_video(url)
        return [video]
    else:
        return scan_channel(url, max_videos)


def _call_gemini(prompt: str, gemini_api_key: str, model: str = "gemini-2.0-flash",
                 temperature: float = 0.7, max_tokens: int = 2048) -> str:
    """Helper gọi Gemini Text API, trả về text response."""
    api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
    }
    
    response = requests.post(
        f"{api_url}?key={gemini_api_key}",
        headers={"Content-Type": "application/json"},
        json=payload,
        timeout=30
    )
    response.raise_for_status()
    
    result = response.json()
    candidates = result.get("candidates", [])
    if not candidates:
        raise ValueError("Gemini không trả lời")
    
    text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
    if not text:
        raise ValueError("Response rỗng từ Gemini")
    
    return text


def suggest_metadata(
    channel_videos: list,
    new_song_name: str,
    channel_style: str = "",
    gemini_api_key: str = "",
    model: str = "gemini-2.0-flash"
) -> dict:
    """
    Dùng Gemini AI phân tích pattern video hiện tại và đề xuất title/description/tags.
    """
    if not gemini_api_key:
        raise ValueError("Cần Gemini API key")
    
    if not channel_videos:
        raise ValueError("Không có video nào để phân tích")
    
    # Build context từ video list
    video_examples = []
    for i, v in enumerate(channel_videos[:15], 1):
        tags_str = ", ".join(v.get("tags", [])[:10]) if v.get("tags") else "không có"
        desc_preview = v.get("description", "")[:200].replace("\n", " ")
        video_examples.append(
            f"{i}. Title: \"{v['title']}\"\n"
            f"   Description: \"{desc_preview}\"\n"
            f"   Tags: [{tags_str}]\n"
            f"   Views: {v.get('view_count', 0):,}"
        )
    
    videos_text = "\n".join(video_examples)
    
    prompt = f"""Bạn là chuyên gia YouTube SEO. Phân tích pattern đặt tên và mô tả video của kênh này, sau đó đề xuất cho bài hát mới.

## Video tham khảo:
{videos_text}

## Thông tin bài hát mới:
- Tên bài: "{new_song_name}"
- Style: {channel_style or "tương tự các video tham khảo"}

## Yêu cầu:
1. Phân tích pattern đặt tên (format, ký hiệu, hashtag, emoji...)
2. Phân tích style mô tả (cấu trúc, CTA, links, hashtags...)
3. Đề xuất CHÍNH XÁC 1 title + 1 description + tags cho bài mới
4. PHẢI giữ đúng pattern/style hiện tại, chỉ thay tên bài
5. QUAN TRỌNG: Bắt buộc tạo ÍT NHẤT 10-15 tags SEO (kể cả khi video tham khảo không có tags). Tags nên bao gồm:
   - Tên bài hát, nghệ sĩ/kênh
   - Thể loại nhạc (lofi, pop, ballad, remix...)
   - Keywords liên quan (lyrics, music video, official, vietsub...)
   - Hashtags trending nếu phù hợp
   - Các từ khóa tìm kiếm phổ biến liên quan

## Trả lời theo JSON format (KHÔNG có markdown code block):
{{"title": "...", "description": "...", "tags": ["tag1", "tag2", "tag3", "..."]}}"""

    text = _call_gemini(prompt, gemini_api_key, model)
    
    # Parse JSON from response
    try:
        suggestion = json.loads(text.strip())
    except json.JSONDecodeError:
        # Tìm JSON block
        json_match = re.search(r'\{[^{}]*"title"[^{}]*\}', text, re.DOTALL)
        if json_match:
            suggestion = json.loads(json_match.group())
        else:
            title_match = re.search(r'"title"\s*:\s*"([^"]*)"', text)
            desc_match = re.search(r'"description"\s*:\s*"([^"]*)"', text)
            tags_match = re.search(r'"tags"\s*:\s*\[([^\]]*)\]', text)
            
            suggestion = {
                "title": title_match.group(1) if title_match else new_song_name,
                "description": desc_match.group(1) if desc_match else "",
                "tags": [t.strip().strip('"\'') for t in tags_match.group(1).split(",")]
                        if tags_match else []
            }
    
    suggestion.setdefault("title", new_song_name)
    suggestion.setdefault("description", "")
    suggestion.setdefault("tags", [])
    
    return suggestion


def download_youtube_thumbnail(video_url: str, save_dir: str = "") -> str:
    """
    Tải thumbnail của 1 video YouTube về local.
    Returns: đường dẫn file ảnh đã lưu.
    """
    video_id = _extract_video_id(video_url)
    if not video_id:
        raise ValueError("Không parse được video ID từ URL")
    
    # Thử các resolution cao → thấp
    thumb_urls = [
        f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",   # 1280x720
        f"https://i.ytimg.com/vi/{video_id}/sddefault.jpg",       # 640x480
        f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",       # 480x360
    ]
    
    for url in thumb_urls:
        try:
            r = _session.get(url, timeout=10)
            if r.status_code == 200 and len(r.content) > 1000:
                if not save_dir:
                    save_dir = os.path.join(os.getcwd(), "output")
                os.makedirs(save_dir, exist_ok=True)
                
                path = os.path.join(save_dir, f"ref_thumb_{video_id}.jpg")
                with open(path, "wb") as f:
                    f.write(r.content)
                logger.info(f"Downloaded thumbnail: {path}")
                return path
        except:
            continue
    
    raise ValueError(f"Không tải được thumbnail cho video {video_id}")


def generate_thumbnail(
    title: str,
    style: str = "",
    gemini_api_key: str = "",
    output_path: str = "",
    custom_prompt: str = "",
    reference_image_path: str = "",
) -> str:
    """
    Tạo thumbnail YouTube bằng Gemini Imagen 3 Pro.
    
    Args:
        title: Tiêu đề video
        style: Style âm nhạc / visual style
        gemini_api_key: Gemini API key
        output_path: Đường dẫn lưu file (nếu trống = tự tạo)
        custom_prompt: Prompt tùy chỉnh từ user (nếu có sẽ dùng thay prompt mặc định)
        reference_image_path: Ảnh thumbnail tham khảo (tạo thumbnail tương tự)
    """
    if not gemini_api_key:
        raise ValueError("Cần Gemini API key")
    
    # === Chuẩn bị reference image nếu có ===
    ref_image_b64 = None
    ref_mime = "image/jpeg"
    if reference_image_path and os.path.exists(reference_image_path):
        with open(reference_image_path, "rb") as f:
            ref_image_b64 = base64.b64encode(f.read()).decode()
        ext = os.path.splitext(reference_image_path)[1].lower()
        ref_mime = "image/png" if ext == ".png" else "image/jpeg"
        logger.info(f"Using reference image: {reference_image_path}")
    
    # === Build prompt ===
    if custom_prompt and custom_prompt.strip():
        prompt = custom_prompt.strip()
    elif ref_image_b64:
        # Mode tương tự: redesign thumbnail tham khảo
        style_hint = f" ({style} music style)" if style else ""
        prompt = (
            f'Redesign this YouTube video thumbnail for a NEW music video titled "{title}"{style_hint}.\n'
            f'Requirements:\n'
            f'- Keep the SAME visual style, layout, color scheme, and overall design aesthetic\n'
            f'- Replace ALL text/title with the new title: "{title}"\n'
            f'- Aspect ratio: 16:9 landscape (1280x720)\n'
            f'- Keep it professional and eye-catching\n'
            f'- Do NOT copy the exact background — create a similar but new background\n'
            f'- Maintain similar font style and placement'
        )
    else:
        style_hint = f", {style} music aesthetic" if style else ""
        prompt = (
            f'Generate a YouTube video thumbnail for a music video titled "{title}".\n'
            f'Requirements:\n'
            f'- Aspect ratio: 16:9 landscape (1280x720)\n'
            f'- Eye-catching, vibrant design{style_hint}\n'
            f'- Bold, readable text overlay with the song title\n'
            f'- Professional music video thumbnail style\n'
            f'- Dark/moody color scheme with neon accents\n'
            f'- No watermarks or logos'
        )
    
    # === Chọn model strategy ===
    if ref_image_b64:
        # Có reference image → chỉ dùng Gemini (hỗ trợ multimodal input)
        MODELS = [
            ("gemini-2.0-flash-exp-image-generation", "gemini"),
        ]
    else:
        # Không có reference → thử Imagen Pro trước
        MODELS = [
            ("imagen-3.0-generate-002", "imagen"),
            ("gemini-2.0-flash-exp-image-generation", "gemini"),
        ]
    
    last_error = None
    for model_name, api_type in MODELS:
        try:
            logger.info(f"Trying thumbnail model: {model_name}")
            
            if api_type == "imagen":
                api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:predict"
                payload = {
                    "instances": [{"prompt": prompt}],
                    "parameters": {
                        "sampleCount": 1,
                        "aspectRatio": "16:9",
                    }
                }
            else:
                # Gemini generateContent API — hỗ trợ reference image
                api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
                
                parts = []
                if ref_image_b64:
                    parts.append({
                        "inlineData": {
                            "mimeType": ref_mime,
                            "data": ref_image_b64
                        }
                    })
                parts.append({"text": prompt})
                
                payload = {
                    "contents": [{"parts": parts}],
                    "generationConfig": {
                        "responseModalities": ["TEXT", "IMAGE"],
                    }
                }
            
            response = requests.post(
                f"{api_url}?key={gemini_api_key}",
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=90
            )
            
            if response.status_code != 200:
                err_text = response.text[:200]
                logger.warning(f"Model {model_name} failed: {response.status_code} - {err_text}")
                last_error = ValueError(f"Model {model_name}: HTTP {response.status_code}")
                continue
            
            result = response.json()
            image_data = None
            mime_type = "image/png"
            
            if api_type == "imagen":
                predictions = result.get("predictions", [])
                if predictions:
                    image_data = predictions[0].get("bytesBase64Encoded")
                    mime_type = predictions[0].get("mimeType", "image/png")
            else:
                candidates = result.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    for part in parts:
                        if "inlineData" in part:
                            image_data = part["inlineData"].get("data")
                            mime_type = part["inlineData"].get("mimeType", "image/png")
                            break
            
            if not image_data:
                logger.warning(f"Model {model_name}: no image in response")
                last_error = ValueError(f"Model {model_name}: không có ảnh trong response")
                continue
            
            # Decode + save
            img_bytes = base64.b64decode(image_data)
            
            if not output_path:
                safe_name = re.sub(r'[^\w\s-]', '', title)[:50].strip().replace(' ', '_')
                ext = ".png" if "png" in mime_type else ".jpg"
                output_path = os.path.join(os.getcwd(), "output", f"thumb_{safe_name}{ext}")
            
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            with open(output_path, "wb") as f:
                f.write(img_bytes)
            
            logger.info(f"Thumbnail saved ({model_name}): {output_path}")
            return output_path
        
        except requests.exceptions.Timeout:
            logger.warning(f"Model {model_name} timeout")
            last_error = TimeoutError(f"Timeout khi tạo thumbnail ({model_name})")
            continue
        except requests.exceptions.RequestException as e:
            logger.warning(f"Model {model_name} request error: {e}")
            last_error = e
            continue
        except Exception as e:
            logger.warning(f"Model {model_name} error: {e}")
            last_error = e
            continue
    
    # Tất cả models đều fail
    raise last_error or ValueError("Không tạo được thumbnail từ bất kỳ model nào")


def scan_and_suggest(
    url: str,
    new_song_name: str,
    channel_style: str = "",
    gemini_api_key: str = "",
    max_videos: int = 15
) -> dict:
    """
    One-shot: quét URL (video hoặc channel) + AI đề xuất.
    Tự phát hiện URL là video đơn hay channel.
    """
    # 1. Smart scan
    videos = scan_url(url, max_videos)
    
    if not videos:
        raise ValueError("Không tìm thấy video nào")
    
    # 2. AI đề xuất
    suggestion = suggest_metadata(
        channel_videos=videos,
        new_song_name=new_song_name,
        channel_style=channel_style,
        gemini_api_key=gemini_api_key
    )
    
    # 3. Thêm info
    suggestion["channel_video_count"] = len(videos)
    suggestion["sample_titles"] = [v["title"] for v in videos[:5]]
    suggestion["is_single_video"] = _is_video_url(url)
    
    # Nếu là single video, thêm thumbnail URL tham khảo
    if _is_video_url(url) and videos:
        suggestion["reference_thumbnail"] = videos[0].get("thumbnail_url", "")
    
    return suggestion
