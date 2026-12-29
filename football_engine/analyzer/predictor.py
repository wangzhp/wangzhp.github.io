from football_engine.analyzer.poisson import predict

def analyze(match):
    # Transparent MVP prior; replace with verified team/league features after data-source validation.
    home_xg = float(match.get("home_xg") or 1.45)
    away_xg = float(match.get("away_xg") or 1.10)
    result = predict(home_xg, away_xg)
    result["confidence"] = "medium" if match.get("features_verified") else "low"
    result["risk_notes"] = [
        "当前为透明的基线进球期望，不代表已学习到两队真实攻防强度。",
        "没有提供并核验的首发、伤停、赔率或球队近期数据时，不对其作推断。"
    ]
    result["recommendation"] = "数据不足时以观察为主；不构成投注建议。"
    return result
