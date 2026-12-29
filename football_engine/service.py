from football_engine.sources.official import load_matches
from football_engine.sources.api_football import ApiFootballClient, enrich_match
from football_engine.analyzer.predictor import analyze
from football_engine.ai import explain
from football_engine.storage import read, write, now

def run(match_id=None):
    matches = load_matches()
    if match_id:
        matches = [m for m in matches if m["id"] == match_id]
        if not matches:
            raise ValueError(f"未找到官方赛事 ID: {match_id}")
    latest = read("latest.json", {"matches": []})
    current = {m["id"]: m for m in latest.get("matches", [])} if match_id else {}
    history = read("history.json", {"predictions": []})
    history_by_id = {x.get("match_id"): x for x in history.get("predictions", [])}
    client = ApiFootballClient()
    analyzed = []
    for match in matches:
        features = enrich_match(match, client)
        enriched = {**match, "features": features}
        prediction = analyze(enriched)
        item = {**enriched, "prediction": prediction, "ai": explain(enriched, prediction), "analyzed_at": now()}
        current[match["id"]] = item
        analyzed.append(item)
        previous = history_by_id.get(match["id"], {})
        history_by_id[match["id"]] = {
            "match_id": match["id"], "match_no": match["match_no"],
            "home_team": match["home_team"], "away_team": match["away_team"],
            "kickoff": match["kickoff"], "prediction": prediction,
            "result": match.get("result") or previous.get("result"),
            "analyzed_at": item["analyzed_at"]
        }
    merged = sorted(current.values(), key=lambda x: x.get("kickoff", ""))
    write("latest.json", {"generated_at": now(), "match_count": len(merged), "matches": merged})
    write("history.json", {"predictions": list(history_by_id.values())})
    write("provider_status.json", {"api_football_enabled": client.enabled, "requests_used": client.calls,
          "request_limit": client.max_calls, "warnings": client.errors[-20:], "updated_at": now()})
    return len(analyzed)
