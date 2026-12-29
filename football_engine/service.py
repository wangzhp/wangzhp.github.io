from football_engine.sources.official import load_matches, load_results
from football_engine.sources.api_football import ApiFootballClient, enrich_match
from football_engine.sources.sina import SinaClient
from football_engine.analyzer.predictor import analyze
from football_engine.analyzer.decision import build_decision
from football_engine.analyzer.integrity import fingerprint
from football_engine.ai import explain
from football_engine.storage import read, write, now

def run(match_id=None):
    matches = load_matches()
    official_results = load_results()
    if match_id:
        matches = [m for m in matches if m["id"] == match_id]
        if not matches:
            raise ValueError(f"未找到官方赛事 ID: {match_id}")
    latest = read("latest.json", {"matches": []})
    current = {m["id"]: m for m in latest.get("matches", [])} if match_id else {}
    history = read("history.json", {"predictions": []})
    history_by_id = {x.get("match_id"): x for x in history.get("predictions", [])}
    snapshots = read("odds_snapshots.json", [])
    if not isinstance(snapshots, list):
        snapshots = []
    client = ApiFootballClient()
    sina_client = SinaClient()
    analyzed = []
    for match in matches:
        features = {**enrich_match(match, client), **sina_client.enrich(match)}
        effective_match = dict(match)
        if not effective_match.get("result") and official_results.get(str(match.get("match_no", ""))):
            effective_match["result"] = official_results[str(match.get("match_no", ""))]
        if not effective_match.get("result") and features.get("sina_verified_result"):
            effective_match["result"] = features["sina_verified_result"]
        enriched = {**effective_match, "features": features}
        prediction = analyze(enriched)
        decision = build_decision(enriched, prediction)
        analyzed_at = now()
        trace = {
            "match_id": match["id"], "analyzed_at": analyzed_at,
            "model_version": prediction.get("model_version"),
            "model_probabilities": decision["model_probabilities"],
            "market_probabilities": decision["market_probabilities"],
            "final_probabilities": decision["final_probabilities"],
            "effective_weights": decision["effective_weights"],
            "odds": decision["odds"], "odds_source": decision["odds_source"],
            "expected_value": decision["expected_value"],
            "risk_flags": decision["risk_flags"],
        }
        decision["trace_hash"] = fingerprint(trace)
        item = {
            **enriched, "prediction": prediction, "decision": decision,
            "ai": explain(enriched, prediction), "analyzed_at": analyzed_at,
            "decision_trace": trace
        }
        current[match["id"]] = item
        analyzed.append(item)
        previous = history_by_id.get(match["id"], {})
        history_by_id[match["id"]] = {
            "match_id": match["id"], "match_no": match["match_no"],
            "home_team": match["home_team"], "away_team": match["away_team"],
            "league": match.get("league"), "kickoff": match["kickoff"],
            "prediction": prediction, "decision": decision,
            "result": effective_match.get("result") or previous.get("result"),
            "analyzed_at": analyzed_at
        }
        if match.get("odds") or prediction.get("market_probabilities"):
            snapshots.append({
                "match_id": match["id"], "match_no": match.get("match_no"),
                "home_team": match.get("home_team"), "away_team": match.get("away_team"),
                "captured_at": analyzed_at, "official_odds": match.get("odds"),
                "official_markets": match.get("official_markets"),
                "market_probabilities": prediction.get("market_probabilities"),
                "external_market_probabilities": prediction.get("external_market_probabilities"),
                "sina_odds": features.get("sina_odds"),
            })
    merged = sorted(current.values(), key=lambda x: x.get("kickoff", ""))
    write("latest.json", {"generated_at": now(), "match_count": len(merged), "matches": merged})
    write("history.json", {"predictions": list(history_by_id.values())})
    write("odds_snapshots.json", snapshots[-5000:])
    write("provider_status.json", {"api_football_enabled": client.enabled, "requests_used": client.calls,
          "request_limit": client.max_calls, "warnings": client.errors[-20:],
          "sina_enabled": sina_client.enabled, "sina_requests_used": sina_client.requests_used,
          "sina_warnings": sina_client.errors[-20:], "official_results_count": len(official_results), "updated_at": now()})
    return len(analyzed)
