import math
from football_engine.storage import read, write, now

latest = read("latest.json", {"matches": []})
evaluations = []
for match in latest.get("matches", []):
    result = match.get("result")
    if not isinstance(result, dict) or result.get("home") is None or result.get("away") is None:
        continue
    h, a = int(result["home"]), int(result["away"])
    p = match.get("prediction", {})
    probs = {"home": float(p.get("home_win", 0)), "draw": float(p.get("draw", 0)), "away": float(p.get("away_win", 0))}
    actual = "home" if h > a else "draw" if h == a else "away"
    predicted = max(probs, key=probs.get)
    brier = sum((probs[k] - (1.0 if k == actual else 0.0)) ** 2 for k in probs)
    log_loss = -math.log(max(1e-15, min(1.0, probs[actual])))
    evaluations.append({"match_id": match["id"], "predicted": predicted, "actual": actual,
                        "correct": predicted == actual, "brier_score": brier, "log_loss": log_loss})
n = len(evaluations)
correct = sum(x["correct"] for x in evaluations)
write("stats.json", {"updated_at": now(), "finished_matches": n, "one_x_two_correct": correct,
      "one_x_two_accuracy": correct / n if n else None,
      "mean_brier_score": sum(x["brier_score"] for x in evaluations) / n if n else None,
      "mean_log_loss": sum(x["log_loss"] for x in evaluations) / n if n else None,
      "evaluations": evaluations, "note": "仅统计已录入且核验的赛果；Brier/LogLoss 越低越好。"})
print(f"复盘完成：{n} 场")
