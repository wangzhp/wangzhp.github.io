#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create/update two WeChat Official Account drafts. Never publishes."""
import hashlib
import io
import html
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DAILY = ROOT / "data/daily.json"
STATE_DIR = ROOT / "data/push"
CST = timezone(timedelta(hours=8))
API = "https://api.weixin.qq.com/cgi-bin"

# Force UTF-8 on Windows self-hosted runners so Chinese API errors remain readable.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def load_state(date):
    path = STATE_DIR / (date + ".json")
    if path.exists():
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(state, dict):
                return state
        except (OSError, ValueError):
            logging.warning("推送状态文件损坏，将重新初始化")
    return {"date": date}


def save_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = STATE_DIR / (state["date"] + ".json")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def request_json(method, url, **kwargs):
    # Only retry GET requests (currently access-token lookup). Never blindly retry
    # draft creation/update POSTs because a read timeout can leave their result uncertain.
    attempts = 3 if method.upper() == "GET" else 1
    response = None
    for attempt in range(1, attempts + 1):
        try:
            response = requests.request(method, url, timeout=(15, 45), **kwargs)
            response.raise_for_status()
            data = response.json()
            break
        except requests.ConnectionError as exc:
            if attempt < attempts:
                delay = 5 * attempt
                logging.warning("微信公众号 GET 接口连接失败，第 %s/%s 次；%s 秒后重试", attempt, attempts, delay)
                time.sleep(delay)
                continue
            raise RuntimeError("微信公众号接口网络请求失败：" + str(exc)) from exc
        except requests.Timeout as exc:
            raise RuntimeError("微信公众号接口请求超时，请重新运行工作流。") from exc
        except requests.RequestException as exc:
            raise RuntimeError("微信公众号接口网络请求失败：" + str(exc)) from exc
        except ValueError as exc:
            raise RuntimeError("微信公众号接口返回的不是有效 JSON。") from exc
    if not isinstance(data, dict):
        raise RuntimeError("微信公众号接口返回格式异常。")
    return data


def get_access_token(appid, secret):
    data = request_json("GET", API + "/token", params={
        "grant_type": "client_credential", "appid": appid, "secret": secret
    })
    if data.get("errcode"):
        errcode = str(data.get("errcode"))
        errmsg = str(data.get("errmsg") or "")
        if errcode == "40164":
            match = re.search(r"invalid ip\\s+([0-9a-fA-F:.]+)", errmsg)
            blocked_ip = match.group(1) if match else "请查看微信返回的 invalid ip"
            request_id = str(data.get("rid") or data.get("request_id") or "未返回")
            raise RuntimeError(
                "微信公众号 IP 白名单校验失败（40164）。"
                "微信识别到的当前运行器出口 IP：%s。"
                "请确认该 IP 已添加到与当前 WECHAT_APPID 对应的公众号 IP 白名单，并已保存。"
                "如果白名单已包含该 IP，请核对 AppID 是否对应同一个公众号，随后重新查询本机 IPv4 并重试。"
                "微信错误码：%s；错误信息：%s；请求标识：%s"
                % (blocked_ip, errcode, errmsg, request_id)
            )
        raise RuntimeError("获取公众号 access_token 失败：" + errcode + " " + errmsg)
    token = data.get("access_token")
    if not token:
        raise RuntimeError("获取公众号 access_token 失败：响应中没有 access_token。")
    return token


def api_post(path, token, payload):
    # Serialize explicitly as UTF-8 with literal Chinese characters.
    # This avoids any intermediary treating JSON \\uXXXX escapes as text.
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data = request_json("POST", API + path, params={"access_token": token},
                        data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    if data.get("errcode"):
        raise RuntimeError("微信公众号接口 " + path + " 失败：" +
                           str(data.get("errcode")) + " " + str(data.get("errmsg")))
    return data


def render_cover_png():
    """Render a 1200x675 WeChat cover with Pillow; no native Cairo dependency."""
    width, height = 1200, 675
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    top = (10, 28, 62)
    bottom = (16, 69, 105)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(int(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(3))
        for x in range(width):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image, "RGBA")
    # Subtle geometric light effects and decorative rings.
    draw.ellipse((820, -180, 1390, 390), fill=(39, 150, 190, 35), outline=(92, 203, 220, 90), width=3)
    draw.ellipse((900, -95, 1300, 305), outline=(115, 210, 220, 65), width=2)
    draw.rounded_rectangle((820, 410, 1135, 565), radius=28, fill=(255, 255, 255, 15), outline=(255, 255, 255, 45), width=2)
    draw.rounded_rectangle((66, 72, 345, 122), radius=22, fill=(255, 255, 255, 24), outline=(255, 255, 255, 55), width=1)

    font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    font_candidates = ["msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc"]
    font_path = next((font_dir / name for name in font_candidates if (font_dir / name).exists()), None)
    if font_path is None:
        raise RuntimeError("未找到 Windows 中文字体（微软雅黑/黑体/宋体），无法生成公众号封面。")

    def font(size):
        return ImageFont.truetype(str(font_path), size=size)

    draw.text((91, 83), "每日热搜榜", font=font(25), fill=(220, 242, 250, 255))
    draw.text((75, 190), "每日热点", font=font(76), fill=(255, 255, 255, 255), stroke_width=1, stroke_fill=(255, 255, 255, 100))
    draw.rounded_rectangle((80, 302, 250, 311), radius=4, fill=(62, 205, 214, 255))
    draw.text((80, 345), "深度观察", font=font(42), fill=(117, 225, 226, 255))
    draw.text((80, 415), "用热点，发现更大的世界", font=font(29), fill=(226, 239, 247, 255))

    # Three compact topic labels.
    labels = ["热点追踪", "深度分析", "理性思考"]
    x = 80
    for label in labels:
        draw.rounded_rectangle((x, 535, x + 145, 580), radius=20, fill=(255, 255, 255, 22), outline=(157, 214, 225, 100), width=1)
        draw.text((x + 19, 543), label, font=font(20), fill=(224, 243, 247, 255))
        x += 164

    # Abstract signal/orbit motif on the right.
    cx, cy = 980, 265
    for radius, alpha in [(118, 80), (82, 100), (46, 125)]:
        draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=(107, 220, 225, alpha), width=3)
    draw.ellipse((cx-12, cy-12, cx+12, cy+12), fill=(126, 232, 225, 230))
    draw.line((cx-145, cy+145, cx+145, cy-145), fill=(120, 210, 225, 70), width=2)

    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def upload_cover_media(token):
    """Upload a fresh permanent cover and replace the local cache."""
    png_bytes = render_cover_png()
    try:
        response = requests.post(
            API + "/material/add_material",
            params={"access_token": token, "type": "image"},
            files={"media": ("wechat-cover.png", png_bytes, "image/png")},
            timeout=60
        )
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError("上传公众号永久封面素材失败：" + str(exc)) from exc
    if result.get("errcode") or not result.get("media_id"):
        raise RuntimeError("上传公众号永久封面素材失败：" +
                           str(result.get("errcode", "")) + " " + str(result.get("errmsg", "响应中没有 media_id")))
    media_id = str(result["media_id"]).strip()
    state_file = ROOT / "data/wechat_media.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({
        "cover_media_id": media_id,
        "uploaded_at": datetime.now(CST).isoformat(),
        "source": "assets/wechat-cover.svg"
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    logging.info("新封面已上传并更新 data/wechat_media.json。")
    return media_id


def get_cover_media_id(token):
    """Use a configured or cached ID; upload a cover when neither is available."""
    configured = os.getenv("WECHAT_THUMB_MEDIA_ID", "").strip()
    if configured:
        logging.info("使用 GitHub Secret 中配置的公众号封面素材。")
        return configured

    state_file = ROOT / "data/wechat_media.json"
    if state_file.exists():
        try:
            cached = json.loads(state_file.read_text(encoding="utf-8"))
            media_id = str(cached.get("cover_media_id") or "").strip()
            if media_id:
                logging.info("复用仓库中已缓存的公众号封面素材。")
                return media_id
        except (OSError, ValueError):
            logging.warning("封面素材缓存文件不可用，将重新上传封面。")
    return upload_cover_media(token)


def decode_unicode_escapes(value):
    """Decode one or more layers of literal JSON-style Unicode escapes."""
    text = str(value or "")
    # Consume all consecutive backslashes before 'uXXXX'. Repeat because
    # decoding \\u005c can itself expose another Unicode escape sequence.
    pattern = re.compile(r"\\+u([0-9a-fA-F]{4})")
    for _ in range(5):
        decoded = pattern.sub(
            lambda match: chr(int(match.group(1), 16)),
            text
        )
        if decoded == text:
            break
        text = decoded
    # Join valid UTF-16 surrogate pairs (for example emoji) after decoding.
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def inline_markup(value):
    value = html.escape(decode_unicode_escapes(value), quote=False)
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                   r'<a href="\2">\1</a>', value)
    value = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", value)
    value = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", value)
    return value


def markdown_to_wechat(markdown_text):
    """Small safe Markdown renderer; only emits WeChat-friendly HTML."""
    output = []
    in_list = False
    for raw in (markdown_text or "").splitlines():
        line = raw.strip()
        if not line:
            if in_list:
                output.append("</ul>")
                in_list = False
            continue
        if line in ("---", "***", "___"):
            if in_list:
                output.append("</ul>")
                in_list = False
            output.append("<hr/>")
        elif line.startswith(("- ", "* ")):
            if not in_list:
                output.append('<ul style="padding-left:1.5em;">')
                in_list = True
            output.append("<li>" + inline_markup(line[2:]) + "</li>")
        else:
            if in_list:
                output.append("</ul>")
                in_list = False
            if line.startswith("### "):
                output.append('<h3 style="font-size:18px;line-height:1.6;margin:24px 0 12px;">' + inline_markup(line[4:]) + "</h3>")
            elif line.startswith("## "):
                output.append('<h2 style="font-size:21px;line-height:1.6;margin:28px 0 14px;border-left:4px solid #d94836;padding-left:10px;">' + inline_markup(line[3:]) + "</h2>")
            elif line.startswith("# "):
                output.append("<h2>" + inline_markup(line[2:]) + "</h2>")
            elif line.startswith("> "):
                output.append('<blockquote style="margin:16px 0;padding:10px 14px;background:#f6f6f6;color:#666;border-left:3px solid #ccc;">' + inline_markup(line[2:]) + "</blockquote>")
            else:
                output.append('<p style="font-size:16px;line-height:1.9;margin:0 0 16px;color:#333;">' + inline_markup(line) + "</p>")
    if in_list:
        output.append("</ul>")
    return "\n".join(output)


def normalize_author(value="热点君"):
    """Use the fixed account author and stay within WeChat's author byte limit."""
    result = ""
    for char in str(value or "").strip():
        candidate = result + char
        if len(candidate) > 8 or len(candidate.encode("utf-8")) > 16:
            break
        result = candidate
    if not result:
        result = "热点君"
    if result != str(value or "").strip():
        logging.warning("作者名称超出微信接口长度限制，已自动截断为：%s", result)
    return result


def normalize_description(value):
    """Keep the WeChat digest within a conservative character and UTF-8 byte limit."""
    original = str(value or "").strip()
    result = ""
    for char in original:
        candidate = result + char
        if len(candidate) > 120 or len(candidate.encode("utf-8")) > 120:
            break
        result = candidate
    if result != original:
        logging.warning("文章摘要超出微信接口长度限制，已自动截断（最多 120 个字符且 120 个 UTF-8 字节）。")
    return result


def normalize_title(value):
    """Keep WeChat draft titles within a conservative UTF-8 byte limit."""
    original = str(value or "").strip()
    result = ""
    for char in original:
        candidate = result + char
        if len(candidate) > 32 or len(candidate.encode("utf-8")) > 64:
            break
        result = candidate
    if not result:
        result = "每日热点文章"
    if result != original:
        logging.warning("文章标题超出微信接口长度限制，已自动截断为：%s", result)
    return result


def make_article(title, author, digest, markdown, source_url, cover_id):
    title = normalize_title(decode_unicode_escapes(title))
    author = normalize_author("热点君")
    digest = decode_unicode_escapes(digest)
    markdown = decode_unicode_escapes(markdown)
    content = decode_unicode_escapes(markdown_to_wechat(markdown))
    escaped_unicode = re.search(r"\\+u[0-9a-fA-F]{4}", content)
    if escaped_unicode:
        raise RuntimeError(
            "公众号正文仍包含未解码的 Unicode 转义序列（示例：%s），"
            "已停止同步，避免草稿出现乱码。" % escaped_unicode.group(0)[:24]
        )
    if not content or not any("\u4e00" <= char <= "\u9fff" for char in content):
        raise RuntimeError("公众号正文转换后为空或未检测到中文，已停止同步。")
    if source_url:
        content += '<p style="margin-top:28px;color:#888;font-size:13px;">网页阅读：<a href="' + html.escape(source_url, quote=True) + '">' + html.escape(source_url) + "</a></p>"
    if len(content) >= 20000:
        raise RuntimeError("转换后的公众号正文超过 20000 字符，请精简内容后再同步。")
    if len(content.encode("utf-8")) >= 1024 * 1024:
        raise RuntimeError("公众号正文超过 1MB 限制。")
    return {
        "article_type": "news",
        "title": title,
        "author": author,
        "digest": normalize_description(decode_unicode_escapes(digest)),
        "content": content,
        "content_source_url": source_url or "",
        "thumb_media_id": cover_id,
        "need_open_comment": 0,
        "only_fans_can_comment": 0
    }


def find_unresolved_create_pending():
    """Find uncertain draft/add operations across all dates, not only today's state."""
    if not STATE_DIR.exists():
        return None
    for path in sorted(STATE_DIR.glob("*.json")):
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        drafts = saved.get("wechat_drafts") if isinstance(saved, dict) else None
        if not isinstance(drafts, dict):
            continue
        for draft_key, draft in drafts.items():
            if not isinstance(draft, dict):
                continue
            pending = draft.get("create_pending") or {}
            if pending.get("status") in ("creating", "uncertain"):
                return {
                    "date": saved.get("date") or path.stem,
                    "key": draft_key,
                    "title": pending.get("title") or "",
                    "started_at": pending.get("started_at") or "",
                    "status": pending.get("status")
                }
    return None


def sync_one(token, state, key, article):
    # Bump this when HTML/content normalization changes so existing drafts are refreshed in place.
    fingerprint = hashlib.sha256(json.dumps(
        {"format_version": 7, "article": article},
        ensure_ascii=False, sort_keys=True
    ).encode("utf-8")).hexdigest()
    draft_state = state.setdefault("wechat_drafts", {}).setdefault(key, {})
    if draft_state.get("content_hash") == fingerprint and draft_state.get("media_id"):
        logging.info("%s 草稿内容未变化，跳过重复同步。media_id=%s", key, draft_state["media_id"])
        return

    old_media_id = draft_state.get("media_id")
    if old_media_id:
        try:
            api_post("/draft/update", token, {
                "media_id": old_media_id, "index": 0, "articles": article
            })
            draft_state.update({
                "content_hash": fingerprint,
                "updated_at": datetime.now(CST).isoformat(),
                "status": "updated"
            })
            save_state(state)
            logging.info("%s 已更新原有公众号草稿。media_id=%s", key, old_media_id)
            return
        except RuntimeError as exc:
            error_text = str(exc)
            # The user may delete a draft manually in the WeChat backend.
            # WeChat then returns 40007 for the stale media_id. Clear the stale
            # local reference and create a replacement instead of failing forever.
            if "40007" in error_text and "invalid media_id" in error_text.lower():
                logging.warning(
                    "%s 原公众号草稿已不存在或 media_id 已失效（40007），"
                    "将清除本地旧记录并重新创建草稿。media_id=%s",
                    key, old_media_id
                )
                draft_state.pop("media_id", None)
                draft_state.pop("content_hash", None)
                draft_state.pop("updated_at", None)
                draft_state["status"] = "stale_media_id"
                save_state(state)
            else:
                raise RuntimeError(
                    "%s 更新已有公众号草稿失败。为避免重复创建草稿，已停止本次同步；"
                    "请检查公众号后台草稿状态及 media_id。原始错误：%s" % (key, exc)
                ) from exc

    # 任意日期、任意文章只要存在未确认的 draft/add，就禁止再创建新草稿。
    # 状态按日期持久化，扫描全部状态文件，避免跨天运行绕过防重复保护。
    unresolved = find_unresolved_create_pending()
    if unresolved:
        raise RuntimeError(
            "检测到尚未核实的公众号草稿创建记录：日期=%s，类型=%s，标题=%s，状态=%s，开始时间=%s。"
            "为防止重复草稿，已停止本次所有新建操作。请先检查公众号草稿箱；"
            "确认已创建后补录 media_id，确认未创建后再人工清理对应状态文件中的 create_pending。"
            % (
                unresolved["date"], unresolved["key"], unresolved["title"],
                unresolved["status"], unresolved["started_at"]
            )
        )

    # 在调用 draft/add 前先持久化 pending 标记。
    draft_state["create_pending"] = {
        "content_hash": fingerprint,
        "title": article.get("title", ""),
        "started_at": datetime.now(CST).isoformat(),
        "status": "creating"
    }
    save_state(state)

    try:
        result = api_post("/draft/add", token, {"articles": [article]})
    except RuntimeError as exc:
        error_text = str(exc).lower()
        # 40007 on draft/add is commonly caused by a deleted/invalid
        # thumb_media_id. Refresh the permanent cover once, then retry once.
        if "40007" in error_text and "invalid media_id" in error_text:
            logging.warning(
                "%s 创建草稿时封面素材 media_id 无效（40007），"
                "将重新上传封面并自动重试一次。", key
            )
            fresh_cover_id = upload_cover_media(token)
            article["thumb_media_id"] = fresh_cover_id
            # 封面素材变化后重新计算指纹，确保记录与最终提交给微信的文章一致。
            fingerprint = hashlib.sha256(json.dumps(
                {"format_version": 7, "article": article},
                ensure_ascii=False, sort_keys=True
            ).encode("utf-8")).hexdigest()
            draft_state["create_pending"]["content_hash"] = fingerprint
            save_state(state)
            try:
                result = api_post("/draft/add", token, {"articles": [article]})
            except RuntimeError as retry_exc:
                retry_text = str(retry_exc).lower()
                if any(word in retry_text for word in ("超时", "timeout", "网络请求失败", "network", "不是有效 json", "格式异常")):
                    draft_state["create_pending"]["status"] = "uncertain"
                    draft_state["create_pending"]["last_error"] = str(retry_exc)
                else:
                    draft_state["create_pending"]["status"] = "failed"
                    draft_state["create_pending"]["last_error"] = str(retry_exc)
                save_state(state)
                raise
        else:
            # 网络超时/连接中断时无法判断微信服务端是否已完成创建。
            uncertain = any(word in error_text for word in ("超时", "timeout", "网络请求失败", "network", "不是有效 json", "格式异常"))
            draft_state["create_pending"]["status"] = "uncertain" if uncertain else "failed"
            draft_state["create_pending"]["last_error"] = str(exc)
            save_state(state)
            raise
    media_id = result.get("media_id")
    if not media_id:
        # 服务端响应异常时无法确认是否已经创建，必须按 uncertain 处理。
        draft_state["create_pending"]["status"] = "uncertain"
        draft_state["create_pending"]["last_error"] = "微信响应中没有 media_id，无法确认服务端是否已创建草稿。"
        save_state(state)
        raise RuntimeError(key + " 创建草稿结果不确定：微信响应中没有 media_id。为避免重复创建，已锁定后续新建操作，请检查公众号草稿箱。")
    draft_state.update({
        "media_id": media_id,
        "content_hash": fingerprint,
        "created_at": datetime.now(CST).isoformat(),
        "status": "created"
    })
    draft_state.pop("create_pending", None)
    save_state(state)
    logging.info("%s 已创建公众号草稿。media_id=%s", key, media_id)


def main():
    appid = os.getenv("WECHAT_APPID", "").strip()
    secret = os.getenv("WECHAT_APPSECRET", "").strip()
    # Keep the author identical for both daily drafts; ignore workflow overrides.
    author = "热点君"
    if not appid or not secret:
        raise RuntimeError("缺少 GitHub Secrets：WECHAT_APPID、WECHAT_APPSECRET。")
    if not DAILY.exists():
        raise FileNotFoundError("data/daily.json 不存在，请先运行 scripts/generate_daily.py。")

    daily = json.loads(DAILY.read_text(encoding="utf-8"))
    token = get_access_token(appid, secret)
    cover_id = get_cover_media_id(token)
    date = daily.get("date") or datetime.now(CST).strftime("%Y-%m-%d")
    state = load_state(date)
    digest_md = str(daily.get("digest_markdown") or "").strip()
    article_data = daily.get("article") or {}
    article_md = str(article_data.get("markdown") or "").strip()
    if not digest_md or not article_md:
        raise RuntimeError("data/daily.json 缺少日报或 AI 文章正文，停止同步。")

    digest_title = "每日热点日报｜" + date
    digest_summary = "汇总今日多平台热点，快速了解值得关注的新闻话题。"
    digest_article = make_article(
        digest_title, author, digest_summary, digest_md,
        "https://wangzhp.github.io/daily.html", cover_id
    )
    ai_title = str(article_data.get("title") or ("每日热点深度文章｜" + date))
    ai_summary = str(article_data.get("summary") or "")
    ai_article = make_article(
        ai_title, author, ai_summary, article_md,
        str(article_data.get("url") or ("https://wangzhp.github.io/articles/" + date + ".html")),
        cover_id
    )

    try:
        sync_one(token, state, "digest", digest_article)
    except RuntimeError as exc:
        if "40001" in str(exc) or "42001" in str(exc):
            token = get_access_token(appid, secret)
            sync_one(token, state, "digest", digest_article)
        else:
            raise
    try:
        sync_one(token, state, "article", ai_article)
    except RuntimeError as exc:
        if "40001" in str(exc) or "42001" in str(exc):
            token = get_access_token(appid, secret)
            sync_one(token, state, "article", ai_article)
        else:
            raise

    state["wechat_draft_sync_at"] = datetime.now(CST).isoformat()
    state["wechat_draft_sync_status"] = "success"
    save_state(state)
    logging.info("两篇公众号草稿已同步完成；没有调用发布/群发接口，请到公众号后台人工审核。")


if __name__ == "__main__":
    main()
