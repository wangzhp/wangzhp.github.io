
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
全网热搜抓取脚本
数据源：微博、知乎、百度、抖音、今日头条、澎湃新闻、36氪、虎嗅、华尔街见闻、财联社
输出：data/hot.json

优化：
1. 请求失败自动重试
2. 知乎支持多个接口及多种字段结构
3. 百度支持多层 content 嵌套解析
4. 空数据、空标题不再误报成功
5. 抓取失败保留上一次有效数据
6. 原子写入，避免写文件过程中数据损坏
"""

import json
import re
import time
import logging
import threading
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ==================== 基础配置 ====================

CST = timezone(timedelta(hours=8))
TOP_N = 20
TIMEOUT = 15

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "hot.json"

_thread_local = threading.local()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)


# ==================== HTTP 请求 ====================

def get_session():
    """每个线程使用独立 Session，并配置重试。"""
    if not hasattr(_thread_local, "session"):
        session = requests.Session()

        retry = Retry(
            total=3,
            connect=3,
            read=2,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
            raise_on_status=False
        )

        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
        })

        _thread_local.session = session

    return _thread_local.session


def request_json(url, headers=None, params=None):
    """请求 JSON 接口，并检查 HTTP 状态和响应格式。"""
    resp = get_session().get(
        url,
        headers=headers,
        params=params,
        timeout=TIMEOUT
    )

    if resp.status_code != 200:
        raise RuntimeError(
            f"HTTP {resp.status_code}: {url}，"
            f"响应内容：{resp.text[:200]}"
        )

    try:
        return resp.json()
    except ValueError:
        raise RuntimeError(
            f"接口返回的不是 JSON：{url}，"
            f"Content-Type={resp.headers.get('Content-Type')}，"
            f"响应内容={resp.text[:200]}"
        )


# ==================== 通用数据处理 ====================

def extract_number(value):
    """把 1.2万、3亿、12,345 等转换为数字。"""
    if isinstance(value, (int, float)):
        return int(value)

    if value is None:
        return 0

    text = str(value).replace(",", "").strip()
    match = re.search(r"(\d+(?:\.\d+)?)\s*(亿|万)?", text)

    if not match:
        return 0

    number = float(match.group(1))
    unit = match.group(2)

    if unit == "亿":
        number *= 100000000
    elif unit == "万":
        number *= 10000

    return int(number)


def normalize_items(items):
    """统一数据结构，过滤空标题和重复数据。"""
    result = []
    seen = set()

    for item in items:
        if not isinstance(item, dict):
            continue

        title = str(item.get("title") or "").strip()
        if not title:
            continue

        if title in seen:
            continue

        seen.add(title)

        result.append({
            "rank": len(result) + 1,
            "title": title,
            "heat": extract_number(item.get("heat")),
            "url": str(item.get("url") or "").strip(),
            "label": str(item.get("label") or "").strip()
        })

        if len(result) >= TOP_N:
            break

    return result


def validate_items(platform, items):
    """没有有效数据时抛出异常，防止误报 success。"""
    if not items:
        raise RuntimeError(
            f"{platform} 未获取到有效热搜数据，"
            "可能是接口结构变化、访问受限或返回空数据"
        )

    logging.info("[%s] 有效数据 %s 条", platform, len(items))
    return items


# ==================== 微博 ====================

def fetch_weibo():
    url = "https://weibo.com/ajax/side/hotSearch"

    data = request_json(
        url,
        headers={"Referer": "https://weibo.com/"}
    )

    items = data.get("data", {}).get("realtime", [])

    result = []
    for item in items:
        word = item.get("word", "")
        result.append({
            "title": word,
            "heat": item.get("num", 0),
            "url": "https://s.weibo.com/weibo?q=%23" + quote(word) + "%23",
            "label": item.get("label_name", "")
        })

    return validate_items("微博", normalize_items(result))


# ==================== 知乎 ====================

def parse_zhihu_items(data):
    """兼容知乎不同接口的响应结构。"""
    if not isinstance(data, dict):
        return []

    raw_items = data.get("data")

    # 兼容部分接口将列表放在 data.data 中
    if isinstance(raw_items, dict):
        raw_items = raw_items.get("data") or raw_items.get("items")

    # 兼容部分接口使用 items
    if not isinstance(raw_items, list):
        raw_items = data.get("items", [])

    if not isinstance(raw_items, list):
        return []

    result = []

    for item in raw_items:
        if not isinstance(item, dict):
            continue

        target = item.get("target") or item.get("card") or {}
        if not isinstance(target, dict):
            target = {}

        title_area = target.get("title_area") or {}
        if not isinstance(title_area, dict):
            title_area = {}

        title = (
            target.get("title")
            or title_area.get("text")
            or item.get("title")
            or item.get("name")
            or ""
        )

        detail = (
            item.get("detail_text")
            or target.get("detail_text")
            or item.get("excerpt")
            or ""
        )

        qid = target.get("id") or item.get("id") or ""

        target_url = (
            target.get("url")
            or item.get("url")
            or ""
        )

        if not target_url and qid:
            target_url = f"https://www.zhihu.com/question/{qid}"

        result.append({
            "title": title,
            "heat": extract_number(detail),
            "url": target_url,
            "label": ""
        })

    return normalize_items(result)


def fetch_zhihu():
    """
    依次尝试知乎不同热榜接口。
    某个接口失败或没有有效数据时，继续尝试下一个。
    """

    endpoints = [
        (
            "https://www.zhihu.com/api/v3/feed/topstory/"
            "hot-lists/total",
            {"limit": 50, "mobile": "true"},
            "https://www.zhihu.com/hot"
        ),
        (
            "https://www.zhihu.com/api/v3/feed/topstory/"
            "hot-list-web",
            {"limit": 50, "desktop": "true"},
            "https://www.zhihu.com/hot"
        )
    ]

    errors = []

    for url, params, referer in endpoints:
        try:
            logging.info("[知乎] 尝试接口：%s", url)

            data = request_json(
                url,
                params=params,
                headers={
                    "Referer": referer,
                    "Origin": "https://www.zhihu.com"
                }
            )

            items = parse_zhihu_items(data)

            if items:
                logging.info(
                    "[知乎] 当前接口获取成功：%s 条",
                    len(items)
                )
                return validate_items("知乎", items)

            errors.append(f"{url}: 返回数据中没有有效标题")

        except Exception as e:
            errors.append(f"{url}: {e}")
            logging.warning("[知乎] 当前接口失败：%s", e)

        time.sleep(1)

    raise RuntimeError(
        "所有知乎接口均未获取到有效数据："
        + "；".join(errors)
    )


# ==================== 百度 ====================

def extract_baidu_items(node, result):
    """
    递归解析百度返回数据。

    百度 cards 中的 content 可能继续嵌套 content，
    因此不能只遍历一层。
    """

    if isinstance(node, list):
        for child in node:
            extract_baidu_items(child, result)
        return

    if not isinstance(node, dict):
        return

    # 兼容不同版本字段名称
    title = (
        node.get("word")
        or node.get("query")
        or node.get("title")
        or ""
    )

    if isinstance(title, str) and title.strip():
        result.append({
            "title": title.strip(),
            "heat": (
                node.get("hotScore")
                or node.get("hot_score")
                or node.get("heat")
                or node.get("index")
                or 0
            ),
            "url": (
                node.get("url")
                or node.get("rawUrl")
                or node.get("appUrl")
                or ""
            ),
            "label": (
                node.get("tag")
                or node.get("label")
                or ""
            )
        })

    # 递归处理所有可能的嵌套结构
    for key in ("content", "cards", "data", "items"):
        child = node.get(key)

        if isinstance(child, (dict, list)):
            extract_baidu_items(child, result)

        elif isinstance(child, str):
            # 个别接口可能把 JSON 放在字符串中
            text = child.strip()
            if text.startswith(("{", "[")):
                try:
                    extract_baidu_items(json.loads(text), result)
                except ValueError:
                    pass


def fetch_baidu():
    url = "https://top.baidu.com/api/board"

    data = request_json(
        url,
        params={
            "platform": "wise",
            "tab": "realtime"
        },
        headers={
            "Referer": "https://top.baidu.com/board?tab=realtime",
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                "Version/16.0 Mobile/15E148 Safari/604.1"
            )
        }
    )

    # 先检查接口是否返回业务错误
    if isinstance(data, dict):
        if data.get("errno") not in (None, 0, "0"):
            raise RuntimeError(
                f"百度接口业务错误：errno={data.get('errno')}，"
                f"msg={data.get('errmsg') or data.get('msg')}"
            )

    result = []

    # 递归解析整个响应，兼容 cards/content 多层嵌套
    extract_baidu_items(data.get("data", data), result)

    # 统一格式、去重、过滤空标题
    normalized = normalize_items(result)

    # 百度接口有时不直接返回可用 URL，补充搜索链接
    for item in normalized:
        if not item["url"]:
            item["url"] = (
                "https://www.baidu.com/s?wd="
                + quote(item["title"])
            )

    return validate_items("百度", normalized)


# ==================== 抖音 ====================

def fetch_douyin():
    url = "https://www.douyin.com/aweme/v1/web/hot/search/list/"

    data = request_json(
        url,
        headers={"Referer": "https://www.douyin.com/"}
    )

    items = data.get("data", {}).get("word_list", [])

    result = []
    for item in items:
        word = item.get("word", "")
        result.append({
            "title": word,
            "heat": item.get("hot_value", 0),
            "url": (
                "https://www.douyin.com/search/"
                + quote(word)
            ),
            "label": ""
        })

    return validate_items("抖音", normalize_items(result))


# ==================== 今日头条 ====================

def fetch_toutiao():
    url = "https://www.toutiao.com/hot-event/hot-board/"

    data = request_json(
        url,
        params={"origin": "toutiao_pc"},
        headers={"Referer": "https://www.toutiao.com/"}
    )

    items = data.get("data", [])

    result = []
    for item in items:
        result.append({
            "title": item.get("Title", ""),
            "heat": item.get("HotValue", 0),
            "url": item.get("Url", ""),
            "label": item.get("Label", "")
        })

    return validate_items("今日头条", normalize_items(result))


# ==================== 新增资讯平台 ====================

NEWSNOW_BASE = (
    os.getenv("HOT_NEWSNOW_BASE_URL") or "https://newsnow.busiyi.world"
).strip().rstrip("/")


def fetch_newsnow(source_id, platform_name):
    """
    通过 NewsNow 聚合接口获取资讯榜单。
    仅消费公开返回的标题和原文链接，不尝试登录或绕过站点验证。
    """
    data = request_json(
        NEWSNOW_BASE + "/api/s",
        params={"id": source_id},
        headers={"Referer": NEWSNOW_BASE + "/"}
    )
    if not isinstance(data, dict):
        raise RuntimeError(f"{platform_name} NewsNow 响应结构异常")

    items = data.get("items")
    if not isinstance(items, list):
        raise RuntimeError(
            f"{platform_name} NewsNow 未返回 items 列表："
            f"status={data.get('status')!r}"
        )

    result = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        url = (
            item.get("url")
            or item.get("mobileUrl")
            or item.get("mobile_url")
            or ""
        )
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        result.append({
            "title": title,
            "heat": (
                item.get("heat")
                or item.get("hot")
                or extra.get("heat")
                or extra.get("hot")
                or 0
            ),
            "url": url,
            "label": item.get("label") or ""
        })

    normalized = normalize_items(result)
    # 没有原文链接的条目保持不可点击，不伪造平台首页作为新闻链接。
    return validate_items(platform_name, normalized)


def fetch_thepaper():
    return fetch_newsnow("thepaper", "澎湃新闻")


def fetch_36kr():
    """
    使用 36 氪官网热榜网关接口。
    NewsNow 当前部署已移除/未配置 36kr 相关 source id，
    因此不再依赖 NewsNow 的 36kr-quick 等无效数据源。
    """
    url = "https://gateway.36kr.com/api/mis/nav/home/nav/rank/hot"
    payload = {
        "partner_id": "web",
        "param": {
            "siteId": 1,
            "platformId": 2
        },
        "timestamp": int(time.time() * 1000)
    }
    response = get_session().post(
        url,
        json=payload,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Origin": "https://www.36kr.com",
            "Referer": "https://www.36kr.com/hot-list",
        },
        timeout=TIMEOUT
    )
    if response.status_code != 200:
        raise RuntimeError(
            f"36氪官网热榜接口 HTTP {response.status_code}: "
            f"{response.text[:200]}"
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(
            f"36氪官网热榜接口返回非 JSON：{response.text[:200]}"
        ) from exc

    # 兼容接口外层 data 包装层变化
    node = data.get("data", {}) if isinstance(data, dict) else {}
    if isinstance(node, dict) and isinstance(node.get("data"), dict):
        node = node["data"]
    raw_items = node.get("hotRankList", []) if isinstance(node, dict) else []
    if not isinstance(raw_items, list) or not raw_items:
        raise RuntimeError(
            "36氪官网热榜未返回 hotRankList："
            + json.dumps(data, ensure_ascii=False)[:300]
        )

    result = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        material = item.get("templateMaterial") or {}
        if not isinstance(material, dict):
            material = {}
        title = str(
            material.get("widgetTitle")
            or item.get("title")
            or item.get("titleText")
            or ""
        ).strip()
        if not title:
            continue
        item_id = str(item.get("itemId") or item.get("id") or "").strip()
        article_url = (
            f"https://www.36kr.com/p/{quote(item_id)}"
            if item_id else item.get("url", "")
        )
        result.append({
            "title": title,
            "heat": (
                material.get("statRead")
                or material.get("statCollect")
                or item.get("hot")
                or 0
            ),
            "url": article_url,
            "label": "热榜"
        })

    return validate_items("36氪", normalize_items(result))


def fetch_wallstreetcn():
    return fetch_newsnow("wallstreetcn-quick", "华尔街见闻")


def fetch_cls():
    return fetch_newsnow("cls-hot", "财联社")


def _xml_local_name(tag):
    return str(tag).rsplit("}", 1)[-1].lower()


def fetch_huxiu():
    """
    优先采集虎嗅 24 小时热榜 RSSHub 路由，官方 RSS 作为备用。
    只保留可解析出真实文章链接的记录，避免将文章错误指向网站首页。
    """
    feed_urls = [
        "https://rsshub.app/huxiu/moment",
        "https://rsshub.rssforever.com/huxiu/moment",
        "https://www.huxiu.com/rss/0.xml",
    ]
    errors = []

    for feed_url in feed_urls:
        try:
            response = get_session().get(
                feed_url,
                headers={
                    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
                    "Referer": "https://www.huxiu.com/",
                },
                timeout=TIMEOUT
            )
            if response.status_code != 200:
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:120]}")

            root = ET.fromstring(response.content)
            result = []

            for node in root.iter():
                if _xml_local_name(node.tag) not in ("item", "entry"):
                    continue

                title = ""
                link = ""
                guid = ""
                for child in list(node):
                    name = _xml_local_name(child.tag)
                    if name == "title" and not title:
                        title = "".join(child.itertext()).strip()
                    elif name == "link":
                        candidate = (
                            child.attrib.get("href")
                            or child.attrib.get("url")
                            or "".join(child.itertext()).strip()
                        )
                        if candidate.startswith(("http://", "https://")) and not link:
                            link = candidate
                    elif name in ("guid", "id") and not guid:
                        guid = "".join(child.itertext()).strip()

                if not link and guid.startswith(("http://", "https://")):
                    link = guid

                # 部分 RSS 把链接放在 description/content 的 HTML 中
                if not link:
                    for child in list(node):
                        if _xml_local_name(child.tag) in ("description", "encoded", "content"):
                            html_text = ET.tostring(child, encoding="unicode")
                            match = re.search(
                                r'''href=["'](https?://[^"' ]+)["']''',
                                html_text,
                                flags=re.IGNORECASE
                            )
                            if match:
                                link = match.group(1)
                                break

                if title and link.startswith(("http://", "https://")):
                    result.append({
                        "title": title,
                        "heat": 0,
                        "url": link,
                        "label": "24小时热榜" if "huxiu.com/rss" not in feed_url else "资讯"
                    })

            normalized = normalize_items(result)
            if normalized:
                logging.info(
                    "[虎嗅] 使用数据源 %s，获取 %s 条有效文章",
                    feed_url, len(normalized)
                )
                return validate_items("虎嗅", normalized)

            errors.append(f"{feed_url}: 未解析到带有效文章链接的内容")

        except Exception as exc:
            errors.append(f"{feed_url}: {exc}")
            logging.warning("[虎嗅] 数据源不可用，尝试备用源：%s", exc)

    raise RuntimeError("虎嗅所有 RSS 数据源均不可用：" + "；".join(errors))


# ==================== 数据源注册 ====================

SOURCES = {
    "weibo": {
        "name": "微博",
        "func": fetch_weibo
    },
    "zhihu": {
        "name": "知乎",
        "func": fetch_zhihu
    },
    "baidu": {
        "name": "百度",
        "func": fetch_baidu
    },
    "douyin": {
        "name": "抖音",
        "func": fetch_douyin
    },
    "toutiao": {
        "name": "今日头条",
        "func": fetch_toutiao
    },
    "thepaper": {
        "name": "澎湃新闻",
        "func": fetch_thepaper
    },
    "36kr": {
        "name": "36氪",
        "func": fetch_36kr
    },
    "huxiu": {
        "name": "虎嗅",
        "func": fetch_huxiu
    },
    "wallstreetcn": {
        "name": "华尔街见闻",
        "func": fetch_wallstreetcn
    },
    "cls": {
        "name": "财联社",
        "func": fetch_cls
    }
}


# ==================== Server酱通知 ====================

def send_serverchan(title, desp):
    """配置 SERVERCHAN_SENDKEY 后发送告警；未配置时静默跳过。"""
    sendkey = os.getenv("SERVERCHAN_SENDKEY", "").strip()
    if not sendkey:
        logging.info("[通知] 未配置 SERVERCHAN_SENDKEY，跳过 Server酱通知")
        return

    try:
        response = requests.post(
            f"https://sctapi.ftqq.com/{sendkey}.send",
            data={"title": title[:64], "desp": desp},
            timeout=10
        )
        response.raise_for_status()
        result = response.json()
        if result.get("code") != 0:
            logging.warning("[通知] Server酱返回异常：%s", result)
        else:
            logging.info("[通知] Server酱告警发送成功")
    except Exception as exc:
        logging.warning("[通知] Server酱发送失败：%s", exc)


# ==================== 旧数据保护 ====================

def load_old_data():
    """读取上一次抓取的数据，失败时保留旧数据。"""
    if not DATA_FILE.exists():
        return {}

    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception as e:
        logging.warning("读取旧数据失败：%s", e)
        return {}


def save_data(data):
    """原子写入 JSON，避免文件写到一半损坏。"""
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)

    temp_file = DATA_FILE.with_suffix(".json.tmp")

    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    temp_file.replace(DATA_FILE)


# ==================== 主程序 ====================

def main():
    old_data = load_old_data()
    old_sources = old_data.get("sources", {})
    old_status = old_data.get("status", {})

    all_data = {
        "update_time": datetime.now(CST).strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "sources": {},
        "status": {}
    }

    fresh_success_count = 0

    for key, conf in SOURCES.items():
        name = conf["name"]

        logging.info("[%s] 开始抓取", name)

        try:
            items = conf["func"]()

            all_data["sources"][key] = {
                "name": name,
                "items": items
            }

            all_data["status"][key] = {
                "status": "success",
                "count": len(items)
            }
            fresh_success_count += 1

            logging.info(
                "[%s] 抓取成功，共 %s 条",
                name,
                len(items)
            )

        except Exception as e:
            logging.exception("[%s] 抓取失败", name)

            old_items = (
                old_sources.get(key, {}).get("items", [])
                if isinstance(old_sources.get(key), dict)
                else []
            )

            # 过滤旧数据中的无效记录
            old_items = normalize_items(old_items)

            all_data["sources"][key] = {
                "name": name,
                "items": old_items
            }

            if old_items:
                all_data["status"][key] = {
                    "status": "stale",
                    "count": len(old_items),
                    "error": str(e)
                }
                logging.warning(
                    "[%s] 本次失败，保留上次有效数据 %s 条",
                    name,
                    len(old_items)
                )
            else:
                all_data["status"][key] = {
                    "status": "failed",
                    "count": 0,
                    "error": str(e)
                }

        # 请求间隔，降低访问频率
        time.sleep(1)

    # 所有平台均失败时，不更新文件和 update_time，避免旧数据被伪装成新数据。
    if fresh_success_count == 0:
        details = "; ".join(
            f"{SOURCES[key]['name']}: {all_data['status'].get(key, {}).get('error', '抓取失败')}"
            for key in SOURCES
        )
        logging.error("所有平台均未获取到新数据，保留原文件不覆盖；最终失败通知由 GitHub Actions 重试流程统一发送")
        raise SystemExit(1)

    save_data(all_data)

    logging.info("数据已写入：%s；本次成功平台：%s/%s", DATA_FILE, fresh_success_count, len(SOURCES))

    stale_platforms = [
        SOURCES[key]["name"] for key, value in all_data["status"].items()
        if value.get("status") != "success"
    ]
    if stale_platforms:
        logging.error(
            "本次热搜采集存在部分平台失败：%s；已将成功平台新数据和失败平台旧数据写入文件。",
            "、".join(stale_platforms)
        )
        # 严格模式下将部分平台失败视为本次任务未完整成功。
        # 工作流会先提交可用数据，再以失败状态触发跨 Job 自动重试。
        if os.getenv("HOT_FAIL_ON_PARTIAL", "false").strip().lower() in ("1", "true", "yes"):
            raise SystemExit(1)

    # 只要知乎或百度失败，就在 Actions 日志中明确提示
    for key in ("zhihu", "baidu"):
        status = all_data["status"].get(key, {})
        if status.get("status") != "success":
            logging.error(
                "[重点检查] %s 状态：%s；错误：%s",
                SOURCES[key]["name"],
                status.get("status"),
                status.get("error", "")
            )


if __name__ == "__main__":
    main()
