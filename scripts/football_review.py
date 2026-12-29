import math
from football_engine.config import ROOT
from football_engine.storage import read, write, now

history = read("history.json", {"predictions": []})
results_path = ROOT / "football" / "input" / "results.json"
manual_results = {}
if results_path.exists():
    try:
        import json
        manual_results = json.loads(results_path.read_text(encoding="utf-8")).get("results", {})
    except (ValueError, OSError, AttributeError):
        manual_results = {}

def probs_from(values):
    if not isinstance(values, dict):
        return None
    try:
        p = {k: float(values[k]) for k in ("home", "draw", "away")}
    except (KeyError, TypeError, ValueError):
        return None
    if any(v < 0 for v in p.values()) or sum(p.values()) <= 0:
        return None
    total = sum(p.values())
    return {k: v / total for k, v in p.items()}

def score(probs, actual):
    if not probs:
        return None
    brier = sum((probs[k] - (1.0 if k == actual else 0.0)) ** 2 for k in probs)
    return {"predicted": max(probs, key=probs.get), "correct": max(probs, key=probs.get) == actual,
            "brier_score": brier, "log_loss": -math.log(max(1e-15, min(1.0, probs[actual]))),
            "confidence": max(probs.values())}

evaluations = []
for item in history.get("predictions", []):
    result = manual_results.get(str(item.get("match_id"))) or item.get("result")
    if not isinstance(result, dict) or result.get("home") is None or result.get("away") is None:
        continue
    try:
        h, a = int(result["home"]), int(result["away"])
    except (TypeError, ValueError):
        continue
    actual = "home" if h > a else "draw" if h == a else "away"
    prediction = item.get("prediction", {})
    decision = item.get("decision", {})
    model = probs_from({"home": prediction.get("home_win", 0), "draw": prediction.get("draw", 0), "away": prediction.get("away_win", 0)})
    market = probs_from(decision.get("market_probabilities"))
    final = probs_from(decision.get("final_probabilities")) or model
    model_metrics, market_metrics, final_metrics = score(model, actual), score(market, actual), score(final, actual)
    if not final_metrics:
        continue
    evaluations.append({"match_id": item["match_id"], "league": item.get("league"), "actual": actual,
        "model": model_metrics, "market": market_metrics, "final": final_metrics,
        "correct": final_metrics["correct"], "brier_score": final_metrics["brier_score"],
        "log_loss": final_metrics["log_loss"]})

def avg(rows, key):
    values = [r[key] for r in rows if r.get(key) is not None]
    return sum(values) / len(values) if values else None

n = len(evaluations)
correct = sum(x["final"]["correct"] for x in evaluations)
bins = []
for low, high in ((0.0, 0.45), (0.45, 0.55), (0.55, 0.65), (0.65, 0.75), (0.75, 1.000001)):
    rows = [x for x in evaluations if low <= x["final"]["confidence"] < high]
    bins.append({"range": f"{low:.2f}-{min(high, 1.0):.2f}", "count": len(rows),
                 "accuracy": sum(x["final"]["correct"] for x in rows) / len(rows) if rows else None,
                 "mean_confidence": avg([{"v": x["final"]["confidence"]} for x in rows], "v")})
write("stats.json", {
    "updated_at": now(), "finished_matches": n, "one_x_two_correct": correct,
    "one_x_two_accuracy": correct / n if n else None,
    "mean_brier_score": avg([{"v": x["final"]["brier_score"]} for x in evaluations], "v"),
    "mean_log_loss": avg([{"v": x["final"]["log_loss"]} for x in evaluations], "v"),
    "model_accuracy": sum(x["model"]["correct"] for x in evaluations if x["model"]) / sum(1 for x in evaluations if x["model"]) if any(x["model"] for x in evaluations) else None,
    "market_accuracy": sum(x["market"]["correct"] for x in evaluations if x["market"]) / sum(1 for x in evaluations if x["market"]) if any(x["market"] for x in evaluations) else None,
    "final_accuracy": correct / n if n else None,
    "model_brier": avg([{"v": x["model"]["brier_score"]} for x in evaluations if x["model"]], "v"),
    "market_brier": avg([{"v": x["market"]["brier_score"]} for x in evaluations if x["market"]], "v"),
    "final_brier": avg([{"v": x["final"]["brier_score"]} for x in evaluations], "v"),
    "calibration_bins": bins, "evaluations": evaluations,
    "note": "只统计已录入且核验的赛果；Brier/LogLoss 越低越好。模型、市场和融合口径分开统计。"
})
print(f"复盘完成：{n} 场")
