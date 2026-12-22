# wangzhp.github.io

个人热搜聚合站：采集公开平台热榜，并通过 GitHub Pages 展示。

## 功能

- 热搜采集：微博、知乎、百度、抖音、今日头条。
- 每 30 分钟由 GitHub Actions 更新 data/hot.json。
- 网页每 5 分钟重新读取热搜 JSON。
- 每天北京时间 08:15 生成热点日报和 AI 辅助文章。
- 通过 Server酱 Turbo 分两条消息推送到个人微信。
- AI 文章以 Markdown 和 HTML 保存到 articles/，可通过 GitHub Pages 阅读。
- 首页提供“每日热点日报 & 深度文章”入口，daily.html 按日期归档日报与 AI 文章。
- data/archive.json 保存每日归档索引，生成任务每天自动追加并按日期倒序更新。

## 配置 Secrets

进入仓库 Settings -> Secrets and variables -> Actions -> New repository secret，添加：

| Secret 名称 | 用途 |
|---|---|
| DASHSCOPE_API_KEY | 调用阿里云百炼 Qwen 模型生成文章 |
| SERVERCHAN_SENDKEY | Server酱 Turbo 个人微信推送密钥 |

### Server酱 Turbo

1. 打开 https://sct.ftqq.com ，使用微信扫码登录。
2. 在 SendKey 页面复制 Turbo SendKey（以 SCT 开头）。
3. 确认微信推送通道已启用。
4. 将密钥保存为 SERVERCHAN_SENDKEY。

### 阿里云百炼 Qwen4-Max

1. 在阿里云百炼控制台对应地域创建 API Key。
2. 在 GitHub Secrets 中新增 `DASHSCOPE_API_KEY`，值为百炼 API Key。
3. 默认模型为 `qwen4-max`，默认接口地址为 `https://dashscope.aliyuncs.com/compatible-mode/v1`（北京地域）。
4. 如果 API Key 属于其他地域，请在 GitHub 仓库 Settings -> Secrets and variables -> Actions -> Variables 中新增 Repository variable：`DASHSCOPE_BASE_URL`，值填写该地域控制台提供的 OpenAI 兼容接口 Base URL。API Key 和 Base URL 必须属于同一地域。
5. 在百炼控制台确认 qwen4-max 免费额度可用，并按需开启“免费额度用完即停”。

不要把密钥写进代码、提交到仓库或发到公开 Issue。原来的 `DEEPSEEK_API_KEY` 不再被此工作流使用，可在确认迁移成功后自行删除。

不要把密钥写进代码、提交到仓库或发到公开 Issue。

## 运行和验证

- 自动任务：每天北京时间 08:15。
- 手动测试：Actions -> Daily AI Content and WeChat Push -> Run workflow。
- 生成文件：data/daily.json、data/archive.json、articles/YYYY-MM-DD.md、articles/YYYY-MM-DD.html。
- 每日内容归档页面：https://wangzhp.github.io/daily.html
- 推送状态：data/push/YYYY-MM-DD.json。

首次测试前先配置两个 Secrets。推送状态分别记录日报和文章是否发送成功；失败后重新运行会跳过已成功发送的部分。当天文章已生成时不会重复调用 AI。

## 内容审核

热榜只提供标题、平台和链接，不代表已核实新闻全文。AI 文章按热点观察方式生成，不应将标题推断为未经核实的事实。发布公众号前请人工核对来源、事实、版权和平台规范。
