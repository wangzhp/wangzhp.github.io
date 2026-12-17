
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
全网热搜抓取脚本

数据源：微博、知乎、百度、抖音、今日头条
输出：data/hot.json

功能：
1. 官方接口优先
2. 支持配置备用 API
3. HTTP 重试及超时控制
4. 多线程并发抓取
5. 自动过滤无效数据
6. 抓取失败保留上次有效数据
7. 原子写入 JSON，避免文件写入不完整
"""

import os
import re
import json
import time
import logging
import threading
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib.parse import quote


# ==================================================
# 一、基础配置
# ==================================================

CST = timezone(timedelta(hours=8))

TOP_N = int(os.getenv("HOT_TOP_N", "20"))
TIMEOUT = (5, 15)
MAX_WORKERS = 5

# 不配置时只使用官方接口和历史缓存
# 配置后启用备用 API
HOT_API_BASE = os.getenv("HOT_API_BASE", "").rstrip("/")

ENABLE_FALLBACK = (
    os.getenv("HOT_ENABLE_FALLBACK", "true").lower() == "true"
)

BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

REFERERS = {
    "weibo": "https://s.weibo.com/",
    "zhihu": "https://www.zhihu.com/hot",
    "baidu": "https://top.baidu.com/board",
    "douyin": "https://www.douyin.com/",
    "toutiao": "https://www.toutiao.com/",
}

logger = logging.getLogger("hot-fetch")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


# ==================================================
# 二、HTTP 请求工具
# ==================================================

_thread_local = threading.local()


def get_session():
    """每个线程使用独立 Session，避免并发共享问题"""

    if not hasattr(_thread_local, "session"):

        session = requests.Session()

        retry = Retry(
            total=3,
            connect=3,
            read=2,
            status=3,
            backoff_factor=0.8,
            status_forcelist=[
                429, 500, 502, 503, 504
            ],
            allowed_methods=frozenset(["GET"]),
            respect_retry_after_header=True,
        )

        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=5,
            pool_maxsize=5,
        )

        session.mount("https://", adapter)
        session.mount("http://", adapter)

        session.headers.update(BASE_HEADERS)

        _thread_local.session = session

    return _thread_local.session


def request_json(url, platform, params=None):
    """统一请求并校验响应"""

    response = get_session().get(
        url,
        params=params,
        headers={
            "Referer": REFERERS.get(platform, ""),
        },
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    content = response.text.lstrip("\ufeff \r\n\t")

    if not content:
        raise ValueError("接口返回空内容")

    if content[0] not in ("{", "["):
        raise ValueError(
            "接口返回的不是 JSON，可能被反爬拦截："
            + content[:120]
        )

    try:
        return response.json()

    except ValueError as e:
        raise ValueError(
            f"JSON解析失败：{content[:120]}"
        ) from e


# ==================================================
# 三、通用数据处理
# ==================================================

def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def first_value(*values, default=""):
    for value in values:
        if value is not None and value != "":
            return value

    return default


def extract_number(value):
    """提取热度数值"""

    if isinstance(value, (int, float)):
        return value

    if value is None:
        return 0

    digits = re.sub(r"\D", "", str(value))

    return int(digits) if digits else 0


def normalize_items(items, platform):
    """统一转换为前端使用的数据格式"""

    result = []
    seen = set()

    for item in as_list(items):

        item = as_dict(item)

        title = str(
            first_value(
                item.get("title"),
                item.get("word"),
                item.get("Title"),
                item.get("query"),
                item.get("word_name"),
                default="",
            )
        ).strip()

        # 过滤空标题
        if not title:
            continue

        # 过滤重复数据
        if title in seen:
            continue

        seen.add(title)

        heat = first_value(
            item.get("heat"),
            item.get("hot"),
            item.get("hot_value"),
            item.get("hotScore"),
            item.get("HotValue"),
            item.get("num"),
            item.get("index"),
            item.get("view_count"),
            default=0,
        )

        url = first_value(
            item.get("url"),
            item.get("link"),
            item.get("Url"),
            item.get("rawUrl"),
            default="",
        )

        label = first_value(
            item.get("label"),
            item.get("tag"),
            item.get("Label"),
            item.get("label_name"),
            default="",
        )

        result.append({
            "rank": len(result) + 1,
            "title": title,
            "heat": extract_number(heat),
            "url": str(url),
            "label": str(label),
        })

        if len(result) >= TOP_N:
            break

    if not result:
        raise ValueError(
            f"{platform}没有解析到有效数据"
        )

    return result


# ==================================================
# 四、微博
# ==================================================

def fetch_weibo():

    url = "https://weibo.com/ajax/side/hotSearch"

    data = request_json(url, "weibo")

    items = as_list(
        as_dict(data.get("data")).get("realtime")
    )

    result = []

    for item in items:

        word = first_value(
            item.get("word"),
            item.get("note"),
            default="",
        )

        if not word:
            continue

        result.append({
            "title": word,
            "heat": item.get("num", 0),
            "url": (
                "https://s.weibo.com/weibo?q="
                + quote("#" + word + "#")
            ),
            "label": item.get("label_name", ""),
        })

    return normalize_items(result, "微博")


# ==================================================
# 五、知乎
# ==================================================

def fetch_zhihu():

    url = (
        "https://www.zhihu.com/api/v3/feed/"
        "topstory/hot-lists/total"
    )

    data = request_json(
        url,
        "zhihu",
        params={
            "limit": 50,
            "desktop": "true",
        },
    )

    items = as_list(data.get("data"))

    result = []

    for item in items:

        target = as_dict(item.get("target"))

        title_area = as_dict(
            target.get("title_area")
        )

        title = first_value(
            title_area.get("text"),
            target.get("title"),
            item.get("title"),
            default="",
        )

        qid = target.get("id")

        result.append({
            "title": title,
            "heat": extract_number(
                item.get("detail_text", "")
            ),
            "url": (
                f"https://www.zhihu.com/question/{qid}"
                if qid else ""
            ),
            "label": "",
        })

    return normalize_items(result, "知乎")


# ==================================================
# 六、百度
# ==================================================

def fetch_baidu():

    url = "https://top.baidu.com/api/board"

    data = request_json(
        url,
        "baidu",
        params={
            "platform": "wise",
            "tab": "realtime",
        },
    )

    board = as_dict(data.get("data"))

    cards = as_list(board.get("cards"))

    items = []

    for card in cards:

        content = card.get("content", [])

        # 兼容字符串形式的 JSON
        if isinstance(content, str):

            try:
                content = json.loads(content)

            except (ValueError, TypeError):
                content = []

        items.extend(as_list(content))

    # 兼容其他返回结构
    if not items:
        items = (
            as_list(board.get("items"))
            or as_list(board.get("list"))
        )

    result = []

    for item in items:

        result.append({
            "title": first_value(
                item.get("word"),
                item.get("query"),
                item.get("title"),
                default="",
            ),
            "heat": first_value(
                item.get("hotScore"),
                item.get("hot"),
                item.get("index"),
                default=0,
            ),
            "url": first_value(
                item.get("url"),
                item.get("rawUrl"),
                default="",
            ),
            "label": first_value(
                item.get("tag"),
                item.get("label"),
                default="",
            ),
        })

    return normalize_items(result, "百度")


# ==================================================
# 七、抖音
# ==================================================

def fetch_douyin():

    url = (
        "https://www.douyin.com/aweme/v1/web/"
        "hot/search/list/"
    )

    data = request_json(
        url,
        "douyin",
        params={
            "device_platform": "webapp",
            "aid": "6383",
            "channel": "channel_pc_web",
            "pc_client_type": "1",
        },
    )

    payload = as_dict(data.get("data"))

    items = as_list(
        payload.get("word_list")
    )

    result = []

    for item in items:

        word = first_value(
            item.get("word"),
            item.get("word_name"),
            default="",
        )

        result.append({
            "title": word,
            "heat": first_value(
                item.get("hot_value"),
                item.get("view_count"),
                default=0,
            ),
            "url": (
                "https://www.douyin.com/search/"
                + quote(str(word))
            ) if word else "",
            "label": "",
        })

    return normalize_items(result, "抖音")


# ==================================================
# 八、今日头条
# ==================================================

def fetch_toutiao():

    url = (
        "https://www.toutiao.com/"
        "hot-event/hot-board/"
    )

    data = request_json(
        url,
        "toutiao",
        params={
            "origin": "toutiao_pc",
        },
    )

    items = as_list(data.get("data"))

    result = []

    for item in items:

        result.append({
            "title": item.get("Title", ""),
            "heat": item.get("HotValue", 0),
            "url": item.get("Url", ""),
            "label": item.get("Label", ""),
        })

    return normalize_items(result, "今日头条")


# ==================================================
# 九、数据源注册
# ==================================================

SOURCES = {
    "weibo": {
        "name": "微博",
        "func": fetch_weibo,
    },
    "zhihu": {
        "name": "知乎",
        "func": fetch_zhihu,
    },
    "baidu": {
        "name": "百度",
        "func": fetch_baidu,
    },
    "douyin": {
        "name": "抖音",
        "func": fetch_douyin,
    },
    "toutiao": {
        "name": "今日头条",
        "func": fetch_toutiao,
    },
}


# ==================================================
# 十、备用 API
# ==================================================

def fetch_fallback(platform):
    """
    备用 API 约定：

    GET {HOT_API_BASE}/{platform}/

    期望返回：
    {
        "code": 200,
        "data": [
            {
                "title": "热搜标题",
                "heat": 12345,
                "url": "https://...",
                "label": ""
            }
        ]
    }

    注意：此处是适配约定。
    使用其他聚合 API 时，需要根据其真实返回格式调整。
    """

    if not HOT_API_BASE:
        raise RuntimeError("没有配置备用 API")

    url = f"{HOT_API_BASE}/{platform}/"

    data = request_json(url, platform)

    if not isinstance(data, dict):
        raise ValueError("备用 API 返回结构错误")

    code = data.get("code")

    if code not in (None, 200, "200"):
        raise ValueError(
            f"备用 API 返回异常：{data.get('message', code)}"
        )

    items = data.get("data", [])

    if isinstance(items, dict):
        items = first_value(
            items.get("items"),
            items.get("list"),
            items.get("data"),
            default=[],
        )

    return normalize_items(items, platform)


# ==================================================
# 十一、单个平台抓取
# ==================================================

def fetch_one(key, conf):

    started = time.monotonic()

    errors = []

    # 第一优先级：官方接口
    try:

        items = conf["func"]()

        return key, items, {
            "status": "success",
            "count": len(items),
            "source": "official",
            "elapsed": round(
                time.monotonic() - started, 2
            ),
        }

    except Exception as e:

        errors.append(
            f"官方接口：{type(e).__name__}: {e}"
        )

        logger.warning(
            "[%s] 官方接口失败：%s",
            conf["name"], e
        )

    # 第二优先级：备用 API
    if ENABLE_FALLBACK and HOT_API_BASE:

        try:

            items = fetch_fallback(key)

            return key, items, {
                "status": "success",
                "count": len(items),
                "source": "fallback",
                "elapsed": round(
                    time.monotonic() - started, 2
                ),
                "warning": errors[0],
            }

        except Exception as e:

            errors.append(
                f"备用接口：{type(e).__name__}: {e}"
            )

            logger.warning(
                "[%s] 备用接口失败：%s",
                conf["name"], e
            )

    return key, [], {
        "status": "failed",
        "count": 0,
        "error": " | ".join(errors),
        "elapsed": round(
            time.monotonic() - started, 2
        ),
    }


# ==================================================
# 十二、读取上一次有效数据
# ==================================================

def read_old_data(path):

    try:

        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    except (OSError, ValueError):

        return {}


def get_old_items(old_data, key):

    source = as_dict(
        as_dict(old_data.get("sources")).get(key)
    )

    items = source.get("items", [])

    if not isinstance(items, list):
        return []

    result = []

    for item in items:

        item = as_dict(item)

        title = str(
            item.get("title", "")
        ).strip()

        if not title:
            continue

        result.append({
            "rank": len(result) + 1,
            "title": title,
            "heat": extract_number(item.get("heat", 0)),
            "url": str(item.get("url", "")),
            "label": str(item.get("label", "")),
        })

        if len(result) >= TOP_N:
            break

    return result


# ==================================================
# 十三、主程序
# ==================================================

def main():

    start_time = time.monotonic()

    output_path = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "hot.json"
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    old_data = read_old_data(output_path)

    all_data = {
        "update_time": datetime.now(CST).strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "sources": {},
        "status": {},
    }

    logger.info("=" * 55)
    logger.info("全网热搜开始抓取")
    logger.info("=" * 55)

    fetched = {}

    # 并发抓取
    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                fetch_one, key, conf
            ): key
            for key, conf in SOURCES.items()
        }

        for future in as_completed(futures):

            key = futures[future]

            try:

                _, items, status = future.result()

            except Exception as e:

                items = []

                status = {
                    "status": "failed",
                    "count": 0,
                    "error": str(e),
                }

            fetched[key] = (items, status)

    # 统一处理结果
    for key, conf in SOURCES.items():

        items, status = fetched[key]

        if status["status"] == "success":

            all_data["sources"][key] = {
                "name": conf["name"],
                "items": items,
            }

        else:

            # 抓取失败时保留上次有效数据
            old_items = get_old_items(
                old_data, key
            )

            if old_items:

                all_data["sources"][key] = {
                    "name": conf["name"],
                    "items": old_items,
                }

                status["status"] = "stale"
                status["count"] = len(old_items)
                status["message"] = (
                    "本次抓取失败，当前展示上次成功数据"
                )

            else:

                all_data["sources"][key] = {
                    "name": conf["name"],
                    "items": [],
                }

        all_data["status"][key] = status

    # 原子写入 JSON
    temp_path = output_path.with_suffix(".tmp")

    with open(
        temp_path,
        "w",
        encoding="utf-8",
    ) as f:

        json.dump(
            all_data,
            f,
            ensure_ascii=False,
            indent=2,
        )

    temp_path.replace(output_path)

    # 统计结果
    success_count = sum(
        1 for s in all_data["status"].values()
        if s["status"] == "success"
    )

    stale_count = sum(
        1 for s in all_data["status"].values()
        if s["status"] == "stale"
    )

    total_count = sum(
        s.get("count", 0)
        for s in all_data["status"].values()
    )

    logger.info("=" * 55)

    logger.info(
        "实时成功：%s/5",
        success_count,
    )

    logger.info(
        "使用历史缓存：%s/5",
        stale_count,
    )

    logger.info(
        "总展示数据：%s条",
        total_count,
    )

    for key, status in all_data["status"].items():

        logger.info(
            "%s：%s，%s条",
            SOURCES[key]["name"],
            status["status"],
            status["count"],
        )

        if status.get("error"):
            logger.error(
                "%s错误详情：%s",
                SOURCES[key]["name"],
                status["error"],
            )

    logger.info(
        "总耗时：%.2f秒",
        time.monotonic() - start_time,
    )

    logger.info(
        "数据文件：%s",
        output_path,
    )

    logger.info("=" * 55)


if __name__ == "__main__":
    main()
