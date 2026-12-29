import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "football" / "data"
INPUT_FILE = ROOT / "football" / "input" / "official_matches.json"
OFFICIAL_URL = os.getenv("FOOTBALL_OFFICIAL_JSON_URL", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = (os.getenv("OPENAI_BASE_URL", "").strip() or "https://api.openai.com/v1").rstrip("/")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip() or "gpt-4.1-mini"
MAX_GOALS = int(os.getenv("FOOTBALL_MAX_GOALS", "8"))
