#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import hashlib, json, logging, os
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
DAILY=ROOT/"data/daily.json"; STATE_DIR=ROOT/"data/push"
CST=timezone(timedelta(hours=8))
logging.basicConfig(level=logging.INFO,format="%(asctime)s [%(levelname)s] %(message)s")

def read_state(date):
    path=STATE_DIR/(date+".json")
    if path.exists():
        try: return json.loads(path.read_text(encoding="utf-8"))
        except Exception: logging.warning("推送状态文件损坏，将重新初始化")
    return {"date":date,"digest_sent":False,"article_sent":False}

def save_state(state):
    STATE_DIR.mkdir(parents=True,exist_ok=True)
    path=STATE_DIR/(state["date"]+".json"); tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(path)

def send(sendkey,title,markdown):
    if not sendkey.startswith("SCT"):
        raise RuntimeError("SERVERCHAN_SENDKEY 应使用 Server酱 Turbo 的 SCT 开头 SendKey")
    response=requests.post("https://sctapi.ftqq.com/"+sendkey+".send",
        data={"title":title[:32],"desp":markdown},timeout=30)
    response.raise_for_status()
    result=response.json()
    if result.get("code")!=0:
        raise RuntimeError("Server酱推送失败："+str(result.get("message") or result))
    return result

def main():
    if not DAILY.exists(): raise FileNotFoundError("data/daily.json 不存在，请先运行 generate_daily.py")
    key=os.getenv("SERVERCHAN_SENDKEY","").strip()
    if not key: raise RuntimeError("缺少 GitHub Secret：SERVERCHAN_SENDKEY")
    daily=json.loads(DAILY.read_text(encoding="utf-8"))
    date=daily.get("date") or datetime.now(CST).strftime("%Y-%m-%d")
    state=read_state(date)
    if not state.get("digest_sent"):
        send(key,"每日热点日报｜"+date,daily.get("digest_markdown","")[:18000])
        state["digest_sent"]=True
        state["digest_sent_at"]=datetime.now(CST).isoformat()
        save_state(state)
        logging.info("热点日报微信推送成功")
    else: logging.info("热点日报已推送，跳过")
    article=daily.get("article",{})
    article_markdown=str(article.get("markdown",""))
    article_fingerprint=hashlib.sha256((str(article.get("title",""))+"\n"+article_markdown+"\n"+str(article.get("url",""))).encode("utf-8")).hexdigest()
    if (not state.get("article_sent")) or state.get("article_hash")!=article_fingerprint:
        body="# "+str(article.get("title","今日AI热点文章"))+"\n\n> "+str(article.get("summary",""))+"\n\n"+article_markdown+"\n\n---\n[打开网页阅读完整文章]("+str(article.get("url",""))+")"
        send(key,"AI热点文章｜"+date,body[:18000])
        state["article_sent"]=True
        state["article_hash"]=article_fingerprint
        state["article_sent_at"]=datetime.now(CST).isoformat()
        save_state(state)
        logging.info("AI文章微信推送成功（内容版本已更新或尚未推送）")
    else: logging.info("当前版本 AI 文章已推送，跳过")
    logging.info("双重微信推送流程完成")

if __name__=="__main__": main()
