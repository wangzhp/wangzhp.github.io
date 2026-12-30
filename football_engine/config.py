import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "football" / "data"
INPUT_FILE = ROOT / "football" / "input" / "official_matches.json"
API_TEAM_MAPPING_FILE = ROOT / "football" / "input" / "api_team_mapping.json"
OFFICIAL_URL = os.getenv("FOOTBALL_OFFICIAL_JSON_URL", "").strip()
SPORTTERY_AUTO_FETCH = os.getenv("FOOTBALL_SPORTTERY_AUTO_FETCH", "false").lower() in ("1", "true", "yes")
SPORTTERY_API_URL = "https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = (os.getenv("OPENAI_BASE_URL", "").strip() or "https://api.openai.com/v1").rstrip("/")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip() or "gpt-4.1-mini"
API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY", "").strip()
API_FOOTBALL_BASE = os.getenv("API_FOOTBALL_BASE", "https://v3.football.api-sports.io").rstrip("/")
API_FOOTBALL_MAX_CALLS = max(1, int(os.getenv("API_FOOTBALL_MAX_CALLS", "95")))
API_FOOTBALL_FETCH_ODDS = os.getenv("API_FOOTBALL_FETCH_ODDS", "false").lower() in ("1", "true", "yes")
MAX_GOALS = max(5, min(12, int(os.getenv("FOOTBALL_MAX_GOALS", "8"))))
# Dixon-Coles low-score correlation parameter. Negative values typically increase
# 0-0/1-1 mass relative to 0-1/1-0; keep conservative until walk-forward validation.
DIXON_COLES_RHO = max(-0.20, min(0.20, float(os.getenv("FOOTBALL_DIXON_COLES_RHO", "-0.08"))))
FOOTBALL_MARKET_WEIGHT = max(0.0, min(1.0, float(os.getenv("FOOTBALL_MARKET_WEIGHT") or "0.50")))
FOOTBALL_MIN_EV = max(-0.99, float(os.getenv("FOOTBALL_MIN_EV") or "0.03"))

SINA_ENABLED = os.getenv("FOOTBALL_SINA_ENABLED", "false").lower() in ("1", "true", "yes")
