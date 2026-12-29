import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from football_engine.config import INPUT_FILE, API_TEAM_MAPPING_FILE, OFFICIAL_URL, SPORTTERY_AUTO_FETCH, SPORTTERY_API_URL

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

def _load_url(url, official=False):
    headers = {"User-Agent": UA if official else "football-ai-assistant/2.0",
               "Accept": "application/json, text/plain, */*"}
    if official:
        headers["Referer"] = "https://m.sporttery.cn/"
        headers["Accept-Language"] = "zh-CN,zh;q=0.9"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def _odds_for(pool):
    if not isinstance(pool, dict):
        return {}
    result = {}
    trends = {}
    for key, value in pool.items():
        if key.endswith("f") and key[:-1] in pool:
            trends[key[:-1]] = {"1": "up", "0": "flat", "-1": "down"}.get(str(value), "unknown")
        if key.endswith("f") or key in ("goalLine", "goalLineValue", "updateDate", "updateTime", "id"):
            continue
        try:
            odd = float(value)
        except (TypeError, ValueError):
            continue
        if odd > 1:
            result[key] = odd
    if pool.get("goalLineValue") not in (None, ""):
        result["goalLine"] = float(pool["goalLineValue"])
    if trends:
        result["trends"] = trends
    if pool.get("updateTime"):
        result["updateTime"] = pool["updateTime"]
    return result

def _as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "y", "selling", "sale")


def _normalize_sporttery(payload):
    if payload.get("success") is False or not isinstance(payload.get("value"), dict):
        raise ValueError("竞彩网接口返回失败或数据结构不匹配: " + str(payload.get("errorMessage", "")))
    groups = payload["value"].get("matchInfoList", [])
    if not isinstance(groups, list):
        raise ValueError("竞彩网 matchInfoList 不是数组")
    matches = []
    weekday_map = {"周一": 0, "周二": 1, "周三": 2, "周四": 3, "周五": 4, "周六": 5, "周日": 6}
    for group in groups:
        business_date = str(group.get("businessDate") or "")
        for raw in group.get("subMatchList", []):
            match_no = str(raw.get("matchNumStr") or raw.get("matchNum") or "")
            league = raw.get("leagueAllName") or raw.get("leagueAbbName") or raw.get("leagueName") or ""
            home = raw.get("homeTeamAllName") or raw.get("homeTeamAbbName") or raw.get("homeTeamName") or ""
            away = raw.get("awayTeamAllName") or raw.get("awayTeamAbbName") or raw.get("awayTeamName") or ""
            match_date = str(raw.get("matchDate") or business_date)
            match_time = str(raw.get("matchTime") or "")
            if not all((match_no, league, home, away, match_date)):
                continue
            try:
                base_date = datetime.strptime(business_date, "%Y-%m-%d").date() if business_date else datetime.strptime(match_date, "%Y-%m-%d").date()
                for weekday, weekday_num in weekday_map.items():
                    if weekday in match_no:
                        match_date_for_id = (base_date + timedelta(days=(weekday_num - base_date.weekday()) % 7)).isoformat()
                        break
                else:
                    match_date_for_id = match_date
            except ValueError:
                match_date_for_id = match_date
            match_id = raw.get("matchId") or raw.get("tiCaiId") or f"{match_date_for_id}_{match_no}"
            pools = {name: _odds_for(raw.get(name)) for name in ("had", "hhad", "crs", "ttg", "hafu")}
            had, hhad = pools["had"], pools["hhad"]
            status_raw = str(raw.get("matchStatus") or raw.get("showSellStatus") or "").strip().lower()
            status = "OPEN" if status_raw in ("selling", "sale", "1", "true", "在售", "销售中") else "CLOSED" if status_raw in ("closed", "stop", "停售", "2", "0") else status_raw.upper() or "UNKNOWN"
            matches.append({
                "id": str(match_id), "sporttery_match_id": str(raw.get("tiCaiId") or raw.get("matchId") or match_id),
                "match_no": match_no, "league": str(league),
                "kickoff": match_date + ("T" + match_time if match_time else "T00:00:00") + "+08:00",
                "home_team": str(home), "away_team": str(away),
                "sporttery_home_team_id": raw.get("homeTeamId"), "sporttery_away_team_id": raw.get("awayTeamId"),
                "api_home_team_id": None, "api_away_team_id": None, "api_fixture_id": None,
                "handicap": float(hhad.get("goalLine", 0) or 0), "status": status,
                "odds": {"home": had.get("h"), "draw": had.get("d"), "away": had.get("a"),
                         "source": "sporttery_official", "updated_at": had.get("updateTime"), "trends": had.get("trends", {})},
                "official_markets": pools,
                "betting_single": _as_bool(raw.get("bettingSingle") if raw.get("bettingSingle") is not None else had.get("single")),
                "betting_all_up": _as_bool(raw.get("bettingAllUp")),
                "source": "sporttery_official",
                "source_url": "https://www.sporttery.cn/",
                "data_quality": "live_official_api", "result": None
            })
    return matches

def load_matches():
    if OFFICIAL_URL:
        payload = _load_url(OFFICIAL_URL)
        rows = payload if isinstance(payload, list) else payload.get("matches", [])
    elif SPORTTERY_AUTO_FETCH:
        query = urllib.parse.urlencode({"channel": "c"})
        payload = _load_url(SPORTTERY_API_URL + "?" + query, official=True)
        rows = _normalize_sporttery(payload)
    elif INPUT_FILE.exists():
        payload = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
        rows = payload if isinstance(payload, list) else payload.get("matches", [])
    else:
        return []
    if not isinstance(rows, list):
        raise ValueError("官方赛事 JSON 必须是数组或包含 matches 数组")
    mapping = {}
    if API_TEAM_MAPPING_FILE.exists():
        try:
            mapping = json.loads(API_TEAM_MAPPING_FILE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            mapping = {}
    team_ids = mapping.get("teams", {}) if isinstance(mapping, dict) else {}
    fixture_ids = mapping.get("fixtures", {}) if isinstance(mapping, dict) else {}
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
            "id": match_id, "sporttery_match_id": str(raw.get("sporttery_match_id", match_id)),
            "match_no": str(raw["match_no"]), "league": str(raw["league"]),
            "kickoff": str(raw["kickoff"]), "home_team": str(raw["home_team"]),
            "away_team": str(raw["away_team"]), "sporttery_home_team_id": raw.get("sporttery_home_team_id"),
            "sporttery_away_team_id": raw.get("sporttery_away_team_id"),
            "api_home_team_id": raw.get("api_home_team_id") or team_ids.get(str(raw["home_team"])),
            "api_away_team_id": raw.get("api_away_team_id") or team_ids.get(str(raw["away_team"])),
            "api_fixture_id": raw.get("api_fixture_id") or fixture_ids.get(match_id), "handicap": float(raw.get("handicap", 0) or 0),
            "status": str(raw.get("status", "OPEN")).upper(), "odds": odds,
            "official_markets": raw.get("official_markets", {}),
            "betting_single": bool(raw.get("betting_single", False)),
            "betting_all_up": bool(raw.get("betting_all_up", False)),
            "source": "sporttery_official", "source_url": raw.get("source_url", ""),
            "result": result_data, "data_quality": raw.get("data_quality", "official_import")
        })
    return result

def load_results():
    """Fetch settled full-time scores from the official Sporttery result endpoint.

    Returns a mapping keyed by official match number. Failures are non-fatal so
    the prediction run can continue; the caller can fall back to the optional
    secondary result provider.
    """
    if not SPORTTERY_AUTO_FETCH:
        return {}
    url = "https://webapi.sporttery.cn/gateway/uniform/football/getMatchResultV1.qry"
    query = urllib.parse.urlencode({"channel": "c"})
    try:
        payload = _load_url(url + "?" + query, official=True)
        groups = payload.get("value", {}).get("matchResultList", [])
        if not isinstance(groups, list):
            raise ValueError("竞彩网 matchResultList 不是数组")
        results = {}
        for raw in groups:
            match_no = str(raw.get("matchNumStr") or raw.get("matchNum") or "")
            if not match_no or raw.get("homeScore") in (None, "") or raw.get("awayScore") in (None, ""):
                continue
            try:
                results[match_no] = {
                    "home": int(raw["homeScore"]), "away": int(raw["awayScore"]),
                    "source": "sporttery_official", "verified": True,
                }
            except (TypeError, ValueError):
                continue
        return results
    except Exception:
        return {}
