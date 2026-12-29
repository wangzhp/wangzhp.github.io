"""Optional Sina JZQ data adapter.

Sina is a secondary, unofficial data source. It is opt-in and never replaces
the official Sporttery match list or official odds when those are available.
"""
import hashlib
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from football_engine.config import SINA_ENABLED, DATA_DIR

API_URL = "https://mix.lottery.sina.com.cn/gateway/index/entry"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Referer": "https://lottery.sina.com.cn/",
    "Accept": "application/json, text/plain, */*",
}


class SinaClient:
    def __init__(self):
        self.enabled = SINA_ENABLED
        self.requests_used = 0
        self.errors = []
        self.cache_dir = DATA_DIR.parent / ".cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch_day(self, day, settled=False):
        if not self.enabled:
            return []
        key = hashlib.sha256(f"{day}|{int(settled)}".encode("utf-8")).hexdigest()[:20]
        cache_path = self.cache_dir / f"sina_{key}.json"
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if time.time() - cached.get("saved_at", 0) < 900:
                    return cached.get("rows", [])
            except (ValueError, OSError):
                pass
        params = {
            "format": "json", "__caller__": "web", "__version__": "1.0.0",
            "__verno__": "1", "cat1": "jczqMatches", "gameTypes": "spf",
            "date": str(day), "isPrized": "1" if settled else "",
            "isAll": "1", "dpc": "1",
        }
        url = API_URL + "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers=HEADERS)
        self.requests_used += 1
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = json.loads(response.read().decode("utf-8"))
            rows = payload.get("result", {}).get("data", [])
            if not isinstance(rows, list):
                raise ValueError("Sina response result.data is not a list")
            cache_path.write_text(json.dumps({"saved_at": time.time(), "rows": rows}, ensure_ascii=False), encoding="utf-8")
            return rows
        except Exception as exc:
            self.errors.append(f"{day} settled={settled}: {type(exc).__name__}: {exc}")
            return []

    @staticmethod
    def _find(rows, match):
        match_no = str(match.get("match_no", "")).strip()
        home = str(match.get("home_team", "")).strip()
        away = str(match.get("away_team", "")).strip()
        exact_no = [r for r in rows if str(r.get("matchNo", "")).strip() == match_no]
        if len(exact_no) == 1:
            return exact_no[0]
        exact_teams = [r for r in rows if str(r.get("team1", "")).strip() == home
                       and str(r.get("team2", "")).strip() == away]
        return exact_teams[0] if len(exact_teams) == 1 else None

    def enrich(self, match):
        if not self.enabled:
            return {}
        try:
            kickoff = datetime.fromisoformat(str(match["kickoff"]).replace("Z", "+00:00"))
            day = kickoff.date().isoformat()
        except (KeyError, TypeError, ValueError):
            return {"sina_warning": "无法解析赛事日期，跳过新浪数据匹配。"}
        rows = self.fetch_day(day, settled=False)
        row = self._find(rows, match)
        result = {"sina_provider": "sina", "sina_match_found": bool(row)}
        if row:
            parts = str(row.get("spf", "")).split(",")
            if len(parts) >= 3:
                try:
                    values = [float(x) for x in parts[:3]]
                    if all(x > 1 for x in values):
                        result["sina_odds"] = {
                            "home": values[0], "draw": values[1], "away": values[2],
                            "source": "sina_jczq", "captured_at": datetime.now(timezone.utc).isoformat(),
                        }
                except (TypeError, ValueError):
                    result["sina_warning"] = "新浪胜平负赔率格式无法解析。"
        if kickoff.astimezone(timezone.utc) < datetime.now(timezone.utc):
            settled_rows = self.fetch_day(day, settled=True)
            settled = self._find(settled_rows, match)
            if settled and settled.get("score1") not in (None, "") and settled.get("score2") not in (None, ""):
                try:
                    result["sina_verified_result"] = {
                        "home": int(settled["score1"]), "away": int(settled["score2"]),
                        "source": "sina_settled_feed", "verified": True,
                    }
                except (TypeError, ValueError):
                    pass
        return result
