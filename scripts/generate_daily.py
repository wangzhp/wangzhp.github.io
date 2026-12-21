#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, logging, os, re
from datetime import datetime, timezone, timedelta
from html import escape
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
HOT=ROOT/"data/hot.json"; DAILY=ROOT/"data/daily.json"; ART=ROOT/"articles"
CST=timezone(timedelta(hours=8))
logging.basicConfig(level=logging.INFO,format="%(asctime)s [%(levelname)s] %(message)s")

def main():
    date=datetime.now(CST).strftime("%Y-%m-%d")
    md_path=ART/(date+".md"); html_path=ART/(date+".html")
    if md_path.exists() and DAILY.exists():
        logging.info("今日文章已存在，跳过 AI 重复生成"); return
    data=json.loads(HOT.read_text(encoding="utf-8"))
    topics=[]; seen=set()
    for key,source in data.get("sources",{}).items():
        if not isinstance(source,dict): continue
        for item in source.get("items",[])[:12]:
            title=str(item.get("title") or "").strip()
            norm=re.sub(r"\s+","",title).lower()
            if not title or norm in seen: continue
            seen.add(norm)
            topics.append({"source":source.get("name") or key,"rank":item.get("rank",""),"title":title,"heat":item.get("heat",0),"url":str(item.get("url") or "")})
    if len(topics)<3: raise RuntimeError("有效热点不足 3 条，停止生成")
    digest=[f"# 每日热点日报｜{date}","",f"> 数据更新时间：{data.get('update_time','未知')}（北京时间）",""]
    for key,source in data.get("sources",{}).items():
        state=(data.get("status") or {}).get(key,{}).get("status","unknown")
        suffix="（沿用上次数据）" if state=="stale" else ("（暂不可用）" if state=="failed" else "")
        digest.append("## "+str(source.get("name") or key)+suffix)
        items=source.get("items",[])[:8]
        if not items: digest.append("- 暂无有效数据")
        for item in items:
            title=str(item.get("title") or "").strip(); url=str(item.get("url") or "").strip()
            heat=item.get("heat",0); hs=("｜热度："+str(heat)) if heat not in (None,"",0,"0") else ""
            digest.append("- ["+title+"]("+url+")"+hs if url.startswith(("http://","https://")) else "- "+title+hs)
        digest.append("")
    digest.extend(["---","来源为各平台公开热榜，排名和热度以采集时页面为准。"])
    api_key=os.getenv("DEEPSEEK_API_KEY","").strip()
    if not api_key: raise RuntimeError("缺少 GitHub Secret：DEEPSEEK_API_KEY")
    base=os.getenv("DEEPSEEK_BASE_URL","https://api.deepseek.com").rstrip("/")
    model=os.getenv("DEEPSEEK_MODEL","deepseek-flash")
    prompt=("请根据这些平台热榜标题，写一篇适合微信公众号的原创热点观察文章。"
      "输入只有标题、平台、排名和链接，不能假装阅读过新闻全文；不得编造人物、时间、地点、数据或事件细节。"
      "不确定的事实明确标注待核实。文章含标题、导语、3至5个小标题、分析和结尾，约1000至1500中文字符。"
      "只返回严格 JSON，不要代码围栏，格式："
      '{"title":"文章标题","summary":"不超过100字摘要","content":"Markdown正文"}。'
      "\n日期："+date+"\n热点数据："+json.dumps(topics[:30],ensure_ascii=False))
    resp=requests.post(base+"/chat/completions",headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
      json={"model":model,"messages":[{"role":"system","content":"你是一名严谨的中文新媒体编辑，优先保证事实边界与可读性。"},{"role":"user","content":prompt}],"temperature":0.7,"response_format":{"type":"json_object"},"stream":False},timeout=90)
    resp.raise_for_status()
    raw=resp.json()["choices"][0]["message"]["content"].strip()
    obj=json.loads(raw)
    title=str(obj.get("title") or "").strip()[:80]
    summary=str(obj.get("summary") or "").strip()[:300]
    body=str(obj.get("content") or "").strip()
    if not title or not body: raise RuntimeError("AI 返回内容缺少标题或正文")
    ART.mkdir(parents=True,exist_ok=True)
    md_path.write_text("# "+title+"\n\n> "+summary+"\n\n"+body+"\n",encoding="utf-8")
    def render(md):
        out=[]; in_list=False
        for rawline in md.splitlines():
            line=rawline.strip()
            if line.startswith(("- ","* ")):
                if not in_list: out.append("<ul>"); in_list=True
                out.append("<li>"+escape(line[2:])+"</li>"); continue
            if in_list: out.append("</ul>"); in_list=False
            if not line: continue
            if line.startswith("### "): out.append("<h3>"+escape(line[4:])+"</h3>")
            elif line.startswith("## "): out.append("<h2>"+escape(line[3:])+"</h2>")
            elif line.startswith("# "): out.append("<h2>"+escape(line[2:])+"</h2>")
            elif line.startswith("> "): out.append("<blockquote>"+escape(line[2:])+"</blockquote>")
            else: out.append("<p>"+escape(line)+"</p>")
        if in_list: out.append("</ul>")
        return "\n".join(out)
    url="https://wangzhp.github.io/articles/"+date+".html"
    page='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+escape(title)+'</title><style>body{max-width:820px;margin:36px auto;padding:0 18px;font:17px/1.9 system-ui,"Microsoft YaHei",sans-serif;color:#252a32;background:#f7f8fa}main{background:#fff;padding:28px;border-radius:14px}blockquote{color:#687080;border-left:4px solid #ff7548;padding-left:14px}</style></head><body><main><p><a href="/">← 返回每日热搜榜</a></p><h1>'+escape(title)+'</h1><blockquote>'+escape(summary)+'</blockquote>'+render(body)+'<hr><p>本文由 AI 辅助生成，依据公开热榜进行观察；发布前请人工核实事实。</p></main></body></html>'
    html_path.write_text(page,encoding="utf-8")
    DAILY.parent.mkdir(parents=True,exist_ok=True)
    DAILY.write_text(json.dumps({"date":date,"generated_at":datetime.now(CST).isoformat(),"hot_update_time":data.get("update_time"),"digest_markdown":"\n".join(digest),"article":{"title":title,"summary":summary,"markdown":body,"markdown_path":"articles/"+date+".md","html_path":"articles/"+date+".html","url":url},"topic_count":len(topics)},ensure_ascii=False,indent=2),encoding="utf-8")
    logging.info("日报和 AI 文章生成成功")

if __name__=="__main__": main()
