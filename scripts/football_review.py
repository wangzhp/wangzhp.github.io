from football_engine.storage import read, write, now

latest = read("latest.json", {"matches": []})
evaluations = []
for match in latest.get("matches", []):
    result = match.get("result")
    if not isinstance(result, dict) or result.get("home") is None or result.get("away") is None:
        continue
    h, a = int(result["home"]), int(result["away"])
    p = match.get("prediction", {})
    predicted = max([("home", p.get("home_win", 0)), ("draw", p.get("draw", 0)), ("away", p.get("away_win", 0))], key=lambda x: x[1])[0]
    actual = "home" if h > a else "draw" if h == a else "away"
    evaluations.append({"match_id": match["id"], "predicted": predicted, "actual": actual, "correct": predicted == actual})
n = len(evaluations)
correct = sum(x["correct"] for x in evaluations)
write("stats.json", {"updated_at": now(), "finished_matches": n, "one_x_two_correct": correct,
      "one_x_two_accuracy": correct / n if n else None, "evaluations": evaluations,
      "note": "仅统计已录入且核验的赛果。"})
print(f"复盘完成：{n} 场")
