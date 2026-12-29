# 足球竞彩 AI 分析助手

独立子模块，不修改原有热点采集、日报、文章和公众号工作流。

## 当前版本边界
- 仅接受经过核验的中国体育彩票竞彩足球赛事 JSON；不把普通联赛赛程伪装成竞彩赛事。
- 官方数据通过 `football/input/official_matches.json` 导入，或配置 GitHub Secret `FOOTBALL_OFFICIAL_JSON_URL` 指向获准使用的 JSON 数据地址。
- 第一版泊松模型使用透明的默认进球期望值；没有球队历史特征时会明确标记低置信度，不声称已完成球队级预测。
- AI 解释可选配置 `OPENAI_API_KEY`；模型输出不能覆盖统计概率。
- 手动复算通过 Actions -> Football AI Analysis -> Run workflow，输入 `match_id`。
- 不保证预测准确或盈利，仅供数据研究和概率分析。

## JSON 格式
```json
{
  "matches": [{
    "id": "20261229-001",
    "match_no": "001",
    "league": "英超",
    "kickoff": "2026-12-29T20:00:00+08:00",
    "home_team": "主队",
    "away_team": "客队",
    "handicap": 0,
    "status": "OPEN",
    "odds": {"home": 2.1, "draw": 3.2, "away": 3.4},
    "source": "sporttery_official",
    "source_url": "https://www.sporttery.cn/"
  }]
}
```
无官方赔率时省略 odds；不得把第三方赔率填入官方 odds 字段。

## 本地运行
```bash
python -m pip install -r requirements-football.txt
python scripts/football_daily.py
python -m unittest discover -s tests
```

GitHub Pages 页面：`https://wangzhp.github.io/football/`。