import math
from football_engine.config import MAX_GOALS

def pmf(k, lam):
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * lam ** k / math.factorial(k)

def predict(home_xg, away_xg):
    matrix = [[pmf(h, home_xg) * pmf(a, away_xg) for a in range(MAX_GOALS + 1)]
              for h in range(MAX_GOALS + 1)]
    home = draw = away = 0.0
    totals, scores = {}, []
    for h, row in enumerate(matrix):
        for a, prob in enumerate(row):
            if h > a: home += prob
            elif h == a: draw += prob
            else: away += prob
            totals[h + a] = totals.get(h + a, 0.0) + prob
            scores.append({"score": f"{h}:{a}", "probability": prob})
    mass = home + draw + away
    scores.sort(key=lambda x: x["probability"], reverse=True)
    return {
        "home_win": home / mass, "draw": draw / mass, "away_win": away / mass,
        "total_goals": {str(k): v / mass for k, v in sorted(totals.items())},
        "top_scores": scores[:5], "expected_goals": {"home": home_xg, "away": away_xg},
        "matrix_mass": mass
    }
