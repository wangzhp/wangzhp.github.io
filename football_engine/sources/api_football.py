import hashlib
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime
from football_engine.config import API_FOOTBALL_KEY, API_FOOTBALL_BASE, API_FOOTBALL_MAX_CALLS, API_FOOTBALL_FETCH_ODDS, DATA_DIR

class ApiFootballClient:
    def __init__(self):
        self.enabled = bool(API_FOOTBALL_KEY)
        self.calls = 0
        self.max_calls = API_FOOTBALL_MAX_CALLS
        self.cache_dir = DATA_DIR.parent / ".cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.errors = []

    def get(self, endpoint, params, ttl_seconds=21600):
        if not self.enabled:
            return None
        query = urllib.parse.urlencode(sorted((k, str(v)) for k, v in params.items() if v is not None))
        cache_key = endpoint.strip("/").replace("/", "_") + "_" + hashlib.sha256(query.encode("utf-8")).hexdigest()[:20] + ".json"
        cache_path = self.cache_dir / cache_key
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if time.time() - cached.get("saved_at", 0) < ttl_seconds:
                    return cached.get("payload")
            except (ValueError, OSError):
                pass
        if self.calls >= self.max_calls:
            self.errors.append("已达到本次运行 API 请求预算")
            return None
        url = API_FOOTBALL_BASE + "/" + endpoint.strip("/") + ("?" + query if query else "")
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

def _venue_average(rows, venue):
    subset = [x for x in rows if x["venue"] == venue]
    if not subset:
        return None
    return {"matches": len(subset), "goals_for_avg": sum(x["scored"] for x in subset) / len(subset),
            "goals_against_avg": sum(x["conceded"] for x in subset) / len(subset)}

def _team_form(fixtures, team_id):
    rows = []
    for item in fixtures or []:
        fixture, teams, goals = item.get("fixture", {}), item.get("teams", {}), item.get("goals", {})
        home, away = teams.get("home", {}), teams.get("away", {})
        if goals.get("home") is None or goals.get("away") is None:
            continue
        is_home = str(home.get("id")) == str(team_id)
        if not is_home and str(away.get("id")) != str(team_id):
            continue
        scored = int(goals["home"] if is_home else goals["away"])
        conceded = int(goals["away"] if is_home else goals["home"])
        rows.append({"date": fixture.get("date", ""), "venue": "home" if is_home else "away",
                     "scored": scored, "conceded": conceded,
                     "opponent": away.get("name") if is_home else home.get("name"),
                     "result": "W" if scored > conceded else "D" if scored == conceded else "L"})
    rows.sort(key=lambda x: x["date"], reverse=True)
    recent = rows[:10]
    if not recent:
        return None
    last5 = recent[:5]
    return {"matches": len(recent), "goals_for_avg": sum(x["scored"] for x in recent) / len(recent),
            "goals_against_avg": sum(x["conceded"] for x in recent) / len(recent),
            "last5": "".join(x["result"] for x in last5),
            "points_last5": sum(3 if x["result"] == "W" else 1 if x["result"] == "D" else 0 for x in last5),
            "recent": last5, "home": _venue_average(recent, "home"), "away": _venue_average(recent, "away")}

def _head_to_head(fixtures, home_id, away_id):
    rows = []
    seen = set()
    for item in fixtures or []:
        fixture, teams, goals = item.get("fixture", {}), item.get("teams", {}), item.get("goals", {})
        home, away = teams.get("home", {}), teams.get("away", {})
        if {str(home.get("id")), str(away.get("id"))} != {str(home_id), str(away_id)}:
            continue
        if goals.get("home") is None or goals.get("away") is None:
            continue
        fixture_id = fixture.get("id")
        if fixture_id in seen:
            continue
        seen.add(fixture_id)
        is_home = str(home.get("id")) == str(home_id)
        h, a = int(goals["home"]), int(goals["away"])
        rows.append({"date": fixture.get("date"), "score": f"{h}:{a}",
                     "home_team": home.get("name"), "away_team": away.get("name"),
                     "home_team_is_current_home": is_home,
                     "current_teams_result": "W" if (h > a if is_home else a > h) else "D" if h == a else "L"})
    rows.sort(key=lambda x: x.get("date") or "", reverse=True)
    return rows[:5]

def _compact_injuries(rows):
    return [{"team": x.get("team", {}).get("name"), "player": x.get("player", {}).get("name"),
             "type": x.get("player", {}).get("type"), "reason": x.get("player", {}).get("reason")}
            for x in (rows or [])[:30]]

def _compact_lineups(rows):
    return [{"team": x.get("team", {}).get("name"), "formation": x.get("formation"),
             "coach": (x.get("coach") or {}).get("name"),
             "start_xi": [{"name": p.get("name"), "number": p.get("number"), "pos": p.get("pos")} for p in (x.get("startXI") or [])],
             "substitutes": [{"name": p.get("name"), "number": p.get("number")} for p in (x.get("substitutes") or [])]}
            for x in (rows or [])]

def _compact_odds(rows):
    output = []
    for fixture in rows or []:
        for bookmaker in fixture.get("bookmakers", [])[:5]:
            for bet in bookmaker.get("bets", []):
                if any(k in str(bet.get("name", "")).lower() for k in ("match winner", "1x2", "over/under")):
                    output.append({"bookmaker": bookmaker.get("name"), "market": bet.get("name"), "values": bet.get("values", [])})
    return output[:30]

def enrich_match(match, client):
    home_id, away_id = match.get("api_home_team_id"), match.get("api_away_team_id")
    if not client.enabled:
        return {"provider": "not_configured", "features_verified": False}
    if not home_id or not away_id:
        return {"provider": "api_football", "features_verified": False,
                "warning": "缺少 home_team_id / away_team_id 映射，未请求球队历史数据"}
    home_rows = client.get("fixtures", {"team": home_id, "last": 10}, ttl_seconds=21600)
    away_rows = client.get("fixtures", {"team": away_id, "last": 10}, ttl_seconds=21600)
    home_form, away_form = _team_form(home_rows, home_id), _team_form(away_rows, away_id)
    details = {"provider": "api_football", "features_verified": bool(home_form and away_form),
               "home_form": home_form, "away_form": away_form,
               "head_to_head": _head_to_head(home_rows, home_id, away_id)}
    if home_form and away_form:
        home_attack = (home_form["home"] or home_form)["goals_for_avg"]
        away_defence = (away_form["away"] or away_form)["goals_against_avg"]
        away_attack = (away_form["away"] or away_form)["goals_for_avg"]
        home_defence = (home_form["home"] or home_form)["goals_against_avg"]
        details["home_goal_expectation"] = max(0.2, min(3.5, home_attack * 0.55 + away_defence * 0.45))
        details["away_goal_expectation"] = max(0.2, min(3.5, away_attack * 0.55 + home_defence * 0.45))
    fixture_id = match.get("api_fixture_id")
    if not fixture_id:
        try:
            match_date = datetime.fromisoformat(match["kickoff"]).strftime("%Y-%m-%d")
            day_fixtures = client.get("fixtures", {"date": match_date, "timezone": "Asia/Shanghai"}, ttl_seconds=21600)
            for item in day_fixtures or []:
                teams = item.get("teams", {})
                if str((teams.get("home") or {}).get("id")) == str(home_id) and str((teams.get("away") or {}).get("id")) == str(away_id):
                    fixture_id = item.get("fixture", {}).get("id")
                    break
        except (ValueError, KeyError, TypeError):
            fixture_id = None
    details["api_fixture_id"] = fixture_id
    if fixture_id:
        details["injuries"] = _compact_injuries(client.get("injuries", {"fixture": fixture_id}, ttl_seconds=1800))
        details["lineups"] = _compact_lineups(client.get("fixtures/lineups", {"fixture": fixture_id}, ttl_seconds=600))
        if API_FOOTBALL_FETCH_ODDS:
            details["market_odds"] = _compact_odds(client.get("odds", {"fixture": fixture_id}, ttl_seconds=1800))
    details["request_count"] = client.calls
    if client.errors:
        details["provider_warnings"] = client.errors[-5:]
    return details
