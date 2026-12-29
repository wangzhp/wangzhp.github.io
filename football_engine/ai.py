import json
import urllib.request
from football_engine.config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL

def explain(match, prediction):
    if not OPENAI_API_KEY:
        return {"enabled": False, "summary": "未配置 AI API；当前展示统计模型概率。"}
    prompt = {
        "task": "根据输入事实撰写谨慎的足球赛前分析。区分事实、模型估计和未知信息；不得编造伤停、首发、赔率或战意，不得承诺盈利。",
        "match": match, "probabilities": prediction
    }
    payload = {
        "model": OPENAI_MODEL, "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "你是足球数据分析助手，只能依据输入数据分析。概率不是确定结果。"},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}
        ]
    }
    request = urllib.request.Request(
        OPENAI_BASE_URL + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + OPENAI_API_KEY, "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
        return {"enabled": True, "summary": data["choices"][0]["message"]["content"]}
    except Exception as exc:
        return {"enabled": True, "error": str(exc), "summary": "AI 接口暂不可用，保留统计模型结果。"}
