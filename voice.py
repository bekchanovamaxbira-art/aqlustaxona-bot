"""ElevenLabs TTS + Telegram voice uchun OGG/OPUS konvertatsiya."""
import shutil
import subprocess
import time
from pathlib import Path

import requests

from config import ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, ELEVENLABS_MODEL

TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
FALLBACK_MODELS = ["eleven_v3", "eleven_multilingual_v2", "eleven_turbo_v2_5"]


class VoiceError(RuntimeError):
    pass


def _models_to_try():
    order = [ELEVENLABS_MODEL] + [m for m in FALLBACK_MODELS if m != ELEVENLABS_MODEL]
    return order


def synthesize(text: str, out_dir: Path) -> Path | None:
    """Matnni ovozga aylantiradi. Muvaffaqiyatsiz bo'lsa None qaytaradi
    (post baribir rasm+matn bilan chiqadi — audio ixtiyoriy)."""
    if not ELEVENLABS_API_KEY:
        print("[voice] ELEVENLABS_API_KEY yo'q — audio o'tkazib yuborildi")
        return None

    out_dir = Path(out_dir)
    mp3_path = out_dir / "voice.mp3"

    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    last_err = None
    for model_id in _models_to_try():
        payload = {
            "text": text,
            "model_id": model_id,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.15,
                "use_speaker_boost": True,
            },
        }
        for attempt in range(3):
            try:
                r = requests.post(
                    TTS_URL.format(voice_id=ELEVENLABS_VOICE_ID),
                    headers=headers,
                    json=payload,
                    params={"output_format": "mp3_44100_128"},
                    timeout=180,
                )
                if r.status_code == 200 and r.content:
                    mp3_path.write_bytes(r.content)
                    print(f"[voice] OK — model: {model_id}, {len(r.content)//1024} KB")
                    return _to_ogg(mp3_path)
                last_err = f"HTTP {r.status_code}: {r.text[:300]}"
                if r.status_code in (429, 500, 502, 503):
                    time.sleep(5 * (attempt + 1))
                    continue
                break  # bu model ishlamadi — keyingisiga o'tamiz
            except requests.RequestException as e:
                last_err = str(e)
                time.sleep(5 * (attempt + 1))

    print(f"[voice] XATO — audio yaratilmadi: {last_err}")
    return None


def _to_ogg(mp3_path: Path) -> Path:
    """Telegram voice message uchun OGG/OPUS. ffmpeg bo'lmasa mp3 qaytaradi."""
    if not shutil.which("ffmpeg"):
        print("[voice] ffmpeg topilmadi — mp3 sifatida yuboriladi")
        return mp3_path
    ogg_path = mp3_path.with_suffix(".ogg")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3_path),
             "-c:a", "libopus", "-b:a", "48k", "-ar", "48000", "-ac", "1",
             str(ogg_path)],
            check=True, timeout=180,
        )
        return ogg_path
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        print(f"[voice] ffmpeg xatosi ({e}) — mp3 sifatida yuboriladi")
        return mp3_path
