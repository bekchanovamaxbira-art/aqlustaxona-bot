"""AQLUSTAXONA — kunlik avtomatik post.

Oqim:
  1-5 agent  -> post yaratiladi
  19:35      -> adminga preview + "Qayta qilish" tugmasi
  19:45      -> hech narsa bosilmasa kanalga chiqadi
  tugma      -> hammasi noldan qayta yaratiladi, yangi preview, yangi 10 daqiqa,
                keyin vaqt o'tgan bo'lsa ham kanalga chiqadi
"""
import argparse
import json
import sys
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import agents
import history
import telegram_api as tg
from config import (BUILD_DIR, DRY_RUN, MAX_REDO, PREVIEW_LEAD_MINUTES,
                    PUBLISH_TIME, RUBRIC, TELEGRAM_ADMIN_ID, TELEGRAM_CHANNEL,
                    TIMEZONE)

TZ = ZoneInfo(TIMEZONE)
REDO_DATA = "redo"


def now() -> datetime:
    return datetime.now(TZ)


def log(msg: str) -> None:
    print(f"[{now():%H:%M:%S}] {msg}", flush=True)


# ------------------------------------------------------------------
# Post yaratish (1-5 agentlar)
# ------------------------------------------------------------------
def build_post(avoid: list[str], attempt_label: str = "") -> dict:
    label = f" ({attempt_label})" if attempt_label else ""
    log(f"=== Post yaratilmoqda{label} ===")

    topic = agents.find_topic(avoid=avoid)

    post = None
    feedback = None
    for attempt in range(1, 4):
        post = agents.write_post(topic, feedback=feedback)
        image_path = agents.make_image(post)
        verdict = agents.review(post, topic, image_path)
        if verdict["passed"]:
            post["image_path"] = image_path
            break
        feedback = "; ".join(verdict.get("issues", []))
        log(f"[QA] {attempt}-urinish rad etildi, qayta yozilmoqda...")
    else:
        log("[QA] 3 marta o'tmadi — oxirgi variant ishlatiladi")
        post["image_path"] = agents.make_image(post)

    post["voice_path"] = agents.make_voice(post)
    post["topic"] = topic
    log(f"=== Tayyor: {post['title']} ===")
    return post


# ------------------------------------------------------------------
# Preview
# ------------------------------------------------------------------
def send_preview(post: dict, deadline: datetime, round_no: int) -> dict:
    kb = {"inline_keyboard": [[{"text": "🔄 Qayta qilish", "callback_data": REDO_DATA}]]}

    header = (
        f"<b>PREVIEW</b> · {RUBRIC}\n"
        f"Chiqish vaqti: <b>{deadline:%H:%M}</b>"
        + (f" · {round_no}-variant" if round_no > 1 else "")
        + f"\nHech narsa bosmasangiz — o'sha vaqtda kanalga chiqadi.\n"
        f"{'─' * 20}"
    )

    ids = {}
    img = post.get("image_path")
    if img and Path(img).exists():
        msg = tg.send_photo(TELEGRAM_ADMIN_ID, img, caption=post["text"])
        ids["photo"] = msg["message_id"]
    else:
        msg = tg.send_message(TELEGRAM_ADMIN_ID, post["text"])
        ids["photo"] = msg["message_id"]

    voice = post.get("voice_path")
    if voice and Path(voice).exists():
        try:
            v = tg.send_voice(TELEGRAM_ADMIN_ID, voice, reply_to=ids["photo"])
            ids["voice"] = v["message_id"]
        except Exception as e:
            log(f"[preview] audio yuborilmadi: {e}")

    ctrl = tg.send_message(TELEGRAM_ADMIN_ID, header, reply_markup=kb)
    ids["ctrl"] = ctrl["message_id"]
    log(f"[preview] adminga yuborildi (deadline {deadline:%H:%M})")
    return ids


# ------------------------------------------------------------------
# Kanalga chiqarish (6-agent)
# ------------------------------------------------------------------
def publish(post: dict) -> None:
    if DRY_RUN:
        log("[6-agent] DRY_RUN=1 — kanalga chiqarilmadi")
        tg.send_message(TELEGRAM_ADMIN_ID,
                        "ℹ️ <i>DRY_RUN yoqilgan — post kanalga chiqmadi.</i>")
        return

    img = post.get("image_path")
    if img and Path(img).exists():
        msg = tg.send_photo(TELEGRAM_CHANNEL, img, caption=post["text"])
    else:
        msg = tg.send_message(TELEGRAM_CHANNEL, post["text"])
    root_id = msg["message_id"]

    voice = post.get("voice_path")
    if voice and Path(voice).exists():
        try:
            tg.send_voice(TELEGRAM_CHANNEL, voice, reply_to=root_id)
        except Exception as e:
            log(f"[6-agent] audio yuborilmadi: {e}")

    history.add(
        topic=post["topic"].get("topic", ""),
        title=post.get("title", ""),
        extra={"message_id": root_id},
    )
    log(f"[6-agent] Kanalga chiqdi — message_id {root_id}")


# ------------------------------------------------------------------
# Asosiy oqim
# ------------------------------------------------------------------
def run(force_now: bool = False, preview_only: bool = False) -> None:
    hh, mm = (int(x) for x in PUBLISH_TIME.split(":"))
    today = now()
    publish_at = today.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if publish_at < today:
        # workflow kechikib ishga tushdi — imkon qadar tez chiqaramiz
        publish_at = today + timedelta(minutes=PREVIEW_LEAD_MINUTES)
        log(f"[jadval] {PUBLISH_TIME} o'tib ketgan — yangi vaqt {publish_at:%H:%M}")

    preview_at = publish_at - timedelta(minutes=PREVIEW_LEAD_MINUTES)
    if force_now:
        preview_at = now()
        publish_at = now() + timedelta(minutes=PREVIEW_LEAD_MINUTES)

    log(f"[jadval] preview {preview_at:%H:%M} · publish {publish_at:%H:%M}")

    offset = tg.drain_updates()
    avoid: list[str] = []
    post = build_post(avoid)

    # preview vaqtigacha kutish
    wait = (preview_at - now()).total_seconds()
    if wait > 0:
        log(f"[jadval] preview vaqtigacha {int(wait)} soniya kutilmoqda")
        time.sleep(wait)

    round_no = 1
    deadline = publish_at

    while True:
        ids = send_preview(post, deadline, round_no)

        cq, offset = tg.poll_callback(
            offset=offset,
            deadline_ts=deadline.timestamp(),
            wanted_data=REDO_DATA,
            from_user=TELEGRAM_ADMIN_ID,
        )

        if cq is None:
            tg.edit_reply_markup(TELEGRAM_ADMIN_ID, ids["ctrl"])
            break  # tugma bosilmadi -> chiqaramiz

        # --- Qayta qilish bosildi ---
        tg.answer_callback(cq["id"], "Qabul qilindi. Yangi post tayyorlanmoqda...")
        tg.edit_reply_markup(TELEGRAM_ADMIN_ID, ids["ctrl"])

        if round_no > MAX_REDO:
            tg.send_message(TELEGRAM_ADMIN_ID,
                            f"⚠️ Qayta qilish limiti ({MAX_REDO}) tugadi. "
                            f"Oxirgi variant chiqariladi.")
            break

        avoid.append(post["topic"].get("topic", ""))
        tg.send_message(TELEGRAM_ADMIN_ID,
                        "⏳ Yangi post yaratilmoqda — 2-3 daqiqa...")
        round_no += 1
        try:
            post = build_post(avoid, attempt_label=f"{round_no}-variant")
        except Exception as e:
            log(f"[XATO] qayta yaratishda: {e}")
            tg.send_message(TELEGRAM_ADMIN_ID,
                            f"❌ Qayta yaratishda xato: <code>{e}</code>\n"
                            f"Oldingi variant chiqariladi.")
            break
        deadline = now() + timedelta(minutes=PREVIEW_LEAD_MINUTES)

    if preview_only:
        log("[6-agent] --preview-only — kanalga chiqarilmadi")
        return
    publish(post)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", action="store_true",
                    help="jadvalni kutmasdan hoziroq boshlash (test uchun)")
    ap.add_argument("--preview-only", action="store_true",
                    help="faqat preview yuborish, kanalga chiqarmaslik")
    args = ap.parse_args()

    try:
        run(force_now=args.now, preview_only=args.preview_only)
        return 0
    except Exception as e:
        tb = traceback.format_exc()
        log(f"[FATAL] {e}\n{tb}")
        try:
            tg.send_message(
                TELEGRAM_ADMIN_ID,
                f"❌ <b>Bugungi post chiqmadi</b>\n\n<code>{str(e)[:600]}</code>",
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
