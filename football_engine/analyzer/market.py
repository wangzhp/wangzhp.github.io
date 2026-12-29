"""Market probability normalization and conservative probability fusion.

This module keeps model, market and fused estimates separate for auditability.
It does not place bets or claim that positive expected value is predictive certainty.
"""
def normalize_probabilities(values):
    keys = ("home", "draw", "away")
    try:
        nums = [float(values[k]) for k in keys]
    except (KeyError, TypeError, ValueError):
        return None
    if any(x < 0 for x in nums) or sum(nums) <= 0:
        return None
    total = sum(nums)
    return {k: nums[i] / total for i, k in enumerate(keys)}


def fuse_probabilities(model, market, market_weight=0.5):
    model_p = normalize_probabilities(model)
    market_p = normalize_probabilities(market) if market else None
    if not model_p:
        raise ValueError("model probabilities are required")
    if not market_p:
        return {
            "probabilities": model_p,
            "weights": {"model": 1.0, "market": 0.0},
            "market_available": False,
        }
    weight = max(0.0, min(1.0, float(market_weight)))
    fused = {
        k: model_p[k] * (1.0 - weight) + market_p[k] * weight
        for k in ("home", "draw", "away")
    }
    fused = normalize_probabilities(fused)
    return {
        "probabilities": fused,
        "weights": {"model": round(1.0 - weight, 6), "market": round(weight, 6)},
        "market_available": True,
    }


def expected_value(probability, decimal_odds):
    try:
        p, odds = float(probability), float(decimal_odds)
    except (TypeError, ValueError):
        return None
    if not 0 <= p <= 1 or odds <= 1:
        return None
    return p * odds - 1.0
