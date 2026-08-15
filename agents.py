"""6 ta agent: mavzu qidiruvchi, kopirayter, dizayner, ovoz, QA, publisher."""
import html
import re
from pathlib import Path

import gemini
import history
import voice as voice_mod
from config import (BUILD_DIR, PROMPTS_DIR, RUBRIC, TARGET_MAX_CHARS,
                    TARGET_MIN_CHARS, CAPTION_LIMIT)

STYLE_GUIDE = (PROMPTS_DIR / "style_guide.md").read_text(encoding="utf-8")
IMAGE_STYLE = (PROMPTS_DIR / "image_style.md").read_text(encoding="utf-8")

ALLOWED_TAGS = {"b", "i", "u", "s", "code", "pre", "a"}


# ============================================================
# 1-AGENT — Mavzu qidiruvchi
# ============================================================
def find_topic(avoid: list[str] | None = None) -> dict:
    avoid = avoid or []
    avoid_block = "\n".join(f"- {t}" for t in (history.topics() + avoid)) or "(hozircha bo'sh)"

    prompt = f"""Sen "{RUBRIC}" rubrikasi uchun mavzu qidiruvchi tadqiqotchisan.

Vazifa: Google qidiruvidan foydalanib, Claude (Anthropic'ning AI yordamchisi) bilan
ishlash bo'yicha AMALIY, YANGI va MUTLAQ BOSHLOVCHILAR uchun foydali 5 ta mavzu top.

Mavzu quyidagilardan biri bo'lishi mumkin:
- Claude'dan yaxshiroq javob olish usuli
- Claude'ning kam ma'lum, lekin oddiy foydalanuvchiga foydali imkoniyati
- Boshlovchilar qiladigan tipik xato va uni tuzatish
- Kundalik hayotda Claude'ni qo'llashning aniq stsenariysi (ish, o'qish, uy)
- Claude'dagi yangi funksiya (agar so'nggi oylarda chiqqan bo'lsa)

QAT'IY TALABLAR:
- Mavzu bugungi kunda haqiqatan mavjud bo'lgan imkoniyatga asoslansin. To'qima yo'q.
- Dasturchilar uchun texnik mavzular EMAS (API, kod, SDK, terminal) — oddiy odam uchun.
- Quyidagi mavzular ALLAQACHON chiqqan, ularni va ularga juda yaqin mavzularni BERMA:
{avoid_block}

Javobni FAQAT quyidagi JSON ko'rinishida ber, boshqa hech narsa yozma:
{{
  "topics": [
    {{
      "topic": "mavzu nomi (o'zbekcha, 4-9 so'z)",
      "why": "nega boshlovchiga foydali (1 gap, o'zbekcha)",
      "key_facts": ["tekshirilgan aniq fakt yoki qadam 1", "fakt 2", "fakt 3"],
      "freshness": "yangi" yoki "doimiy"
    }}
  ]
}}"""

    data = gemini.generate_json(prompt, search=True, temperature=1.0)
    topics = data.get("topics") if isinstance(data, dict) else data
    if not topics:
        raise RuntimeError("1-agent: mavzu topilmadi")

    seen = {t.lower().strip() for t in history.topics() + avoid}
    for t in topics:
        if t.get("topic", "").lower().strip() not in seen:
            print(f"[1-agent] Mavzu: {t['topic']}")
            return t
    print(f"[1-agent] Barchasi takror — birinchisi olindi: {topics[0]['topic']}")
    return topics[0]


# ============================================================
# 2-AGENT — Kopirayter
# ============================================================
def write_post(topic: dict, feedback: str | None = None) -> dict:
    facts = "\n".join(f"- {f}" for f in topic.get("key_facts", []))
    fb = f"\n\nOLDINGI URINISH RAD ETILDI. Sabab:\n{feedback}\nBu xatolarni takrorlama." if feedback else ""

    prompt = f"""Sen "AQLUSTAXONA" Telegram kanalining kopirayterisan.

## KANAL USLUBI (qat'iy amal qil)
{STYLE_GUIDE}

## BUGUNGI MAVZU
{topic.get('topic')}

Nega foydali: {topic.get('why', '')}

Tayanch faktlar:
{facts}
{fb}

## VAZIFA
Shu mavzuda bitta Telegram post yoz.

Talablar:
- {TARGET_MIN_CHARS}-{TARGET_MAX_CHARS} belgi (HTML teglar bilan birga)
- O'zbek tili, lotin yozuvi, to'g'ri apostrof (o', g')
- Faqat <b>, <i>, <code> teglari. Markdown YO'Q.
- Hashtag YO'Q. Emoji eng ko'pi 1 ta.
- Ichida Claude'ga yoziladigan aniq namuna matn (prompt) bo'lsin, <code> ichida
- Mutlaq boshlovchi tushunadigan tilda
- Yakunida bugun qilib ko'rish mumkin bo'lgan aniq harakat

Javobni FAQAT quyidagi JSON ko'rinishida ber:
{{
  "title": "sarlavha (nuqtasiz, emojisiz)",
  "body": "postning qolgan qismi, HTML teglar bilan, \\n\\n abzas ajratgichi bilan",
  "audio_script": "audio uchun matn: postning mazmuni, jonli og'zaki o'zbek tilida, 60-90 so'z, HTML tegsiz, kod namunasisiz",
  "image_idea": "rasm uchun asosiy vizual g'oya, ingliz tilida, 1 gap"
}}"""

    data = gemini.generate_json(prompt, temperature=0.95)
    title = _clean(data.get("title", ""))
    body = _clean(data.get("body", ""))
    if not title or not body:
        raise RuntimeError("2-agent: bo'sh post qaytdi")

    post = {
        "title": title,
        "body": body,
        "audio_script": _strip_tags(data.get("audio_script", "")).strip(),
        "image_idea": data.get("image_idea", topic.get("topic", "")),
    }
    post["text"] = f"<b>{title}</b>\n\n{body}"
    print(f"[2-agent] Post yozildi — {len(post['text'])} belgi")
    return post


# ============================================================
# 3-AGENT — Dizayner (Nano Banana)
# ============================================================
def make_image(post: dict) -> Path | None:
    img_prompt = f"""{IMAGE_STYLE}

---

Generate one image for a Telegram post.

Post subject: {post.get('image_idea')}
Post headline (do NOT render any text in the image): {post.get('title')}

Follow the style rules above exactly: realistic softly-blurred background,
one glossy 3D icon in the foreground, warm terracotta accent (#D97757),
16:9 horizontal, absolutely no text, letters, numbers or logos anywhere."""

    out = BUILD_DIR / "post.png"
    try:
        path = gemini.generate_image(img_prompt, out)
        print(f"[3-agent] Rasm tayyor — {path.stat().st_size // 1024} KB")
        return path
    except Exception as e:
        print(f"[3-agent] XATO: {e}")
        return None


# ============================================================
# 4-AGENT — Ovoz (ElevenLabs)
# ============================================================
def make_voice(post: dict) -> Path | None:
    script = post.get("audio_script") or _strip_tags(post["text"])
    script = re.sub(r"\s+", " ", script).strip()
    if len(script) < 40:
        print("[4-agent] Audio matni juda qisqa — o'tkazib yuborildi")
        return None
    return voice_mod.synthesize(script, BUILD_DIR)


# ============================================================
# 5-AGENT — Sifat nazorati
# ============================================================
def review(post: dict, topic: dict, image_path: Path | None) -> dict:
    hard = _hard_checks(post, image_path)
    if hard:
        print(f"[5-agent] Texnik xato: {hard}")
        return {"passed": False, "issues": hard, "source": "texnik"}

    prompt = f"""Sen "AQLUSTAXONA" kanalining qat'iy muharririsan.

## KANAL USLUBI
{STYLE_GUIDE}

## TEKSHIRILAYOTGAN POST
Mavzu: {topic.get('topic')}

---
{post['text']}
---

## VAZIFA
Postni quyidagi mezonlar bo'yicha tekshir:
1. Uslub qo'llanmasiga mos keladimi (struktura, ohang, emoji/hashtag qoidalari)
2. Til to'g'rimi — o'zbek lotin, apostroflar, grammatika, rus so'zlari yo'qmi
3. Mutlaq boshlovchi tushunadimi — izohsiz atama qolmaganmi
4. Faktlar to'g'rimi — Claude'ning haqiqiy imkoniyatlari haqidami, to'qima yo'qmi
5. Aniq foyda bormi — o'quvchi bugun nimadir qila oladimi
6. Faqat <b>, <i>, <code> teglari ishlatilganmi, Markdown qolmaganmi

Talabchan bo'l, lekin adolatli. Kichik uslubiy nuqson uchun rad etma —
faqat jiddiy muammo bo'lsa rad et.

Javobni FAQAT JSON ko'rinishida ber:
{{
  "passed": true yoki false,
  "score": 1-10 oralig'ida son,
  "issues": ["muammo 1", "muammo 2"],
  "fixed_text": "agar faqat kichik tahrir kerak bo'lsa — to'liq tuzatilgan post matni (sarlavha <b> tegida). Aks holda bo'sh satr."
}}"""

    try:
        v = gemini.generate_json(prompt, temperature=0.3)
    except Exception as e:
        print(f"[5-agent] Tekshiruv xatosi ({e}) — post o'tkazildi")
        return {"passed": True, "issues": [], "score": 0, "source": "xato"}

    passed = bool(v.get("passed"))
    issues = v.get("issues") or []
    fixed = _clean(v.get("fixed_text") or "")

    # Kichik tahrir taklif qilingan bo'lsa — qabul qilamiz
    if fixed and len(fixed) <= CAPTION_LIMIT and not _hard_checks({"text": fixed}, image_path):
        if fixed != post["text"]:
            print("[5-agent] Matn tahrirlandi")
            post["text"] = fixed
            m = re.search(r"<b>(.*?)</b>", fixed, re.S)
            if m:
                post["title"] = _strip_tags(m.group(1)).strip()
        passed = True

    print(f"[5-agent] {'O`TDI' if passed else 'RAD ETILDI'} "
          f"(ball: {v.get('score', '-')}) {issues if issues else ''}")
    return {"passed": passed, "issues": issues, "score": v.get("score"),
            "source": "muharrir"}


def _hard_checks(post: dict, image_path: Path | None) -> list[str]:
    issues = []
    text = post.get("text", "")
    if not text.strip():
        issues.append("Post matni bo'sh")
        return issues
    if len(text) > CAPTION_LIMIT:
        issues.append(f"Matn juda uzun: {len(text)} belgi (limit {CAPTION_LIMIT})")
    if len(text) < 200:
        issues.append(f"Matn juda qisqa: {len(text)} belgi")
    if "#" in text:
        issues.append("Hashtag ishlatilgan")
    if re.search(r"\*\*|^##\s|^\* ", text, re.M):
        issues.append("Markdown belgilari qolgan")
    for tag in re.findall(r"</?([a-zA-Z]+)[^>]*>", text):
        if tag.lower() not in ALLOWED_TAGS:
            issues.append(f"Ruxsat etilmagan HTML teg: <{tag}>")
            break
    if not _tags_balanced(text):
        issues.append("HTML teglar yopilmagan")
    if image_path is not None and not Path(image_path).exists():
        issues.append("Rasm fayli topilmadi")
    return issues


def _tags_balanced(text: str) -> bool:
    stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z]+)[^>]*?(/?)>", text):
        closing, name, selfclose = m.group(1), m.group(2).lower(), m.group(3)
        if selfclose:
            continue
        if closing:
            if not stack or stack.pop() != name:
                return False
        else:
            stack.append(name)
    return not stack


def _clean(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"^```(?:html)?\s*|\s*```$", "", s).strip()
    s = s.replace("**", "").replace("’", "'").replace("‘", "'")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s


def _strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or ""))
