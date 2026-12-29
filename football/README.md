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
已增加可选的竞彩网页面 JSON 上游适配器，读取接口：`https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry`，仅传 `channel=c`，由接口返回 `had/hhad/crs/ttg/hafu` 全盘口；不再传 `poolCode`，以避免触发上游访问限制。自动模式还会尝试读取 `https://webapi.sporttery.cn/gateway/uniform/football/getMatchResultV1.qry` 的已结算比分，并按竞彩编号匹配；该结果接口不可用时不阻断预测，继续使用可选新浪结果源或人工赛果。该接口没有正式公开 API 文档，可能变更或拒绝自动化访问；遇到 403/567 等错误时程序直接失败，不使用代理绕过限制。也可通过 `football/input/official_matches.json` 导入，或用 `FOOTBALL_OFFICIAL_JSON_URL` 提供你有权使用的 JSON 数据源。

默认关闭自动读取。若已确认使用方式符合竞彩网条款及数据使用要求，在仓库 Settings -> Secrets and variables -> Actions -> Variables 中新增 `FOOTBALL_SPORTTERY_AUTO_FETCH=true`。

注意：赛程、赔率、赛果及其知识产权归数据权利人所有。GitHub Pages 是公开网站，公开展示/再分发原始赛事与赔率前，应确认相应授权或使用条款。工具不代表官方背书。

### 2. API-Football（可选）
在仓库 Settings -> Secrets and variables -> Actions -> New repository secret 中新增：
- `API_FOOTBALL_KEY`：API-Football API Key。
- `OPENAI_API_KEY`：可选，AI 分析用。
- `FOOTBALL_OFFICIAL_JSON_URL`：可选，官方竞彩 JSON 数据地址。

可选 Variables：
- `OPENAI_BASE_URL`：默认 `https://api.openai.com/v1`。
- `OPENAI_MODEL`：默认 `gpt-4.1-mini`。
- `FOOTBALL_SPORTTERY_AUTO_FETCH`：设为 `true` 才启用竞彩网自动读取。
- `API_FOOTBALL_FETCH_ODDS`：可选设为 `true` 拉取第三方赔率，会增加 API 请求量；默认关闭。
- `FOOTBALL_SINA_ENABLED`：可选设为 `true` 启用新浪竞彩 JSON 作为非官方辅助赔率/已开奖比分来源；默认关闭。新浪数据不替代官方竞彩赛事清单和官方赔率，只有赛事编号或主客队精确匹配时才使用。该接口无稳定性或授权保证，启用前需自行核对服务条款和数据使用权限。

API-Football 数据需在官方赛事 JSON 中配置对应的 `api_home_team_id`、`api_away_team_id` 和可选 `api_fixture_id`。球队 ID 和 fixture ID 必须来自 API-Football；竞彩网自身的球队 ID 不能混用。免费方案当前标示 100 requests/day；本项目默认将单次运行上限设为 95，并对球队历史、伤停、首发和赔率数据做本地缓存。具体配额以服务商账户页面为准。

注意：API-Football 的近期进失球均值只是进球期望的简化估计，不是供应商 xG。若没有可验证数据，模型会降级到基线并标记低置信度。

## 官方赛事 JSON 格式
复制 `football/input/official_matches.example.json` 为 `official_matches.json` 后填入真实数据。若使用自动竞彩网接口，可复制 `football/input/api_team_mapping.example.json` 为 `api_team_mapping.json`，按 API-Football 的球队 ID 建立中文队名映射；这一步是 API-Football 增强数据所需，不能把竞彩网自己的球队 ID 当作 API-Football ID。字段：
- 必填：`id`、`match_no`、`league`、`kickoff`、`home_team`、`away_team`、`source`。
- 可选：`handicap`（主队让球，主队受让为正、让球为负）、`odds`（十进制赔率 home/draw/away）、`api_home_team_id`、`api_away_team_id`、`api_fixture_id`、`result`。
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
    "api_home_team_id": 33,
    "api_away_team_id": 34,
    "api_fixture_id": 123456,
    "handicap": -1,
    "status": "OPEN",
    "source": "sporttery_official",
    "source_url": "https://www.sporttery.cn/"
  }]
}
```
示例中的 ID 仅用于说明字段结构，必须替换为实际匹配值。

## 赛后结果复盘
将 `football/input/results.example.json` 复制为 `results.json`，按竞彩网赛事 ID 填入核验后的全场比分，然后运行 `python scripts/football_review.py`。历史预测保存在 `football/data/history.json`，每日全量刷新不会清空历史记录。

## 定时与手动执行
- 每天北京时间 09:15 自动运行（GitHub Actions 可能延迟），运行环境使用仓库现有 Windows Self-hosted Runner，以避免部分数据中心出口被上游拒绝。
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
- 竞彩网自动读取依赖未公开文档的页面 JSON 上游，默认关闭；可用性、访问限制及再分发权限均需用户自行确认。数据中心可能收到 403/567，工作流不会绕过 WAF。
- API-Football 的赛事覆盖、伤停、首发和赔率依联赛而异，部分赛事可能没有数据。
- 竞彩官方奖金与第三方 bookmaker 十进制赔率是不同口径，不混合计算。
- 模型是概率估计，不保证命中或盈利，仅供数据研究与理性分析。


## 决策诊断扩展（2026-12）
- 原始泊松概率、去水市场概率、融合概率分开保存和展示；默认市场权重 50%，模型权重 50%，仅作为可配置的研究基线，不代表最优权重。
- EV 以当前可用十进制赔率和融合概率计算，默认信号门槛 3%；信号只标记为“未经样本外验证”，不会自动下单。
- 风险标记：低数据置信度、市场缺失、模型/市场分歧、平局概率偏高、赔率缺失、无正 EV 信号。
- 可选新浪适配器读取 `https://mix.lottery.sina.com.cn/gateway/index/entry`（`cat1=jczqMatches`），按竞彩编号/主客队精确匹配，支持胜平负赔率和已开奖比分；缓存 15 分钟，失败会记录告警，不会阻断官方数据。
- 赔率历史快照追加写入 `football/data/odds_snapshots.json`，最多保留最近 5000 条。
- 每场决策生成 SHA-256 摘要，记录概率、赔率、有效权重和风险标记，便于追溯。
- 复盘分别统计纯模型、市场基准和融合结果的方向命中率、Brier Score、Log Loss，并按融合概率分层。
- 新增 `football/track-record.html` 历史战绩页。

新增可选 Actions Variables：
- `FOOTBALL_MARKET_WEIGHT`：市场融合权重，0–1，默认 0.50；模型权重自动为 1 减去市场权重。
- `FOOTBALL_MIN_EV`：EV 信号门槛，默认 0.03（3%）。

注意：EV 只是概率与赔率的数学关系，不代表真实可成交赔率，也不保证长期收益。官方竞彩奖金与第三方赔率应区分来源和口径。融合权重、EV 门槛均应通过时间切分、样本外回测和足够样本量验证，未验证前保持 Shadow 模式。
