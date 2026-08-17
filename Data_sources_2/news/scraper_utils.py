import os
import glob
import json
import time
import subprocess
from datetime import datetime
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi
from deep_translator import GoogleTranslator

# Path to yt-dlp binary inside virtual environment
YT_DLP_BIN = os.path.join("venv", "bin", "yt-dlp")
if not os.path.exists(YT_DLP_BIN):
    YT_DLP_BIN = "yt-dlp"

# Bundled ffmpeg binary (installed via imageio-ffmpeg, no system ffmpeg needed)
try:
    import imageio_ffmpeg
    FFMPEG_BIN = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG_BIN = "ffmpeg"

# Lazy-loaded Whisper model singleton (loaded once on first ASR call)
_whisper_model = None

def _get_whisper_model():
    """Load faster-whisper tiny model once and cache it for the lifetime of the process."""
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        print("[ASR] -> Loading Whisper 'tiny' model (first-time, CPU int8, 16 threads)...")
        _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=16, num_workers=2)
        print("[ASR] -> Whisper model loaded and cached.")
    return _whisper_model

def _whisper_transcribe(video_id, cookie_spec=None):
    """Downloads audio via yt-dlp and transcribes with Whisper ASR (language=ur)."""
    os.makedirs('temp_subs', exist_ok=True)
    audio_path = f'temp_subs/{video_id}.audio.m4a'
    try:
        print(f"[ASR] -> No captions found for {video_id}. Downloading audio for Whisper transcription...")
        # Download best audio-only stream (m4a/mp4a is fastest, no re-encode needed)
        dl_cmd = [
            YT_DLP_BIN,
            '--ignore-no-formats-error',
            '-f', 'bestaudio[ext=m4a]/bestaudio/best',
            '--no-playlist',
            '-o', audio_path,
            '--quiet', '--no-warnings',
            f'https://www.youtube.com/watch?v={video_id}'
        ]
        if os.path.exists('clean_cookies.txt'):
            dl_cmd[1:1] = ['--cookies', 'clean_cookies.txt']
        elif cookie_spec:
            dl_cmd[1:1] = ['--cookies-from-browser', cookie_spec]

        # Tell yt-dlp where our bundled ffmpeg lives
        dl_cmd[1:1] = ['--ffmpeg-location', FFMPEG_BIN]

        result = subprocess.run(dl_cmd, capture_output=True, text=True)
        err_out = (result.stderr + ' ' + result.stdout).lower()
        if any(k in err_out for k in ['429', 'too many requests', 'rate-limited', 'rate_limited', 'try again later', 'bot']):
            print(f"[ASR] -> Rate limited while downloading audio for {video_id}.")
            return 'RATE_LIMITED'

        # Find what yt-dlp actually downloaded (extension may differ)
        candidates = glob.glob(f'temp_subs/{video_id}.audio.*')
        if not candidates:
            print(f"[ASR WARNING] -> Audio download produced no file for {video_id}.")
            return None
        audio_path = candidates[0]

        print(f"[ASR] -> Running Whisper (tiny, ur, VAD) on {audio_path}...")
        model = _get_whisper_model()
        segments, info = model.transcribe(
            audio_path,
            language='ur',
            beam_size=3,
            vad_filter=True,          # skip silence/music — eliminates hallucinations
            vad_parameters=dict(min_silence_duration_ms=500)
        )
        text = ' '.join(seg.text.strip() for seg in segments if seg.text.strip())
        print(f"[ASR] -> Whisper done for {video_id}: {len(text)} chars (detected lang: {info.language}, prob: {info.language_probability:.2f})")
        return text if text else None
    except Exception as e:
        print(f"[ASR ERROR] -> Whisper transcription failed for {video_id}: {e}")
        return None
    finally:
        for stray in glob.glob(f'temp_subs/{video_id}.audio.*'):
            try:
                os.remove(stray)
            except Exception:
                pass

def get_firefox_snap_cookie_spec():
    """Locates the established Firefox profile path for cookie extraction."""
    # Specific established snap path or general snap profile
    specific_snap = '/home/pcn/snap/firefox/common/.mozilla/firefox/as1y79s6.default'
    if os.path.exists(specific_snap):
        return f'firefox:{specific_snap}'
    snap_profiles = glob.glob('/home/pcn/snap/firefox/common/.mozilla/firefox/*.default*')
    if snap_profiles:
        return f'firefox:{snap_profiles[0]}'
    std_profiles = glob.glob('/home/pcn/.mozilla/firefox/*.default*')
    if std_profiles:
        return f'firefox:{std_profiles[0]}'
    return 'firefox'

def split_text_into_chunks(text, chunk_size=1800):
    return [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]

def _translate_chunk_recursive(translator, chunk, depth=0):
    """Recursively translates a chunk, splitting it in half if connection error or size limits hit."""
    if not chunk or not chunk.strip():
        return ""
    for attempt in range(3):
        try:
            res = translator.translate(chunk)
            if res:
                return res
            time.sleep(0.4)
        except Exception as e:
            if depth < 3 and ("connection error" in str(e).lower() or "too many requests" in str(e).lower() or "429" in str(e) or len(chunk) > 600):
                # Split chunk in half and translate each half separately
                time.sleep(1.0 * (attempt + 1))
                mid = len(chunk) // 2
                return _translate_chunk_recursive(translator, chunk[:mid], depth+1) + " " + _translate_chunk_recursive(translator, chunk[mid:], depth+1)
            time.sleep(1.5 * (attempt + 1))
    return chunk # Fallback to original text chunk if translation completely blocked after splits & retries

def translate_text(text, target_lang):
    """Translates text to target_lang using deep_translator with smaller chunking and recursive splitting on error."""
    if not text or not text.strip():
        return ""
    try:
        translator = GoogleTranslator(source='auto', target=target_lang)
        chunks = split_text_into_chunks(text, chunk_size=1800)
        translated_chunks = []
        for chunk in chunks:
            if not chunk.strip():
                continue
            res = _translate_chunk_recursive(translator, chunk)
            if res:
                translated_chunks.append(res)
            time.sleep(0.3)
        return " ".join(translated_chunks).strip()
    except Exception as e:
        print(f"[TRANSLATION ERROR] -> {e}")
        return ""

def format_upload_date(raw_date):
    """Formats YYYYMMDD string to YYYY-MM-DD."""
    if raw_date and len(raw_date) == 8 and raw_date.isdigit():
        return f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"
    return raw_date or ""

def get_channel_videos_chunk(channel_url, start=1, end=100, cookie_spec=None):
    """Fetches a chunk of video entries from a channel playlist using yt-dlp flat-playlist with retries."""
    cmd = [
        YT_DLP_BIN,
        '--flat-playlist',
        '--lazy-playlist',
        '--dump-single-json',
        '--playlist-start', str(start),
        '--playlist-end', str(end),
        '--quiet', '--no-warnings',
        channel_url
    ]
    if cookie_spec:
        cmd[1:1] = ['--cookies-from-browser', cookie_spec]
    for attempt in range(3):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                entries = [e for e in data.get('entries', []) if e is not None]
                if entries:
                    return entries
            elif res.stderr and attempt == 2:
                print(f"[DEBUG WARNING] -> Playlist fetch ({start}-{end}): {res.stderr.strip()[:150]}")
            time.sleep(1.5 * (attempt + 1))
        except Exception as e:
            if attempt == 2:
                print(f"[ERROR] -> Failed to fetch playlist chunk {start}-{end}: {e}")
            time.sleep(2.0)
    return []

def get_video_metadata(video_id, cookie_spec=None):
    """Fetches video upload date and exact title."""
    cmd = [
        YT_DLP_BIN,
        '--ignore-no-formats-error',
        '--dump-json',
        '--skip-download',
        '--quiet', '--no-warnings',
        f'https://www.youtube.com/watch?v={video_id}'
    ]
    if cookie_spec:
        cmd[1:1] = ['--cookies-from-browser', cookie_spec]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
        err_out = (res.stderr + " " + res.stdout).lower()
        if res.returncode != 0:
            if any(k in err_out for k in ["429", "too many requests", "rate-limited", "rate_limited", "try again later", "video unavailable", "bot"]):
                return "RATE_LIMITED"
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout)
            return {
                "upload_date": format_upload_date(data.get('upload_date', '')),
                "title": data.get('title', '')
            }
    except Exception as e:
        print(f"[ERROR] -> Metadata fetch failed for {video_id}: {e}")
    return {"upload_date": "", "title": ""}

def get_transcript_text(video_id, cookie_spec=None):
    """Retrieves transcript via YouTubeTranscriptApi, yt-dlp auto-captions, or Whisper ASR fallback."""
    # 1. YouTubeTranscriptApi — fast, clean, no download
    try:
        api = YouTubeTranscriptApi()
        ts_list = api.list(video_id)
        # Prioritize Urdu, then Hindi, then English, then hi-orig
        for preferred in ['ur', 'hi', 'en', 'hi-orig']:
            for t in ts_list:
                if t.language_code == preferred:
                    segs = t.fetch()
                    text = ' '.join([s.text for s in segs if s.text])
                    text = text.replace('\n', ' ').replace('\u200b', '').strip()
                    if text:
                        return text
        # Take first available if none of the preferred languages matched
        for t in ts_list:
            segs = t.fetch()
            text = ' '.join([s.text for s in segs if s.text])
            text = text.replace('\n', ' ').replace('\u200b', '').strip()
            if text:
                return text
    except Exception as e:
        err_str = str(e).lower()
        if any(k in err_str for k in ['toomanyrequests', '429', 'rate limit', 'rate-limit', 'bot']):
            print(f"[DEBUG WARNING] -> YouTubeTranscriptApi rate limited ({e}).")
        # Continue to next fallback

    # 2. yt-dlp auto-captions fallback
    os.makedirs('temp_subs', exist_ok=True)
    out_path = f'temp_subs/{video_id}'
    cmd = [
        YT_DLP_BIN,
        '--ignore-no-formats-error',
        '--write-auto-sub',
        '--sub-langs', 'hi-orig,hi,ur,en',
        '--sub-format', 'json3',
        '--skip-download',
        '-o', f'{out_path}.%(ext)s',
        '--quiet', '--no-warnings',
        f'https://www.youtube.com/watch?v={video_id}'
    ]
    if os.path.exists('clean_cookies.txt'):
        cmd[1:1] = ['--cookies', 'clean_cookies.txt']
    elif cookie_spec:
        cmd[1:1] = ['--cookies-from-browser', cookie_spec]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
        err_out = (res.stderr + ' ' + res.stdout).lower()
        if res.returncode != 0:
            if any(k in err_out for k in ['429', 'too many requests', 'rate-limited', 'rate_limited', 'try again later', 'video unavailable', 'bot']):
                return 'RATE_LIMITED'
        for lang in ['hi-orig', 'hi', 'ur', 'en']:
            fpath = f'{out_path}.{lang}.json3'
            if os.path.exists(fpath):
                try:
                    with open(fpath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    text = ''.join([seg.get('utf8', '') for event in data.get('events', []) if 'segs' in event for seg in event['segs']])
                    text = text.replace('\n', ' ').replace('\u200b', '').strip()
                    if text:
                        return text
                finally:
                    if os.path.exists(fpath):
                        os.remove(fpath)
    except Exception as e:
        print(f"[DEBUG WARNING] -> yt-dlp sub extraction error for {video_id}: {e}")
    finally:
        for stray in glob.glob(f'{out_path}.*'):
            try:
                os.remove(stray)
            except Exception:
                pass

    # 3. Whisper ASR fallback — download audio and transcribe locally
    result = _whisper_transcribe(video_id, cookie_spec)
    return result

def process_video_full(video_id, title, cookie_spec=None):
    """Orchestrates metadata extraction, transcript fetching, and English/Urdu translation."""
    meta = get_video_metadata(video_id, cookie_spec)
    if meta == "RATE_LIMITED":
        return {"status": "rate_limited", "upload_date": "", "title": title}
    upload_date = meta.get("upload_date", "")
    full_title = meta.get("title", "") or title
    
    from config import is_target_headline
    if not is_target_headline(full_title):
        return {"status": "not_target_headline", "title": full_title, "upload_date": upload_date}
    
    transcript = get_transcript_text(video_id, cookie_spec)
    if transcript == "RATE_LIMITED":
        return {"status": "rate_limited", "upload_date": upload_date, "title": full_title}
    if not transcript:
        return {"status": "no_transcript", "upload_date": upload_date, "title": full_title}
        
    print(f"[TRANSLATION] -> Generating English & Urdu translations for video {video_id}...")
    eng = translate_text(transcript, 'en')
    ur = translate_text(transcript, 'ur')
    
    return {
        "status": "success",
        "video_id": video_id,
        "title": full_title,
        "upload_date": upload_date,
        "original": transcript,
        "english": eng,
        "urdu": ur
    }
