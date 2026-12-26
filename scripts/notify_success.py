#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发送内容任务成功通知，并附带已发布页面的可访问地址。"""
import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CST = timezone(timedelta(hours=8))
SITE = "https://wangzhp.github.io"
SEND_URL = "https://sctapi.ftqq.com/{key}.send"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def load_json(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def wait_for_publish(task, expected):
    """等待 Pages 部署到最新提交，避免通知发出时链接仍未发布。"""
    if task == "hot":
        url = SITE + "/data/hot.json"
        field = "update_time"
    else:
        url = SITE + "/data/archive.json"
        field = "date"

    for attempt in range(1, 13):
        try:
            response = requests.get(url, params={"_": int(time.time())}, timeout=15)
            response.raise_for_status()
            payload = response.json()
            if task == "hot":
                ready = payload.get(field) == expected
            else:
                ready = isinstance(payload, list) and any(str(row.get(field, "")) == expected for row in payload)
            if ready:
                logging.info("GitHub Pages 已发布最新数据：%s", url)
                return
            logging.info("等待 GitHub Pages 部署（%s/12）", attempt)
        except (requests.RequestException, ValueError) as exc:
            logging.warning("检查 Pages 发布状态失败（%s/12）：%s", attempt, exc)
        time.sleep(15)

    raise RuntimeError("GitHub Pages 等待 3 分钟仍未包含本次生成的数据，暂不发送成功通知。")


def send(sendkey, title, details):
    response = requests.post(
        SEND_URL.format(key=sendkey),
        data={"title": title[:32], "desp": details},
        timeout=20
    )
    response.raise_for_status()
    result = response.json()
    if result.get("code") != 0:
        raise RuntimeError("Server酱通知失败：" + str(result.get("message") or result))
    logging.info("通知发送成功：%s", title)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=("hot", "daily"), required=True)
    args = parser.parse_args()

    sendkey = os.getenv("SERVERCHAN_SENDKEY", "").strip()
    if not sendkey:
        raise RuntimeError("缺少 GitHub Secret：SERVERCHAN_SENDKEY")
    if not sendkey.startswith("SCT"):
        raise RuntimeError("SERVERCHAN_SENDKEY 格式不正确，应为 SCT 开头的 Server酱 Turbo SendKey")

    if args.task == "hot":
        hot = load_json(ROOT / "data" / "hot.json")
        updated = str(hot.get("update_time") or "")
        if not updated:
            raise RuntimeError("data/hot.json 缺少 update_time，拒绝发送成功通知")
        wait_for_publish("hot", updated)
        success_count = sum(
            1 for status in (hot.get("status") or {}).values()
            if isinstance(status, dict) and status.get("status") == "success"
        )
        total = len(hot.get("sources") or {})
        link = SITE + "/"
        failed_names = [
            str(value.get("name") or key)
            for key, value in (hot.get("status") or {}).items()
            if isinstance(value, dict) and value.get("status") != "success"
        ]
        title = "热搜榜更新成功" if success_count == total else "热搜榜更新完成（部分平台异常）"
        details = (
            "全网热搜榜数据已更新。\n\n"
            f"更新时间：{updated}\n"
            f"本次成功采集平台：{success_count}/{total}\n"
        )
        if failed_names:
            details += "异常平台：" + "、".join(failed_names) + "\n"
        details += f"\n[打开热搜榜首页]({link})"
        send(sendkey, title, details)
        return

    daily = load_json(ROOT / "data" / "daily.json")
    date = str(daily.get("date") or datetime.now(CST).strftime("%Y-%m-%d"))
    article = daily.get("article") or {}
    article_url = str(article.get("url") or f"{SITE}/articles/{date}.html")
    digest_url = f"{SITE}/daily.html#digest-{date}"
    if not article.get("title") or not daily.get("digest_markdown"):
        raise RuntimeError("日报或文章内容不完整，拒绝发送成功通知")

    wait_for_publish("daily", date)
    send(
        sendkey,
        "每日热点日报生成成功",
        f"日期：{date}\n"
        f"日报条目：{daily.get('digest_count') or daily.get('topic_count') or 0}\n\n"
        f"[查看当日日报并复制全文]({digest_url})"
    )
    send(
        sendkey,
        "AI热点文章生成成功",
        f"文章标题：{article.get('title', '')}\n"
        f"日期：{date}\n\n"
        f"[阅读文章并复制全文]({article_url})"
    )


if __name__ == "__main__":
    main()
