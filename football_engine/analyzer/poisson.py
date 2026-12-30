"""Poisson and Dixon-Coles score probability distributions."""
import math

from football_engine.config import DIXON_COLES_RHO, MAX_GOALS


def pmf(k, lam):
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * lam ** k / math.factorial(k)


def score_matrix(home_xg, away_xg, rho=None, max_goals=None):
    """Return a normalized joint score matrix with Dixon-Coles low-score correction.

    The standard independent-Poisson model is recovered exactly when rho=0.
    Only the four low-score cells are adjusted; the complete matrix is then
    normalized to account for the finite goal grid.
    """
    home_xg = max(0.0, float(home_xg))
    away_xg = max(0.0, float(away_xg))
    rho = DIXON_COLES_RHO if rho is None else float(rho)
    if not math.isfinite(rho) or abs(rho) > 0.20:
        raise ValueError("Dixon-Coles rho must be finite and within [-0.20, 0.20]")
    limit = MAX_GOALS if max_goals is None else max(1, int(max_goals))
    matrix = [
        [pmf(h, home_xg) * pmf(a, away_xg) for a in range(limit + 1)]
        for h in range(limit + 1)
    ]

    # Dixon-Coles tau correction for 0-0, 0-1, 1-0 and 1-1.
    matrix[0][0] *= 1.0 - home_xg * away_xg * rho
    matrix[0][1] *= 1.0 + home_xg * rho
    matrix[1][0] *= 1.0 + away_xg * rho
    matrix[1][1] *= 1.0 - rho

    if any(value < 0 or not math.isfinite(value) for row in matrix for value in row):
        raise ValueError("Dixon-Coles correction produced an invalid score probability")
    mass = sum(sum(row) for row in matrix)
    if mass <= 0:
        raise ValueError("score probability matrix has no probability mass")
    return [[value / mass for value in row] for row in matrix]


def predict(home_xg, away_xg):
    matrix = score_matrix(home_xg, away_xg)
    home = draw = away = 0.0
    totals, scores = {}, []
    for h, row in enumerate(matrix):
        for a, prob in enumerate(row):
            if h > a:
                home += prob
            elif h == a:
                draw += prob
            else:
                away += prob
            totals[h + a] = totals.get(h + a, 0.0) + prob
            scores.append({"score": f"{h}:{a}", "probability": prob})
    mass = home + draw + away
    scores.sort(key=lambda x: x["probability"], reverse=True)
    return {
        "home_win": home / mass, "draw": draw / mass, "away_win": away / mass,
        "total_goals": {str(k): v / mass for k, v in sorted(totals.items())},
        "top_scores": scores[:5], "expected_goals": {"home": home_xg, "away": away_xg},
        "matrix_mass": mass, "dixon_coles_rho": DIXON_COLES_RHO,
        "score_model": "dixon_coles"
    }
