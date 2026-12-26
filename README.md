# wangzhp.github.io

个人热搜聚合站：采集公开平台热榜，并通过 GitHub Pages 展示。

## 功能

- 热点采集：微博、知乎、百度、抖音、今日头条、澎湃新闻、36氪、虎嗅、华尔街见闻、财联社。
- 财经与科技资讯通过 NewsNow 公开聚合接口采集，虎嗅通过公开 RSS 获取；单个平台失败时保留该平台上次有效数据。
- 每 30 分钟由 GitHub Actions 更新 data/hot.json。
- 网页每 5 分钟重新读取热搜 JSON。
- 每天北京时间 08:15 生成热点日报和 AI 辅助文章。
- 通过 Server酱 Turbo 分两条消息推送到个人微信。
- 每天自动将“每日热点日报”和“AI 热点文章”分别同步到微信公众号「每日热搜榜」草稿箱，仅创建/更新草稿，不会自动发布或群发。
- AI 文章以 Markdown 和 HTML 保存到 articles/，可通过 GitHub Pages 阅读。
- 首页提供“每日热点日报 & 深度文章”入口，daily.html 按日期归档日报与 AI 文章。
- data/archive.json 保存每日归档索引，生成任务每天自动追加并按日期倒序更新。

## 热点资讯来源配置

新增的澎湃新闻、36氪、华尔街见闻和财联社通过 NewsNow 聚合接口获取；虎嗅通过公开 RSS 获取。默认使用公开 NewsNow 示例服务，无需新增 Secret。

如需切换为自建或其他可用的 NewsNow 实例，可在仓库 Settings -> Secrets and variables -> Actions -> Variables 中新增：
- `HOT_NEWSNOW_BASE_URL`：填写 NewsNow 服务根地址，例如 `https://your-newsnow.example.com`，不要在末尾附加 `/api/s`。

公开聚合服务可能受到限流或维护影响。单个平台抓取失败时会沿用该平台上一次有效数据，并在采集状态中标记异常；热点首页的平台导航会根据 `data/hot.json` 自动展示新增来源。

## 配置 Secrets

进入仓库 Settings -> Secrets and variables -> Actions -> New repository secret，添加：

| Secret 名称 | 用途 |
|---|---|
| DASHSCOPE_API_KEY | 调用阿里云百炼 Qwen 模型生成文章 |
| SERVERCHAN_SENDKEY | Server酱 Turbo 个人微信推送密钥 |
| WECHAT_APPID | 微信公众号 AppID |
| WECHAT_APPSECRET | 微信公众号 AppSecret |
| WECHAT_THUMB_MEDIA_ID | 公众号素材库中已上传的永久封面图片 Media ID |

### Server酱 Turbo

1. 打开 https://sct.ftqq.com ，使用微信扫码登录。
2. 在 SendKey 页面复制 Turbo SendKey（以 SCT 开头）。
3. 确认微信推送通道已启用。
4. 将密钥保存为 SERVERCHAN_SENDKEY。

### 阿里云百炼 Qwen3-VL-Plus

1. 在阿里云百炼控制台对应地域创建 API Key。
2. 在 GitHub Secrets 中新增 `DASHSCOPE_API_KEY`，值为百炼 API Key。
3. 默认模型为 `qwen3-vl-plus`，使用百炼 OpenAI 兼容接口 `https://dashscope.aliyuncs.com/compatible-mode/v1`（北京地域）。该模型支持文本、图像和视频输入；当前日报生成流程发送文本消息，继续使用 Chat Completions 兼容接口。
4. 如果 API Key 属于其他地域，请在 GitHub 仓库 Settings -> Secrets and variables -> Actions -> Variables 中新增 Repository variable：`DASHSCOPE_BASE_URL`，值填写该地域控制台提供的 OpenAI 兼容接口 Base URL。API Key 和 Base URL 必须属于同一地域。
5. 在百炼控制台确认 qwen3-vl-plus 已开通且当前地域有可用额度。注意：免费额度与地域、开通时间及有效期有关；切换模型不代表一定获得新的免费额度，HTTP 403 且错误码为 `insufficient_quota` 时需要检查额度或付费设置。

不要把密钥写进代码、提交到仓库或发到公开 Issue。原来的 `DEEPSEEK_API_KEY` 不再被此工作流使用，可在确认迁移成功后自行删除。

不要把密钥写进代码、提交到仓库或发到公开 Issue。

## 微信公众号草稿箱同步

每天生成成功后，工作流会调用微信公众号官方接口，将两份内容分别保存为草稿：
- 《每日热点日报｜YYYY-MM-DD》
- 当天 AI 热点文章

**只同步到草稿箱，不会调用发布或群发接口。** 请登录「每日热搜榜」公众号后台，在内容管理/草稿箱中检查封面、排版、摘要和事实来源，人工编辑后再手动发布。

首次配置步骤：

1. 登录微信公众平台，进入“设置与开发 -> 基本配置”，获取公众号 AppID 和 AppSecret。AppSecret 只保存到 GitHub Secret，切勿提交到仓库。
2. 在公众号后台的素材管理中上传一张封面图片，并确保获得的是**永久素材**的 media_id（不是图片 URL，也不是临时素材 ID）。
3. 在仓库 Settings -> Secrets and variables -> Actions -> New repository secret 添加：
   - WECHAT_APPID
   - WECHAT_APPSECRET
   - WECHAT_THUMB_MEDIA_ID
4. 检查公众号接口权限及 IP 白名单要求。GitHub-hosted runner 的出口 IP 可能变化；如果公众号后台要求 IP 白名单，需使用可满足白名单要求的固定出口方案，否则接口可能返回 40164 invalid ip。
5. 进入 Actions 手动运行 Daily AI Content and WeChat Push，查看 Sync daily digest and AI article to WeChat drafts 步骤日志，然后到公众号草稿箱确认两篇草稿。

同步策略：
- 每日首次运行创建日报和 AI 文章两篇草稿。
- 同一天内容发生变化时，使用保存的 media_id 更新原草稿；内容未变化则跳过，避免重复创建。
- 同步状态记录在 data/push/YYYY-MM-DD.json，其中保存草稿 media_id 和内容指纹。
- 若更新已有草稿失败，工作流会停止并报错，不会盲目新建重复草稿。确认草稿状态后再处理状态记录。
- 如公众号草稿箱中人工删除了某篇草稿，需先确认对应状态文件里的 media_id 已失效，再清除该条 wechat_drafts 状态后重跑。
- 请确保公众号已开通草稿管理接口权限，并按微信公众平台当前规则完成账号认证/相关设置。

## 运行和验证

- 自动任务：每天北京时间 08:15。
- 手动测试：Actions -> Daily AI Content and WeChat Push -> Run workflow。
- 生成文件：data/daily.json、data/archive.json、articles/YYYY-MM-DD.md、articles/YYYY-MM-DD.html。
- 每日内容归档页面：https://wangzhp.github.io/daily.html
- 推送状态：data/push/YYYY-MM-DD.json。\n- 公众号通用封面：assets/wechat-cover.svg；自动上传后的素材 ID 缓存：data/wechat_media.json。

首次测试前先配置两个 Secrets。推送状态分别记录日报和文章是否发送成功；失败后重新运行会跳过已成功发送的部分。当天文章已生成时不会重复调用 AI。

## 内容审核

热榜只提供标题、平台和链接，不代表已核实新闻全文。AI 文章按热点观察方式生成，不应将标题推断为未经核实的事实。发布公众号前请人工核对来源、事实、版权和平台规范。
