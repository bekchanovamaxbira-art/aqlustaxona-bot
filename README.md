# AQLUSTAXONA — Serverless Multi-Agent Educational Publishing Bot

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](requirements.txt)
[![GitHub Actions](https://img.shields.io/badge/Automation-GitHub%20Actions-2088FF.svg)](.github/workflows/daily_post.yml)

An open-source, zero-server 6-stage AI agent pipeline running natively on **GitHub Actions** to discover topics, draft educational posts, synthesize illustrations and voice audio, perform automated QA verification, and deliver admin human-in-the-loop (HITL) previews via Telegram before publishing — built to support Uzbek-language AI and developer education communities without paid cloud infrastructure.

---

# AQLUSTAXONA — avtomatik post boti

"Claude maslahatlar" rubrikasi uchun kunlik Telegram post: mavzu qidiruvi →
matn → rasm → audio → sifat nazorati → admin tasdig'i → kanalga chiqish.

Server kerak emas. Hammasi GitHub Actions'da, bepul ishlaydi.

---

## Qanday ishlaydi

| Vaqt (Toshkent) | Nima bo'ladi |
|---|---|
| 19:05 | Workflow uyg'onadi |
| 19:05–19:15 | **1-agent** Google'dan mavzu topadi → **2-agent** postni yozadi → **3-agent** rasm chizadi → **4-agent** audio yozadi → **5-agent** sifatni tekshiradi (o'tmasa 3 martagacha qayta yozdiradi) |
| 19:35 | Sizga shaxsiy chatga preview keladi: rasm + matn + audio + **🔄 Qayta qilish** tugmasi |
| 19:45 | Hech narsa bosmasangiz — **6-agent** postni kanalga chiqaradi |
| tugma bosilsa | Hammasi noldan qayta yaratiladi (boshqa mavzu), yangi preview keladi, yana 10 daqiqa kutiladi, keyin **19:45 o'tgan bo'lsa ham** kanalga chiqadi |

Chiqqan mavzular `data/history.json` ga yoziladi va takrorlanmaydi.

---

## O'rnatish — 6 qadam

### 1. Telegram bot yarating

1. Telegramda [@BotFather](https://t.me/BotFather) ga kiring
2. `/newbot` → nom va username bering
3. Sizga **token** beradi: `123456789:AAE...` — saqlab qo'ying

### 2. Botni kanalga admin qiling

Kanal → Administrators → Add Admin → botingizni tanlang →
**"Post Messages"** huquqini yoqing.

### 3. O'z ID'ingizni oling

[@userinfobot](https://t.me/userinfobot) ga `/start` yozing — `Id: 123456789` beradi.

> **Muhim:** botingizga ham bir marta `/start` yozing, aks holda u sizga
> preview yubora olmaydi.

### 4. Kalitlarni oling

| Kalit | Qayerdan |
|---|---|
| `GEMINI_API_KEY` | https://aistudio.google.com/apikey |
| `ELEVENLABS_API_KEY` | https://elevenlabs.io/app/settings/api-keys |
| `ELEVENLABS_VOICE_ID` | ElevenLabs → Voices → ovozni tanlang → ID nusxalang (ixtiyoriy) |

### 5. Repo yarating va fayllarni yuklang

```bash
git init
git add .
git commit -m "AQLUSTAXONA bot"
git branch -M main
git remote add origin https://github.com/FOYDALANUVCHI/aqlustaxona-bot.git
git push -u origin main
```

> Repo **public** bo'lsa GitHub Actions daqiqalari cheksiz bepul.
> Kalitlar Secrets ichida yashirin bo'ladi — kod ichida hech qachon ko'rinmaydi.

### 6. Secrets kiriting

Repo → **Settings → Secrets and variables → Actions → New repository secret**.
Quyidagilarni bittalab qo'shing:

```
TELEGRAM_BOT_TOKEN    = 123456789:AAE...
TELEGRAM_CHANNEL      = @aqlustaxona
TELEGRAM_ADMIN_ID     = 123456789
GEMINI_API_KEY        = AIza...
ELEVENLABS_API_KEY    = sk_...
ELEVENLABS_VOICE_ID   = (ixtiyoriy)
```

Tayyor. Ertaga 19:45 da birinchi post chiqadi.

---

## Birinchi testni hoziroq qilish

Repo → **Actions** → "Kunlik post — AQLUSTAXONA" → **Run workflow**:

- `run_now` = **true** (jadvalni kutmaydi)
- `preview_only` = **true** (kanalga chiqarmaydi, faqat sizga yuboradi)

2-3 daqiqada Telegramda preview ko'rasiz.

---

## Sozlash

### Uslubni o'zgartirish

`prompts/style_guide.md` — post uslubi, ohang, struktura, taqiqlar.
`prompts/image_style.md` — rasm uslubi.

**Kodga tegish shart emas** — shu ikki faylni tahrirlab commit qiling, tamom.

### Vaqt / rubrikani o'zgartirish

Repo → Settings → Secrets and variables → Actions → **Variables** bo'limi:

| Variable | Standart | Izoh |
|---|---|---|
| `PUBLISH_TIME` | `19:45` | Kanalga chiqish vaqti (Toshkent) |
| `PREVIEW_LEAD_MINUTES` | `10` | Preview necha daqiqa oldin kelsin |
| `RUBRIC` | `Claude maslahatlar` | Rubrika nomi |
| `MAX_REDO` | `5` | "Qayta qilish" maksimal necha marta |
| `DRY_RUN` | `0` | `1` = kanalga chiqmaydi (test rejimi) |
| `GEMINI_IMAGE_MODEL` | `gemini-2.5-flash-image` | Nano Banana Pro uchun: `gemini-3-pro-image-preview` |

`PUBLISH_TIME` ni o'zgartirsangiz, `.github/workflows/daily_post.yml` dagi cron'ni
ham to'g'rilang: chiqish vaqtidan **40 daqiqa oldin**, UTC'da.
Masalan 21:00 Toshkent → 20:20 Toshkent = `20 15 * * *`.

---

## Mahalliy ishga tushirish (test uchun)

```bash
pip install -r requirements.txt
cp .env.example .env      # va qiymatlarni to'ldiring
python src/main.py --now --preview-only
```

---

## Muammolar

| Belgi | Sabab / yechim |
|---|---|
| Preview kelmayapti | Botga `/start` yozmagansiz, yoki `TELEGRAM_ADMIN_ID` xato |
| `chat not found` | `TELEGRAM_CHANNEL` xato yoki bot kanalga admin qilinmagan |
| Audio yo'q | ElevenLabs kaliti/limiti tugagan. Post baribir rasm+matn bilan chiqadi |
| Rasm yo'q | Gemini rasm modeli hududda mavjud emas. Post matn bilan chiqadi |
| Post 5-10 daqiqa kech chiqdi | GitHub cron kechikishi. Cron vaqtini yana 15 daqiqa oldinga suring |
| "Qayta qilish" javob bermayapti | Tugmani faqat `TELEGRAM_ADMIN_ID` egasi bosa oladi |

---

## Fayllar

```
├── .github/workflows/daily_post.yml   Jadval va ishga tushirish
├── prompts/
│   ├── style_guide.md                 ← post uslubi (siz tahrirlaysiz)
│   └── image_style.md                 ← rasm uslubi (siz tahrirlaysiz)
├── src/
│   ├── main.py                        Oqim: vaqt, preview, tugma, chiqarish
│   ├── agents.py                      1-5 agentlar
│   ├── gemini.py                      Matn + rasm
│   ├── voice.py                       ElevenLabs + ogg
│   ├── telegram_api.py                Telegram klienti
│   ├── history.py                     Takrorlanmaslik
│   └── config.py                      Sozlamalar
└── data/history.json                  Chiqqan postlar tarixi
```
