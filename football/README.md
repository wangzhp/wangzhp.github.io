# 足球竞彩 AI 分析助手（V2）

独立子模块，不修改热点采集、日报、文章和微信公众号推送模块。

## 功能
- 只以经核验的中国体育彩票竞彩足球赛事作为主赛事清单。
- API-Football 可选增强：球队近10场、主客场进失球、近5场走势、伤停、首发、第三方赔率。
- 泊松概率模型：胜平负、让球胜平负、比分分布、总进球、大小球2.5、半全场。
- 赔率去水：将可用的十进制 1X2 赔率转换为归一化市场概率，并显示 overround。
- AI 解读：只根据已取得的数据解释，不允许补造伤停、阵容、赔率或战意。
- 赛后复盘：胜平负方向命中率、Brier Score、Log Loss。
- 页面：`https://wangzhp.github.io/football/`

## 数据源说明（重要）
### 1. 官方竞彩赛事
目前没有在代码中伪造竞彩网未公开/未验证的接口。官方赛事列表通过 `football/input/official_matches.json` 导入，或配置 Secret `FOOTBALL_OFFICIAL_JSON_URL` 指向你有权使用的 JSON 数据服务。数据每条记录必须包含 `source: "sporttery_official"`，否则拒绝作为官方赛事。官方赛程页面可在竞彩网核验：https://www.sporttery.cn/ 。

### 2. API-Football（可选）
在仓库 Settings -> Secrets and variables -> Actions -> New repository secret 中新增：
- `API_FOOTBALL_KEY`：API-Football API Key。
- `OPENAI_API_KEY`：可选，AI 分析用。
- `FOOTBALL_OFFICIAL_JSON_URL`：可选，官方竞彩 JSON 数据地址。

可选 Variables：
- `OPENAI_BASE_URL`：默认 `https://api.openai.com/v1`。
- `OPENAI_MODEL`：默认 `gpt-4.1-mini`。

API-Football 数据需在官方赛事 JSON 中配置对应的 `home_team_id`、`away_team_id` 和可选 `api_fixture_id`。球队 ID 和 fixture ID 必须来自 API-Football，不能使用竞彩编号代替。免费方案当前标示 100 requests/day；本项目默认将单次运行上限设为 75，并对球队历史、伤停、首发和赔率数据做本地缓存。具体配额以服务商账户页面为准。

注意：API-Football 的近期进失球均值只是进球期望的简化估计，不是供应商 xG。若没有可验证数据，模型会降级到基线并标记低置信度。

## 官方赛事 JSON 格式
复制 `football/input/official_matches.example.json` 为 `official_matches.json` 后填入真实数据。字段：
- 必填：`id`、`match_no`、`league`、`kickoff`、`home_team`、`away_team`、`source`。
- 可选：`handicap`（主队让球，主队受让为正、让球为负）、`odds`（十进制赔率 home/draw/away）、`home_team_id`、`away_team_id`、`api_fixture_id`、`result`。
- `result` 格式：`{"home": 2, "away": 1}`，仅赛果已核验后录入。

示例：
```json
{
  "matches": [{
    "id": "20261230-001",
    "match_no": "001",
    "league": "英超",
    "kickoff": "2026-12-30T20:00:00+08:00",
    "home_team": "主队",
    "away_team": "客队",
    "home_team_id": 33,
    "away_team_id": 34,
    "api_fixture_id": 123456,
    "handicap": -1,
    "status": "OPEN",
    "source": "sporttery_official",
    "source_url": "https://www.sporttery.cn/"
  }]
}
```
示例中的 ID 仅用于说明字段结构，必须替换为实际匹配值。

## 定时与手动执行
- 每天北京时间 09:15 自动运行（GitHub Actions 可能延迟）。
- Actions -> Football AI Analysis -> Run workflow。
- 输入 `match_id` 可单场复算；留空分析导入的全部官方赛事。

## 本地运行
```bash
python -m pip install -r requirements-football.txt
python scripts/football_daily.py
python scripts/football_review.py
python -m unittest discover -s tests
```

## 当前限制
- 竞彩网自动抓取适配器尚未完成：官方页面可核验赛事，但没有确认稳定、公开、可合法自动调用的数据接口，因此当前不绕过验证去猜测隐藏接口。
- API-Football 的赛事覆盖、伤停、首发和赔率依联赛而异，部分赛事可能没有数据。
- 竞彩官方奖金与第三方 bookmaker 十进制赔率是不同口径，不混合计算。
- 模型是概率估计，不保证命中或盈利，仅供数据研究与理性分析。
