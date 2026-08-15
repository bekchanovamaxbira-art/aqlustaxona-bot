"""Chiqarilgan postlar tarixi — mavzu takrorlanmasligi uchun."""
import json
from datetime import datetime

from config import HISTORY_FILE

MAX_ENTRIES = 400


def load() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def titles(limit: int = 60) -> list[str]:
    return [e.get("title", "") for e in load()[-limit:] if e.get("title")]


def topics(limit: int = 60) -> list[str]:
    return [e.get("topic", "") for e in load()[-limit:] if e.get("topic")]


def add(topic: str, title: str, extra: dict | None = None) -> None:
    data = load()
    entry = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "topic": topic,
        "title": title,
    }
    if extra:
        entry.update(extra)
    data.append(entry)
    data = data[-MAX_ENTRIES:]
    HISTORY_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
