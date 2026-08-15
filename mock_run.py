"""Soxta (mock) API bilan to'liq oqimni tekshirish. Hech qanday kalit kerak emas.

Ishga tushirish:  python tests/mock_run.py
Tekshiradi: agentlar zanjiri, QA qoidalari, preview -> tugma -> qayta qilish ->
chiqarish mantiqi, vaqt hisob-kitobi.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

os.environ.update({
    "TELEGRAM_BOT_TOKEN": "test:token",
    "TELEGRAM_CHANNEL": "@testchannel",
    "TELEGRAM_ADMIN_ID": "111",
    "GEMINI_API_KEY": "test",
    "ELEVENLABS_API_KEY": "",
    "PUBLISH_TIME": "19:45",
    "PREVIEW_LEAD_MINUTES": "10",
    "MAX_REDO": "2",
    "DRY_RUN": "0",
})

import gemini  # noqa: E402
import telegram_api as tg  # noqa: E402

GOOD_BODY = (
    "Ko'pchilik Claude'ga \"menga reja tuzib ber\" deb yozadi va javob quruq "
    "chiqqanidan hafsalasi pir bo'ladi.\n\n"
    "Muammo Claude'da emas. U sizning kim ekanligingizni bilmaydi.\n\n"
    "Bitta gap qo'shsangiz, javob butunlay o'zgaradi — o'zingiz haqingizda "
    "kontekst bering. Ya'ni kim uchun, qanday byudjet bilan, qaysi bozorda.\n\n"
    "Buni sinab ko'ring:\n\n"
    "<code>Men Toshkentda kichik gulchilik do'koni ochganman. Oyiga 3 mln so'm "
    "byudjetim bor. Shu sharoitga mos 1 oylik reja tuz.</code>\n\n"
    "Farqni o'zingiz ko'rasiz. Claude sehrgar emas — u siz tushuntirgan "
    "darajada yordam beradi."
)

_call_no = {"n": 0}


def fake_generate_json(prompt, system=None, search=False, temperature=0.9):
    if "mavzu qidiruvchi" in prompt:
        return {"topics": [
            {"topic": f"Claude'ga kontekst berish usuli #{_call_no['n']}",
             "why": "Javob sifati keskin oshadi",
             "key_facts": ["kontekst muhim", "misol kerak", "rol berish"],
             "freshness": "doimiy"},
            {"topic": "Claude'da uzun matnni qisqartirish",
             "why": "Vaqt tejaydi", "key_facts": ["a", "b"], "freshness": "doimiy"},
        ]}
    if "kopirayterisan" in prompt:
        _call_no["n"] += 1
        return {
            "title": f"Claude javoblari umumiy chiqyaptimi ({_call_no['n']})",
            "body": GOOD_BODY,
            "audio_script": ("Salom! Bugungi maslahat juda oddiy. Claude'ga savol "
                             "berayotganda o'zingiz haqingizda kontekst bering. "
                             "Kim ekanligingizni, qanday sharoitda ishlashingizni "
                             "yozing. Shunda javob sizga moslashadi va ancha "
                             "foydali chiqadi. Bugun bir marta sinab ko'ring."),
            "image_idea": "a glossy 3d speech bubble icon on a warm desk",
        }
    if "muharririsan" in prompt:
        return {"passed": True, "score": 9, "issues": [], "fixed_text": ""}
    raise AssertionError("kutilmagan prompt")


def fake_generate_image(prompt, out_path):
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 500)
    return p


gemini.generate_json = fake_generate_json
gemini.generate_image = fake_generate_image

# --- Telegram mock ---
SENT = []
_mid = {"n": 0}
REDO_PLAN = [True, False]  # 1-raundda tugma bosiladi, 2-raundda yo'q
_round = {"n": 0}


def _new_id():
    _mid["n"] += 1
    return _mid["n"]


tg.send_message = lambda chat_id, text, **kw: (
    SENT.append(("msg", chat_id, text[:60])) or {"message_id": _new_id()})
tg.send_photo = lambda chat_id, photo_path, caption=None, **kw: (
    SENT.append(("photo", chat_id, (caption or "")[:60])) or {"message_id": _new_id()})
tg.send_voice = lambda chat_id, voice_path, **kw: (
    SENT.append(("voice", chat_id, "")) or {"message_id": _new_id()})
tg.edit_reply_markup = lambda *a, **k: None
tg.answer_callback = lambda *a, **k: None
tg.drain_updates = lambda: 0


def fake_poll(offset, deadline_ts, wanted_data, from_user):
    i = _round["n"]
    _round["n"] += 1
    if i < len(REDO_PLAN) and REDO_PLAN[i]:
        return {"id": "cb1", "from": {"id": from_user}, "data": wanted_data}, offset
    return None, offset


tg.poll_callback = fake_poll

import agents  # noqa: E402
import main  # noqa: E402

main.tg = tg
main.agents = agents


def check(name, cond):
    print(f"  {'✅' if cond else '❌'} {name}")
    return cond


def main_test():
    print("\n=== 1. QA qattiq qoidalari ===")
    ok = True
    ok &= check("hashtag rad etiladi",
                any("Hashtag" in i for i in agents._hard_checks({"text": "a" * 300 + " #test"}, None)))
    ok &= check("markdown rad etiladi",
                any("Markdown" in i for i in agents._hard_checks({"text": "a" * 300 + " **qalin**"}, None)))
    ok &= check("uzun matn rad etiladi",
                any("uzun" in i for i in agents._hard_checks({"text": "a" * 1200}, None)))
    ok &= check("yopilmagan teg rad etiladi",
                any("yopilmagan" in i for i in agents._hard_checks({"text": "<b>" + "a" * 300}, None)))
    ok &= check("ruxsatsiz teg rad etiladi",
                any("ruxsat" in i.lower() for i in agents._hard_checks({"text": "<div>" + "a" * 300 + "</div>"}, None)))
    ok &= check("to'g'ri matn o'tadi",
                agents._hard_checks({"text": f"<b>Sarlavha</b>\n\n{GOOD_BODY}"}, None) == [])

    print("\n=== 2. JSON parser ===")
    ok &= check("kod bloki tozalanadi",
                gemini.parse_json('```json\n{"a": 1}\n```') == {"a": 1})
    ok &= check("matn ichidagi JSON topiladi",
                gemini.parse_json('Mana javob: {"a": 2} tamom') == {"a": 2})

    print("\n=== 3. Post yaratish zanjiri ===")
    post = main.build_post([])
    ok &= check("sarlavha bor", bool(post.get("title")))
    ok &= check("matn caption limitida", len(post["text"]) <= 1024)
    ok &= check("rasm yaratildi", post.get("image_path") is not None)
    ok &= check("audio yo'q (kalit yo'q) — post baribir tayyor",
                post.get("voice_path") is None)

    print("\n=== 4. To'liq oqim: preview -> qayta qilish -> chiqarish ===")
    SENT.clear()
    _round["n"] = 0
    main.run(force_now=True)

    previews = [s for s in SENT if s[1] == "111"]
    channel = [s for s in SENT if s[1] == "@testchannel"]
    ok &= check("2 ta preview yuborildi (1 + qayta qilingan)",
                len([s for s in previews if s[0] == "photo"]) == 2)
    ok &= check("kanalga aynan 1 marta chiqdi", len(channel) == 1)
    ok &= check("kanalga rasm+caption bilan chiqdi", channel[0][0] == "photo")

    print("\n=== 5. Tarix ===")
    import history
    h = history.load()
    ok &= check("tarixga yozildi", len(h) >= 1)
    ok &= check("mavzu saqlandi", bool(h[-1].get("topic")))

    print("\n" + ("=" * 50))
    print("HAMMASI O'TDI ✅" if ok else "XATOLAR BOR ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main_test())
