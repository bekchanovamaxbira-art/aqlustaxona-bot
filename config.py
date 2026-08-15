"""Konfiguratsiya — barcha sozlamalar .env yoki GitHub Secrets dan o'qiladi."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # dotenv bo'lmasa ham ishlayveradi (GitHub Actions'da env orqali keladi)
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PROMPTS_DIR = ROOT / "prompts"
BUILD_DIR = ROOT / "build"
HISTORY_FILE = DATA_DIR / "history.json"

DATA_DIR.mkdir(exist_ok=True)
BUILD_DIR.mkdir(exist_ok=True)


def _req(name: str) -> str:
    v = os.getenv(name, "").strip()
    if not v:
        raise SystemExit(
            f"[XATO] Muhim sozlama topilmadi: {name}\n"
            f"       .env fayliga yoki GitHub Secrets ga qo'shing."
        )
    return v


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


# --- Telegram ---
TELEGRAM_BOT_TOKEN = _req("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHANNEL = _req("TELEGRAM_CHANNEL")
TELEGRAM_ADMIN_ID = _req("TELEGRAM_ADMIN_ID")

# --- Gemini ---
GEMINI_API_KEY = _req("GEMINI_API_KEY")
GEMINI_TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash").strip()
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()

# --- ElevenLabs ---
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "").strip() or "JBFqnCBsd6RMkjVDRZzb"
ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_v3").strip()

# --- Jadval ---
PUBLISH_TIME = os.getenv("PUBLISH_TIME", "19:45").strip()
PREVIEW_LEAD_MINUTES = _int("PREVIEW_LEAD_MINUTES", 10)
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent").strip()

# --- Kontent ---
RUBRIC = os.getenv("RUBRIC", "Claude maslahatlar").strip()
MAX_REDO = _int("MAX_REDO", 5)
DRY_RUN = os.getenv("DRY_RUN", "0").strip() == "1"

# Telegram rasm caption limiti
CAPTION_LIMIT = 1024
# Post matni uchun maqsadli uzunlik
TARGET_MIN_CHARS = 500
TARGET_MAX_CHARS = 950
