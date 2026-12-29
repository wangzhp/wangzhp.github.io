import math
from pathlib import Path
from football_engine.config import ROOT
from football_engine.storage import read, write, now

history = read("history.json", {"predictions": []})
results_path = ROOT / "football" / "input" / "results.json"
manual_results = {}
if results_path.exists():
    try:
        payload = read("../input/results.json", {})
    except Exception:
        payload = {}
    manual_results = payload.get("results", {}) if isinstance(payload, dict) else {}

evaluations = []
for item in history.get("predictions", []):
    result = manual_results.get(str(item.get("match_id"))) or item.get("result")
    if not isinstance(result, dict) or result.get("home") is None or result.get("away") is None:
        continue
    h, a = int(result["home"]), int(result["away"])
    p = item.get("prediction", {})
    probs = {"home": float(p.get("home_win", 0)), "draw": float(p.get("draw", 0)), "away": float(p.get("away_win", 0))}
    actual = "home" if h > a else "draw" if h == a else "away"
    predicted = max(probs, key=probs.get)
    brier = sum((probs[k] - (1.0 if k == actual else 0.0)) ** 2 for k in probs)
    log_loss = -math.log(max(1e-15, min(1.0, probs[actual])))
    evaluations.append({"match_id": item["match_id"], "predicted": predicted, "actual": actual,
                        "correct": predicted == actual, "brier_score": brier, "log_loss": log_loss})
n = len(evaluations)
correct = sum(x["correct"] for x in evaluations)
write("stats.json", {"updated_at": now(), "finished_matches": n, "one_x_two_correct": correct,
      "one_x_two_accuracy": correct / n if n else None,
      "mean_brier_score": sum(x["brier_score"] for x in evaluations) / n if n else None,
      "mean_log_loss": sum(x["log_loss"] for x in evaluations) / n if n else None,
      "evaluations": evaluations, "note": "仅统计已录入且核验的赛果；Brier/LogLoss 越低越好。"})
print(f"复盘完成：{n} 场")
