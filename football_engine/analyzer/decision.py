"""Auditable pre-match decision diagnostics; shadow-only, no execution."""
from football_engine.analyzer.market import fuse_probabilities, expected_value
from football_engine.config import FOOTBALL_MARKET_WEIGHT, FOOTBALL_MIN_EV


def _available_odds(match, features):
    odds = match.get("odds") or {}
    if all(odds.get(k) not in (None, "") for k in ("home", "draw", "away")):
        return {k: odds.get(k) for k in ("home", "draw", "away")}, odds.get("source", "official")
    sina_odds = features.get("sina_odds")
    if isinstance(sina_odds, dict) and all(sina_odds.get(k) not in (None, "") for k in ("home", "draw", "away")):
        return {k: sina_odds.get(k) for k in ("home", "draw", "away")}, sina_odds.get("source", "sina")
    for bookmaker in features.get("market_odds") or []:
        market = str(bookmaker.get("market", "")).lower()
        if "match winner" not in market and "1x2" not in market:
            continue
        found = {}
        for row in bookmaker.get("values") or []:
            label = str(row.get("value", "")).lower()
            key = "home" if label in ("home", "1") else "draw" if label in ("draw", "x") else "away" if label in ("away", "2") else None
            if key:
                found[key] = row.get("odd")
        if len(found) == 3:
            return found, bookmaker.get("bookmaker", "external")
    return None, None


def build_decision(match, prediction):
    features = match.get("features") or {}
    model = {
        "home": prediction.get("home_win", 0),
        "draw": prediction.get("draw", 0),
        "away": prediction.get("away_win", 0),
    }
    market = prediction.get("market_probabilities")
    fusion = fuse_probabilities(model, market, FOOTBALL_MARKET_WEIGHT)
    final = fusion["probabilities"]
    odds, odds_source = _available_odds(match, features)
    ev = {}
    if odds:
        for key in ("home", "draw", "away"):
            ev[key] = expected_value(final[key], odds.get(key))
    flags = []
    if prediction.get("confidence") == "low":
        flags.append({"code": "LOW_DATA_CONFIDENCE", "level": "warning", "message": "球队近期数据不足或未完成核验。"})
    if not market:
        flags.append({"code": "NO_MARKET_BASELINE", "level": "warning", "message": "缺少可用市场概率，融合结果退化为纯模型概率。"})
    else:
        gap = max(abs(model[k] - market[k]) for k in ("home", "draw", "away"))
        if gap >= 0.15:
            flags.append({"code": "MODEL_MARKET_DIVERGENCE", "level": "warning", "message": f"模型与市场最大概率差 {gap:.1%}，需检查数据和阵容。"})
    if final["draw"] >= 0.30:
        flags.append({"code": "DRAW_RISK", "level": "warning", "message": "平局概率偏高。"})
    if not odds:
        flags.append({"code": "NO_EXECUTABLE_ODDS", "level": "info", "message": "缺少完整十进制赔率，无法计算 EV。"})
    positive = [k for k, value in ev.items() if value is not None and value >= FOOTBALL_MIN_EV]
    if not positive:
        flags.append({"code": "NO_POSITIVE_EV", "level": "info", "message": "当前赔率口径下未发现达到阈值的正 EV 方向。"})
    return {
        "mode": "shadow",
        "status": "VALUE_SIGNAL_UNVERIFIED" if positive else "OBSERVE",
        "model_probabilities": model,
        "market_probabilities": market,
        "final_probabilities": final,
        "effective_weights": fusion["weights"],
        "market_available": fusion["market_available"],
        "odds": odds,
        "odds_source": odds_source,
        "expected_value": ev,
        "positive_ev_directions": positive,
        "minimum_ev_threshold": FOOTBALL_MIN_EV,
        "risk_flags": flags,
        "stake": 0,
        "stake_currency": "CNY",
        "note": "仅作概率研究与虚拟决策诊断；未执行投注，不构成投注建议。正 EV 信号未经样本外验证。",
    }
