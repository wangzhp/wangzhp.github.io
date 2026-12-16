#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全网热搜抓取脚本
数据源：微博、知乎、百度、抖音、今日头条
输出：data/hot.json
"""
import requests
import json
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta

# 北京时间
CST = timezone(timedelta(hours=8))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
TIMEOUT = 10
TOP_N = 20  # 每个平台取前20条


def fetch_weibo():
    """微博热搜"""
    url = "https://weibo.com/ajax/side/hotSearch"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    data = resp.json()
    items = data.get("data", {}).get("realtime", [])
    result = []
    for i, item in enumerate(items[:TOP_N], 1):
        result.append({
            "rank": i,
            "title": item.get("word", ""),
            "heat": item.get("num", 0),
            "url": f"https://s.weibo.com/weibo?q=%23{item.get('word', '')}%23",
            "label": item.get("label_name", ""),
        })
    return result


def fetch_zhihu():
    """知乎热榜"""
    url = "https://www.zhihu.com/api/v3/feed/topstory/hot-lists/total?limit=50"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    data = resp.json()
    items = data.get("data", [])
    result = []
    for i, item in enumerate(items[:TOP_N], 1):
        detail = item.get("detail_text", "")
        # 提取纯数字热度
        heat = 0
        if detail:
            digits = "".join(filter(str.isdigit, detail))
            heat = int(digits) if digits else 0
        target = item.get("target", {})
        qid = target.get("id", "")
        result.append({
            "rank": i,
            "title": target.get("title_area", {}).get("text", "") or item.get("title", ""),
            "heat": heat,
            "url": f"https://www.zhihu.com/question/{qid}" if qid else "",
            "label": "",
        })
    return result


def fetch_baidu():
    """百度热搜"""
    url = "https://top.baidu.com/api/board?platform=wise&tab=realtime"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    data = resp.json()
    cards = data.get("data", {}).get("cards", [])
    items = []
    for card in cards:
        items.extend(card.get("content", []))
    result = []
    for i, item in enumerate(items[:TOP_N], 1):
        result.append({
            "rank": i,
            "title": item.get("word", "") or item.get("title", ""),
            "heat": item.get("hotScore", 0),
            "url": item.get("url", ""),
            "label": item.get("tag", ""),
        })
    return result


def fetch_douyin():
    """抖音热榜"""
    url = "https://www.douyin.com/aweme/v1/web/hot/search/list/"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    data = resp.json()
    items = data.get("data", {}).get("word_list", [])
    result = []
    for i, item in enumerate(items[:TOP_N], 1):
        result.append({
            "rank": i,
            "title": item.get("word", ""),
            "heat": item.get("hot_value", 0),
            "url": f"https://www.douyin.com/search/{item.get('word', '')}",
            "label": "",
        })
    return result


def fetch_toutiao():
    """今日头条热榜"""
    url = "https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc"
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    data = resp.json()
    items = data.get("data", [])
    result = []
    for i, item in enumerate(items[:TOP_N], 1):
        result.append({
            "rank": i,
            "title": item.get("Title", ""),
            "heat": item.get("HotValue", 0),
            "url": item.get("Url", ""),
            "label": item.get("Label", ""),
        })
    return result


# 数据源注册表
SOURCES = {
    "weibo": {"name": "微博", "func": fetch_weibo},
    "zhihu": {"name": "知乎", "func": fetch_zhihu},
    "baidu": {"name": "百度", "func": fetch_baidu},
    "douyin": {"name": "抖音", "func": fetch_douyin},
    "toutiao": {"name": "今日头条", "func": fetch_toutiao},
}


def main():
    all_data = {
        "update_time": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
        "sources": {},
        "status": {},
    }

    for key, conf in SOURCES.items():
        print(f"[{conf['name']}] 开始抓取...")
        try:
            items = conf["func"]()
            all_data["sources"][key] = {
                "name": conf["name"],
                "items": items,
            }
            all_data["status"][key] = {
                "status": "success",
                "count": len(items),
            }
            print(f"[{conf['name']}] 成功，共 {len(items)} 条")
        except Exception as e:
            print(f"[{conf['name']}] 抓取失败: {e}")
            all_data["sources"][key] = {
                "name": conf["name"],
                "items": [],
            }
            all_data["status"][key] = {
                "status": "failed",
                "error": str(e),
            }
        time.sleep(1)  # 礼貌性间隔，避免触发风控

    # 写入文件
    out_path = Path(__file__).parent.parent / "data" / "hot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)
    print(f"数据已写入: {out_path}")


if __name__ == "__main__":
    main()
