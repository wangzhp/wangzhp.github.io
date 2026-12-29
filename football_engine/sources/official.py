import json
import urllib.request
from football_engine.config import INPUT_FILE, OFFICIAL_URL

def _load_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "wangzhp-football-assistant/2.0"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def load_matches():
    if OFFICIAL_URL:
        payload = _load_url(OFFICIAL_URL)
    elif INPUT_FILE.exists():
        payload = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    else:
        return []
    rows = payload if isinstance(payload, list) else payload.get("matches", [])
    if not isinstance(rows, list):
        raise ValueError("官方赛事 JSON 必须是数组或包含 matches 数组")
    result, seen = [], set()
    for raw in rows:
        required = ("id", "match_no", "league", "kickoff", "home_team", "away_team")
        missing = [key for key in required if not raw.get(key)]
        if missing:
            raise ValueError("赛事记录缺少字段: " + ", ".join(missing))
        if raw.get("source") != "sporttery_official":
            raise ValueError(f"{raw['id']} 未标记为 sporttery_official，拒绝作为官方竞彩赛事")
        match_id = str(raw["id"])
        if match_id in seen:
            raise ValueError(f"官方赛事 ID 重复: {match_id}")
        seen.add(match_id)
        odds = raw.get("odds") if isinstance(raw.get("odds"), dict) else {}
        result_data = raw.get("result") if isinstance(raw.get("result"), dict) else None
        result.append({
            "id": match_id, "match_no": str(raw["match_no"]), "league": str(raw["league"]),
            "kickoff": str(raw["kickoff"]), "home_team": str(raw["home_team"]),
            "away_team": str(raw["away_team"]), "home_team_id": raw.get("home_team_id"),
            "away_team_id": raw.get("away_team_id"), "api_fixture_id": raw.get("api_fixture_id"),
            "handicap": float(raw.get("handicap", 0) or 0), "status": str(raw.get("status", "OPEN")).upper(),
            "odds": odds, "source": "sporttery_official", "source_url": raw.get("source_url", ""),
            "result": result_data, "data_quality": raw.get("data_quality", "official_import")
        })
    return result
