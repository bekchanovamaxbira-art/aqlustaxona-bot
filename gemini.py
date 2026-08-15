"""Gemini API klienti — matn (Google Search bilan) va rasm (Nano Banana)."""
import base64
import json
import re
import time
import requests

from config import GEMINI_API_KEY, GEMINI_TEXT_MODEL, GEMINI_IMAGE_MODEL

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
TIMEOUT = 240


class GeminiError(RuntimeError):
    pass


def _post(model: str, body: dict) -> dict:
    url = f"{API_BASE}/{model}:generateContent"
    last_err = None
    for attempt in range(4):
        try:
            r = requests.post(
                url,
                params={"key": GEMINI_API_KEY},
                json=body,
                timeout=TIMEOUT,
                headers={"Content-Type": "application/json"},
            )
            if r.status_code == 200:
                return r.json()
            # 429 / 5xx — qayta urinish
            if r.status_code in (429, 500, 502, 503, 504):
                last_err = f"HTTP {r.status_code}: {r.text[:400]}"
                time.sleep(5 * (attempt + 1))
                continue
            raise GeminiError(f"Gemini HTTP {r.status_code}: {r.text[:600]}")
        except requests.RequestException as e:
            last_err = str(e)
            time.sleep(5 * (attempt + 1))
    raise GeminiError(f"Gemini so'rovi muvaffaqiyatsiz: {last_err}")


def _extract_text(resp: dict) -> str:
    try:
        parts = resp["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        raise GeminiError(f"Gemini javobida matn yo'q: {json.dumps(resp)[:600]}")
    out = "".join(p.get("text", "") for p in parts)
    if not out.strip():
        raise GeminiError("Gemini bo'sh matn qaytardi")
    return out.strip()


def generate_text(
    prompt: str,
    system: str | None = None,
    search: bool = False,
    temperature: float = 0.9,
    json_mode: bool = False,
) -> str:
    """Matn generatsiya qiladi. search=True bo'lsa Google Search bilan bog'lanadi."""
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 4096,
        },
        "safetySettings": [
            {"category": c, "threshold": "BLOCK_ONLY_HIGH"}
            for c in (
                "HARM_CATEGORY_HARASSMENT",
                "HARM_CATEGORY_HATE_SPEECH",
                "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                "HARM_CATEGORY_DANGEROUS_CONTENT",
            )
        ],
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if search:
        # Google Search grounding — JSON rejimi bilan birga ishlamaydi
        body["tools"] = [{"google_search": {}}]
    elif json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"

    return _extract_text(_post(GEMINI_TEXT_MODEL, body))


def generate_json(prompt: str, system: str | None = None, search: bool = False,
                  temperature: float = 0.9) -> dict | list:
    """JSON qaytaradigan so'rov. Kod bloklarini tozalaydi."""
    raw = generate_text(prompt, system=system, search=search,
                        temperature=temperature, json_mode=not search)
    return parse_json(raw)


def parse_json(raw: str):
    txt = raw.strip()
    # ```json ... ``` bloklarini olib tashlash
    fence = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
    if fence:
        txt = fence.group(1).strip()
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        # matn ichidan birinchi { ... } yoki [ ... ] ni topishga urinish
        for opener, closer in (("{", "}"), ("[", "]")):
            i, j = txt.find(opener), txt.rfind(closer)
            if i != -1 and j > i:
                try:
                    return json.loads(txt[i:j + 1])
                except json.JSONDecodeError:
                    continue
        raise GeminiError(f"JSON o'qib bo'lmadi:\n{raw[:600]}")


def generate_image(prompt: str, out_path) -> "Path":
    """Nano Banana orqali rasm generatsiya qilib, faylga saqlaydi."""
    from pathlib import Path
    out_path = Path(out_path)

    variants = [
        {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9"}},
        {"responseModalities": ["TEXT", "IMAGE"]},
        {},
    ]
    last_err = None
    for gen_cfg in variants:
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if gen_cfg:
            body["generationConfig"] = gen_cfg
        try:
            resp = _post(GEMINI_IMAGE_MODEL, body)
        except GeminiError as e:
            last_err = e
            continue

        for part in resp.get("candidates", [{}])[0].get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                out_path.write_bytes(base64.b64decode(inline["data"]))
                return out_path
        last_err = GeminiError("Javobda rasm topilmadi")

    raise GeminiError(f"Rasm generatsiya qilinmadi: {last_err}")
