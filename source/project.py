"""Configuration and resource paths for the standalone paper edition."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import json
import sys

VERSION = "1.2.1"
RESOURCE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
ROOT = Path(sys.executable).resolve().parent.parent if getattr(sys, "frozen", False) else RESOURCE
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
DEFAULTS = {
    "theme": "midnight",
    "mode": "local",
    "api_url": "",
    "api_model": "",
    "json_mode": True,
    "review_task": "polish",
    "journal_tier": "q1",
    "review_lang": "bilingual",
    "vision_enabled": False,
}


def load_settings():
    path = DATA / "settings.json"
    if not path.exists():
        return DEFAULTS.copy()
    try:
        return DEFAULTS | json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("无法读取 AGEssay 设置，请检查 data/settings.json。") from exc


def save_settings(settings):
    DATA.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=DATA, suffix=".tmp", delete=False, mode="w", encoding="utf-8") as stream:
        temporary = Path(stream.name)
        json.dump({key: settings[key] for key in DEFAULTS}, stream, ensure_ascii=False, indent=2)
    try:
        temporary.replace(DATA / "settings.json")
    finally:
        temporary.unlink(missing_ok=True)
