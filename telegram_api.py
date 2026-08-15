"""Telegram Bot API — minimal klient (kutubxonasiz, faqat requests)."""
import time
from pathlib import Path

import requests

from config import TELEGRAM_BOT_TOKEN

API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


class TelegramError(RuntimeError):
    pass


def _call(method: str, data=None, files=None, timeout=90):
    last_err = None
    for attempt in range(4):
        try:
            r = requests.post(f"{API}/{method}", data=data, files=files, timeout=timeout)
            j = r.json()
            if j.get("ok"):
                return j["result"]
            desc = j.get("description", "")
            # Flood control
            if "retry after" in desc.lower():
                wait = int(j.get("parameters", {}).get("retry_after", 5))
                time.sleep(wait + 1)
                continue
            raise TelegramError(f"{method}: {desc}")
        except requests.RequestException as e:
            last_err = str(e)
            time.sleep(3 * (attempt + 1))
        finally:
            # fayllarni qayta yuborish uchun ko'rsatkichni qaytarish
            if files:
                for f in files.values():
                    try:
                        f.seek(0)
                    except Exception:
                        pass
    raise TelegramError(f"{method}: tarmoq xatosi — {last_err}")


def send_message(chat_id, text, reply_markup=None, parse_mode="HTML",
                 reply_to=None, disable_preview=True):
    data = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_preview,
    }
    if reply_markup:
        import json as _json
        data["reply_markup"] = _json.dumps(reply_markup)
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return _call("sendMessage", data=data)


def send_photo(chat_id, photo_path, caption=None, reply_markup=None, parse_mode="HTML"):
    data = {"chat_id": chat_id, "parse_mode": parse_mode}
    if caption:
        data["caption"] = caption
    if reply_markup:
        import json as _json
        data["reply_markup"] = _json.dumps(reply_markup)
    with open(photo_path, "rb") as f:
        return _call("sendPhoto", data=data, files={"photo": f}, timeout=180)


def send_voice(chat_id, voice_path, caption=None, reply_to=None):
    p = Path(voice_path)
    data = {"chat_id": chat_id}
    if caption:
        data["caption"] = caption
        data["parse_mode"] = "HTML"
    if reply_to:
        data["reply_to_message_id"] = reply_to
    method = "sendVoice" if p.suffix.lower() == ".ogg" else "sendAudio"
    key = "voice" if method == "sendVoice" else "audio"
    with open(p, "rb") as f:
        return _call(method, data=data, files={key: f}, timeout=180)


def edit_reply_markup(chat_id, message_id, reply_markup=None):
    import json as _json
    data = {"chat_id": chat_id, "message_id": message_id}
    data["reply_markup"] = _json.dumps(reply_markup or {"inline_keyboard": []})
    try:
        return _call("editMessageReplyMarkup", data=data)
    except TelegramError:
        return None


def answer_callback(callback_id, text=None):
    data = {"callback_query_id": callback_id}
    if text:
        data["text"] = text
    try:
        return _call("answerCallbackQuery", data=data)
    except TelegramError:
        return None


def drain_updates() -> int:
    """Eski update'larni tozalab, keyingi offset'ni qaytaradi."""
    offset = 0
    try:
        updates = _call("getUpdates", data={"timeout": 0, "limit": 100})
        for u in updates:
            offset = max(offset, u["update_id"] + 1)
    except TelegramError as e:
        print(f"[tg] drain_updates: {e}")
    return offset


def poll_callback(offset: int, deadline_ts: float, wanted_data: str,
                  from_user: str) -> tuple[dict | None, int]:
    """deadline_ts gacha callback tugma bosilishini kutadi.

    Qaytaradi: (callback_query yoki None, yangi offset)
    """
    import time as _t
    while True:
        remaining = deadline_ts - _t.time()
        if remaining <= 0:
            return None, offset
        long_poll = max(1, min(25, int(remaining)))
        try:
            updates = _call(
                "getUpdates",
                data={"offset": offset, "timeout": long_poll,
                      "allowed_updates": '["callback_query"]'},
                timeout=long_poll + 20,
            )
        except TelegramError as e:
            print(f"[tg] poll: {e}")
            _t.sleep(3)
            continue

        for u in updates:
            offset = max(offset, u["update_id"] + 1)
            cq = u.get("callback_query")
            if not cq:
                continue
            if str(cq.get("from", {}).get("id")) != str(from_user):
                answer_callback(cq["id"], "Bu tugma siz uchun emas.")
                continue
            if cq.get("data") != wanted_data:
                continue
            return cq, offset
