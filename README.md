# wangzhp.github.io

个人热搜聚合站：采集公开平台热榜，并通过 GitHub Pages 展示。

## 功能

- 热搜采集：微博、知乎、百度、抖音、今日头条。
- 每 30 分钟由 GitHub Actions 更新 data/hot.json。
- 网页每 5 分钟重新读取热搜 JSON。
- 每天北京时间 08:15 生成热点日报和 AI 辅助文章。
- 通过 Server酱 Turbo 分两条消息推送到个人微信。
- AI 文章以 Markdown 和 HTML 保存到 articles/，可通过 GitHub Pages 阅读。

## 配置 Secrets

进入仓库 Settings -> Secrets and variables -> Actions -> New repository secret，添加：

| Secret 名称 | 用途 |
|---|---|
| DEEPSEEK_API_KEY | 调用 DeepSeek 生成文章 |
| SERVERCHAN_SENDKEY | Server酱 Turbo 个人微信推送密钥 |

### Server酱 Turbo

1. 打开 https://sct.ftqq.com ，使用微信扫码登录。
2. 在 SendKey 页面复制 Turbo SendKey（以 SCT 开头）。
3. 确认微信推送通道已启用。
4. 将密钥保存为 SERVERCHAN_SENDKEY。

### DeepSeek

1. 在 https://platform.deepseek.com/ 创建 API Key。
2. 保存为 DEEPSEEK_API_KEY。
3. 默认 API 地址为 https://api.deepseek.com，模型为 deepseek-flash。

不要把密钥写进代码、提交到仓库或发到公开 Issue。

## 运行和验证

- 自动任务：每天北京时间 08:15。
- 手动测试：Actions -> Daily AI Content and WeChat Push -> Run workflow。
- 生成文件：data/daily.json、articles/YYYY-MM-DD.md、articles/YYYY-MM-DD.html。
- 推送状态：data/push/YYYY-MM-DD.json。

首次测试前先配置两个 Secrets。推送状态分别记录日报和文章是否发送成功；失败后重新运行会跳过已成功发送的部分。当天文章已生成时不会重复调用 AI。

## 内容审核

热榜只提供标题、平台和链接，不代表已核实新闻全文。AI 文章按热点观察方式生成，不应将标题推断为未经核实的事实。发布公众号前请人工核对来源、事实、版权和平台规范。
