import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from football_engine.config import API_FOOTBALL_KEY, API_FOOTBALL_BASE, API_FOOTBALL_MAX_CALLS, DATA_DIR

class ApiFootballClient:
    """Optional API-Football v3 client with disk cache and a strict per-run request budget."""
    def __init__(self):
        self.enabled = bool(API_FOOTBALL_KEY)
        self.calls = 0
        self.cache_dir = DATA_DIR / "provider_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.errors = []

    def get(self, endpoint, params, ttl_seconds=21600):
        if not self.enabled:
            return None
        query = urllib.parse.urlencode(sorted((k, str(v)) for k, v in params.items() if v is not None))
        cache_key = (endpoint.strip("/").replace("/", "_") + "_" + str(abs(hash(query)))) + ".json"
        cache_path = self.cache_dir / cache_key
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                age = time.time() - cached.get("saved_at", 0)
                if age < ttl_seconds:
                    return cached.get("payload")
            except (ValueError, OSError):
                pass
        if self.calls >= API_FOOTBALL_MAX_CALLS:
            self.errors.append("已达到本次运行 API 请求预算")
            return None
        url = API_FOOTBALL_BASE.rstrip("/") + "/" + endpoint.strip("/") + ("?" + query if query else "")
        req = urllib.request.Request(url, headers={"x-apisports-key": API_FOOTBALL_KEY, "User-Agent": "football-ai-assistant/2.0"})
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                data = json.loads(response.read().decode("utf-8"))
            if data.get("errors"):
                self.errors.append(str(data["errors"]))
                return None
            payload = data.get("response", [])
            cache_path.write_text(json.dumps({"saved_at": time.time(), "payload": payload}, ensure_ascii=False), encoding="utf-8")
            return payload
        except Exception as exc:
            self.errors.append(endpoint + ": " + str(exc))
            return None

def _team_form(fixtures, team_id):
    rows = []
    for item in fixtures or []:
        fixture = item.get("fixture", {})
        teams = item.get("teams", {})
        goals = item.get("goals", {})
        home = teams.get("home", {})
        away = teams.get("away", {})
        if goals.get("home") is None or goals.get("away") is None:
            continue
        is_home = str(home.get("id")) == str(team_id)
        if not is_home and str(away.get("id")) != str(team_id):
            continue
        scored = goals["home"] if is_home else goals["away"]
        conceded = goals["away"] if is_home else goals["home"]
        rows.append({"date": fixture.get("date", ""), "venue": "home" if is_home else "away",
                     "scored": int(scored), "conceded": int(conceded),
                     "opponent": away.get("name") if is_home else home.get("name"),
                     "result": "W" if scored > conceded else "D" if scored == conceded else "L"})
    rows.sort(key=lambda x: x["date"], reverse=True)
    recent = rows[:10]
    if not recent:
        return None
    n = len(recent)
    return {
        "matches": n, "goals_for_avg": sum(x["scored"] for x in recent) / n,
        "goals_against_avg": sum(x["conceded"] for x in recent) / n,
        "last5": "".join(x["result"] for x in recent[:5]),
        "points_last5": sum(3 if x["result"] == "W" else 1 if x["result"] == "D" else 0 for x in recent[:5]),
        "recent": recent[:5],
        "home": _venue_average(recent, "home"), "away": _venue_average(recent, "away")
    }

def _venue_average(rows, venue):
    subset = [x for x in rows if x["venue"] == venue]
    if not subset:
        return None
    return {"matches": len(subset), "goals_for_avg": sum(x["scored"] for x in subset) / len(subset),
            "goals_against_avg": sum(x["conceded"] for x in subset) / len(subset)}

def enrich_match(match, client):
    home_id, away_id = match.get("home_team_id"), match.get("away_team_id")
    if not client.enabled:
        return {"provider": "not_configured", "features_verified": False}
    if not home_id or not away_id:
        return {"provider": "api_football", "features_verified": False,
                "warning": "缺少 home_team_id / away_team_id 映射，未请求球队历史数据"}
    home_rows = client.get("fixtures", {"team": home_id, "last": 10}, ttl_seconds=21600)
    away_rows = client.get("fixtures", {"team": away_id, "last": 10}, ttl_seconds=21600)
    home_form, away_form = _team_form(home_rows, home_id), _team_form(away_rows, away_id)
    details = {"provider": "api_football", "features_verified": bool(home_form and away_form),
               "home_form": home_form, "away_form": away_form, "request_count": client.calls}
    if home_form and away_form:
        home_attack = (home_form["home"] or home_form)["goals_for_avg"]
        away_defence = (away_form["away"] or away_form)["goals_against_avg"]
        away_attack = (away_form["away"] or away_form)["goals_for_avg"]
        home_defence = (home_form["home"] or home_form)["goals_against_avg"]
        details["home_xg"] = max(0.2, min(3.5, (home_attack * 0.55 + away_defence * 0.45)))
        details["away_xg"] = max(0.2, min(3.5, (away_attack * 0.55 + home_defence * 0.45)))
    fixture_id = match.get("api_fixture_id")
    if fixture_id:
        injuries = client.get("injuries", {"fixture": fixture_id}, ttl_seconds=1800)
        lineups = client.get("fixtures/lineups", {"fixture": fixture_id}, ttl_seconds=600)
        odds = client.get("odds", {"fixture": fixture_id}, ttl_seconds=1800)
        details["injuries"] = _compact_injuries(injuries)
        details["lineups"] = _compact_lineups(lineups)
        details["market_odds"] = _compact_odds(odds)
    details["request_count"] = client.calls
    if client.errors:
        details["provider_warnings"] = client.errors[-5:]
    return details

def _compact_injuries(rows):
    return [{"team": x.get("team", {}).get("name"), "player": x.get("player", {}).get("name"),
             "reason": x.get("player", {}).get("type"), "status": x.get("player", {}).get("reason")}
            for x in (rows or [])[:30]]

def _compact_lineups(rows):
    output = []
    for team in rows or []:
        output.append({"team": team.get("team", {}).get("name"), "formation": team.get("formation"),
                       "coach": (team.get("coach") or {}).get("name"),
                       "start_xi": [{"name": p.get("name"), "number": p.get("number"), "pos": p.get("pos")}
                                    for p in (team.get("startXI") or [])],
                       "substitutes": [{"name": p.get("name"), "number": p.get("number")}
                                       for p in (team.get("substitutes") or [])]})
    return output

def _compact_odds(rows):
    output = []
    for fixture in rows or []:
        for bookmaker in fixture.get("bookmakers", [])[:5]:
            for bet in bookmaker.get("bets", []):
                if any(k in str(bet.get("name", "")).lower() for k in ("match winner", "1x2", "over/under")):
                    output.append({"bookmaker": bookmaker.get("name"), "market": bet.get("name"),
                                   "values": bet.get("values", [])})
    return output[:30]
