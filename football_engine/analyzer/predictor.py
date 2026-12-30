from football_engine.analyzer.poisson import predict, score_matrix


def _poisson(k, lam):
    import math
    return math.exp(-lam) * lam ** k / math.factorial(k) if lam > 0 else (1.0 if k == 0 else 0.0)


def _market_probabilities(odds):
    if not isinstance(odds, dict):
        return None
    try:
        values = [float(odds[k]) for k in ("home", "draw", "away")]
        if any(v <= 1.0 for v in values):
            return None
        raw = [1.0 / v for v in values]
        total = sum(raw)
        return {"home": raw[0] / total, "draw": raw[1] / total, "away": raw[2] / total,
                "overround": total - 1.0, "source": odds.get("source", "provided_decimal_odds")}
    except (KeyError, TypeError, ValueError):
        return None


def _markets(home_xg, away_xg, handicap):
    size = 8
    ht_home, ht_away = home_xg * 0.45, away_xg * 0.45
    sh_home, sh_away = home_xg * 0.55, away_xg * 0.55
    ht = [[_poisson(h, ht_home) * _poisson(a, ht_away) for a in range(size + 1)] for h in range(size + 1)]
    second = [[_poisson(h, sh_home) * _poisson(a, sh_away) for a in range(size + 1)] for h in range(size + 1)]
    half_full = {}
    for h1 in range(size + 1):
        for a1 in range(size + 1):
            half = "H" if h1 > a1 else "D" if h1 == a1 else "A"
            for h2 in range(size + 1):
                for a2 in range(size + 1):
                    full = "H" if h1 + h2 > a1 + a2 else "D" if h1 + h2 == a1 + a2 else "A"
                    key = half + "/" + full
                    half_full[key] = half_full.get(key, 0.0) + ht[h1][a1] * second[h2][a2]

    # Full-time markets all consume the same Dixon-Coles score matrix. This
    # prevents 1X2, totals, handicap and exact-score probabilities diverging.
    ft = score_matrix(home_xg, away_xg, max_goals=size)
    total, handicap_probs = {}, {"home": 0.0, "draw": 0.0, "away": 0.0}
    for h, row in enumerate(ft):
        for a, prob in enumerate(row):
            total[str(h + a)] = total.get(str(h + a), 0.0) + prob
            diff = h + float(handicap or 0) - a
            handicap_probs["home" if diff > 0 else "draw" if diff == 0 else "away"] += prob
    return {"total_goals": {k: v for k, v in sorted(total.items(), key=lambda x: int(x[0]))},
            "half_full": {k: v for k, v in sorted(half_full.items(), key=lambda x: x[1], reverse=True)[:9]},
            "handicap_1x2": handicap_probs,
            "over_under_25": {"over": sum(v for k, v in total.items() if int(k) >= 3),
                              "under": sum(v for k, v in total.items() if int(k) <= 2)},
            "full_time_score_model": "dixon_coles"}


def _provider_odds(market_odds):
    for bookmaker in market_odds or []:
        market_name = str(bookmaker.get("market", "")).lower()
        if "match winner" not in market_name and "1x2" not in market_name:
            continue
        found = {}
        for item in bookmaker.get("values", []):
            label = str(item.get("value", "")).lower()
            key = "home" if label in ("home", "1") else "draw" if label in ("draw", "x") else "away" if label in ("away", "2") else None
            if key:
                try:
                    found[key] = float(item.get("odd"))
                except (TypeError, ValueError):
                    pass
        if len(found) == 3:
            found["source"] = bookmaker.get("bookmaker", "API-Football")
            return found
    return None


def analyze(match):
    features = match.get("features") or {}
    home_xg = float(features.get("home_goal_expectation") or match.get("home_goal_expectation") or 1.45)
    away_xg = float(features.get("away_goal_expectation") or match.get("away_goal_expectation") or 1.10)
    result = predict(home_xg, away_xg)
    result.update(_markets(home_xg, away_xg, match.get("handicap", 0)))
    official_market = _market_probabilities(match.get("odds"))
    external_market = _market_probabilities(_provider_odds(features.get("market_odds")))
    sina_market = _market_probabilities(features.get("sina_odds"))
    result["official_market_probabilities"] = official_market
    result["external_market_probabilities"] = external_market
    result["sina_market_probabilities"] = sina_market
    result["market_probabilities"] = official_market or sina_market or external_market
    if official_market and external_market:
        result["market_probability_gap"] = {k: official_market[k] - external_market[k] for k in ("home", "draw", "away")}
    result["confidence"] = "medium" if features.get("features_verified") else "low"
    result["model_version"] = "dixon-coles-form-v1"
    result["risk_notes"] = []
    if not features.get("features_verified"):
        result["risk_notes"].append("球队近期数据缺失，使用基线进球期望，置信度低。")
    if not features.get("lineups"):
        result["risk_notes"].append("暂无已核验首发阵容，临场阵容影响未纳入。")
    if not features.get("injuries"):
        result["risk_notes"].append("暂无已核验伤停数据，伤停影响未纳入。")
    if not (official_market or external_market or sina_market):
        result["risk_notes"].append("暂无可用的1X2十进制赔率，未计算市场去水概率。")
    result["recommendation"] = "仅供概率研究，不构成投注建议；模型参数尚需时间切分回测验证。"
    return result
