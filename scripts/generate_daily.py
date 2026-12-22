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
        try:
            old_daily=json.loads(DAILY.read_text(encoding="utf-8"))
            old_body=str((old_daily.get("article") or {}).get("markdown") or "")
            old_length=len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]",old_body))
            if old_length>=1600:
                logging.info("今日文章已有 %s 个中文字符，跳过重复生成",old_length); return
            logging.warning("今日已有文章仅 %s 个中文字符，低于 1600 字，将重新生成",old_length)
        except (OSError,ValueError,TypeError):
            logging.warning("今日文章数据不完整，将重新生成")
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
    api_key=os.getenv("DASHSCOPE_API_KEY","").strip()
    if not api_key: raise RuntimeError("缺少 GitHub Secret：DASHSCOPE_API_KEY（阿里云百炼 API Key）")
    # 默认使用百炼北京地域兼容接口；如 API Key 属于其他地域，请设置 DASHSCOPE_BASE_URL 为该地域控制台提供的地址。
    base=(os.getenv("DASHSCOPE_BASE_URL","").strip() or "https://dashscope.aliyuncs.com/compatible-mode/v1").rstrip("/")
    model=os.getenv("DASHSCOPE_MODEL","qwen4-max")
    prompt=(f"""
你是一位有多年经验的微信公众号主编，擅长把多平台热榜整理成有信息密度、有观点、有阅读节奏的原创深度推文。
请根据下方热点素材，写一篇真正完整、可直接进入人工审核流程的微信公众号文章，而不是短摘要、新闻提纲或几段泛泛评论。

【篇幅硬性要求】
- 正文目标为 2200—3000 个中文字符（不含标题、摘要和 Markdown 标记），绝对不得少于 1600 个中文字符。
- 正文必须完整写完，不允许写到一半突然结束，不允许用省略号代替内容。
- 设置 5—7 个二级标题（使用 ##），每个标题下至少写 2—3 个完整自然段；开头和结尾也要有独立段落。

【内容要求】
1. 从热点中选择 4—6 个有代表性的议题，形成一条清晰主线；不要把所有热榜逐条复述。
2. 每个议题都展开“热点现象—公众为什么关注—背后的现实问题/不同视角—值得进一步观察什么”，不能只换一种说法重复标题。
3. 解释不同热点之间的联系，给出具体、审慎、有价值的观察或建议；避免空洞口号、机械排比和泛泛而谈。
4. 语言自然、克制、有温度，像成熟公众号作者；段落长短有变化，适当使用设问和转折，不写成学术论文。
5. 不得虚构采访、当事人原话、新闻细节、统计数字、政策原文、因果关系或权威结论。输入只有热榜标题、平台、排名、热度和链接，不得假装读过链接或新闻全文。
6. 标题不足以证实的内容，使用“从热榜标题看”“仍需以权威报道为准”等表述，并明确事实边界。
7. 不要对单一热榜标题过度推断；多个平台出现相近话题，只能说明相关话题受到关注，不能据此推断事件真相。
8. 不得通过重复观点、重复结论、堆砌形容词来凑字数。
9. 文章应包含：有吸引力的主标题、简洁摘要、能抓住读者的开篇、5—7 个有观点的小标题、深入展开的分析、自然有力的结尾。
10. 只返回严格 JSON 对象，字段为 title、summary、content。content 是完整 Markdown 正文，不要在正文开头重复主标题，不要输出代码围栏或 JSON 以外的说明。

【建议结构】
- 开篇：结合日期、节气或当天热榜的整体反差，引出核心问题，写 2—3 段。
- 主体：5—7 个 ## 小标题，每节 2—3 个有实质内容的自然段。
- 综合观察：把不同热点放在一起，分析共同反映的社会情绪或现实关切。
- 结尾：留下清晰观点和值得持续关注的问题。
- 文末可增加“信息边界说明”，说明本文依据公开热榜标题进行观察，不替代新闻事实核查。

日期：{date}
热榜更新时间：{data.get("update_time","未知")}
热点素材（仅代表采集时的公开热榜，不代表已核实的新闻全文）：
{json.dumps(topics[:35],ensure_ascii=False)}
""") 
    try:
        resp=requests.post(base+"/chat/completions",headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
          json={"model":model,"messages":[{"role":"system","content":"你是一名严谨的中文新媒体编辑，优先保证事实边界与可读性。"},{"role":"user","content":prompt}],"temperature":0.7,"max_tokens":8192,"enable_thinking":False,"response_format":{"type":"json_object"},"stream":False},timeout=120)
    except requests.Timeout as exc:
        raise RuntimeError("阿里云百炼请求超时，请稍后重新运行。") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"连接阿里云百炼失败：{exc}") from exc

    if resp.status_code == 401:
        raise RuntimeError("百炼 API 认证失败（HTTP 401）。请检查 DASHSCOPE_API_KEY 是否正确，并确认 API Key 与 DASHSCOPE_BASE_URL 属于同一地域。")
    if resp.status_code == 402:
        raise RuntimeError("百炼账户/模型额度不足（HTTP 402）。请检查 qwen4-max 的免费额度是否已领取、是否已耗尽，以及“免费额度用完即停”设置。")
    if resp.status_code == 403:
        raise RuntimeError("百炼 API 无访问权限（HTTP 403）。请确认已在对应地域开通 qwen4-max 服务，并检查账号权限。")
    if resp.status_code == 404:
        raise RuntimeError("百炼接口或模型不存在（HTTP 404）。请检查 DASHSCOPE_BASE_URL 和模型 ID qwen4-max。")
    if resp.status_code == 429:
        raise RuntimeError("百炼请求频率超限（HTTP 429）。请稍后重试，或检查 qwen4-max 的 RPM/TPM 限流。")
    if not resp.ok:
        detail=resp.text[:1000].replace(api_key,"[已隐藏]")
        raise RuntimeError(f"百炼 API 请求失败（HTTP {resp.status_code}）：{detail}")

    def parse_article_payload(value, stage):
        """兼容模型返回 JSON 对象、单元素数组及文本内容块。"""
        if isinstance(value, list):
            candidates=[x for x in value if isinstance(x,dict) and any(k in x for k in ("title","summary","content"))]
            if candidates:
                value=candidates[0]
            elif value and all(isinstance(x,str) for x in value):
                value="".join(value)
            else:
                raise RuntimeError(f"{stage}返回了无法识别的 JSON 数组，本次不保存文章。")
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            raise RuntimeError(f"{stage}返回内容类型异常：{type(value).__name__}，本次不保存文章。")
        raw=value.strip()
        raw=re.sub(r"^\x60{3}(?:json)?\\s*|\\s*\x60{3}$","",raw,flags=re.I)
        try:
            parsed=json.loads(raw)
        except ValueError as exc:
            raise RuntimeError(f"{stage}不是有效 JSON，本次不保存文章。") from exc
        if isinstance(parsed,list):
            candidates=[x for x in parsed if isinstance(x,dict) and any(k in x for k in ("title","summary","content"))]
            if candidates:
                return candidates[0]
        if not isinstance(parsed,dict):
            raise RuntimeError(f"{stage}顶层结构不是 JSON 对象，本次不保存文章。")
        return parsed

    def get_message_text(content):
        if isinstance(content,str):
            return content
        if isinstance(content,list):
            parts=[]
            for part in content:
                if isinstance(part,str):
                    parts.append(part)
                elif isinstance(part,dict) and isinstance(part.get("text"),str):
                    parts.append(part["text"])
            return "\\n".join(parts)
        return ""

    try:
        raw=resp.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("百炼返回内容格式异常，未找到 choices[0].message.content。") from exc
    obj=parse_article_payload(get_message_text(raw),"Qwen 首次生成")
    title=str(obj.get("title") or "").strip()[:80]
    summary=str(obj.get("summary") or "").strip()[:300]
    body=str(obj.get("content") or "").strip()
    if not title or not body: raise RuntimeError("AI 返回内容缺少标题或正文")

    def cjk_count(value):
        return len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]",value or ""))

    body_length=cjk_count(body)
    if body_length<1600:
        logging.warning("首次生成正文仅 %s 个中文字符，低于 1600 字，触发一次完整重写",body_length)
        expand_prompt=prompt+"""
【重要：重新完整撰写】
上一次正文篇幅不足。请重新写一篇完整文章，不要只补充几段，也不要缩写。
确保正文至少 1600 个中文字符，目标 2200—3000 字；必须有 5—7 个二级标题，每个标题下至少 2—3 个完整段落。每段提供新的分析或视角，不得重复凑字数。
仍然只返回 title、summary、content 三个字段组成的严格 JSON。
"""
        retry=requests.post(base+"/chat/completions",
          headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
          json={"model":model,"messages":[{"role":"system","content":"你是严谨、成熟的中文微信公众号主编，必须完整执行篇幅要求。"},{"role":"user","content":expand_prompt}],"temperature":0.75,"max_tokens":8192,"enable_thinking":False,"response_format":{"type":"json_object"},"stream":False},timeout=180)
        if retry.status_code==401: raise RuntimeError("百炼 API 认证失败（HTTP 401），请检查 DASHSCOPE_API_KEY。")
        if retry.status_code==402: raise RuntimeError("百炼免费额度不足（HTTP 402），请检查 qwen4-max 额度。")
        if retry.status_code==429: raise RuntimeError("百炼请求频率超限（HTTP 429），请稍后重试。")
        if not retry.ok: raise RuntimeError(f"百炼重写请求失败（HTTP {retry.status_code}）：{retry.text[:800]}")
        try:
            retry_choice=retry.json()["choices"][0]
            if retry_choice.get("finish_reason")=="length":
                raise RuntimeError("Qwen 重写结果达到 Token 上限，疑似被截断；本次不保存文章。")
            retry_content=get_message_text(retry_choice["message"]["content"])
            retry_obj=parse_article_payload(retry_content,"Qwen 重写")
            retry_title=str(retry_obj.get("title") or "").strip()[:80]
            retry_summary=str(retry_obj.get("summary") or "").strip()[:300]
            retry_body=str(retry_obj.get("content") or "").strip()
        except (ValueError,KeyError,IndexError,TypeError) as exc:
            raise RuntimeError("Qwen 重写结果不是完整 JSON，本次不保存文章。") from exc
        if retry_title and retry_body:
            title,summary,body=retry_title,retry_summary,retry_body
            body_length=cjk_count(body)
        if body_length<1600:
            raise RuntimeError(f"AI 正文仍然过短：{body_length} 个中文字符，要求至少 1600 字；本次不会覆盖已有文章，也不会进入推送步骤。")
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
    # 更新每日内容归档：保留历史日期，按日期去重并倒序排列
    archive_path=ROOT/"data/archive.json"
    try:
        archive=json.loads(archive_path.read_text(encoding="utf-8")) if archive_path.exists() else []
        if not isinstance(archive,list): archive=[]
    except (OSError,ValueError,TypeError):
        archive=[]
    archive_item={
        "date":date,
        "generated_at":datetime.now(CST).isoformat(),
        "hot_update_time":data.get("update_time"),
        "digest_markdown":"\n".join(digest),
        "article":{
            "title":title,"summary":summary,
            "markdown_path":"articles/"+date+".md",
            "html_path":"articles/"+date+".html",
            "url":url
        }
    }
    archive=[item for item in archive if item.get("date")!=date]
    archive.append(archive_item)
    archive.sort(key=lambda item:str(item.get("date","")),reverse=True)
    archive_path.write_text(json.dumps(archive,ensure_ascii=False,indent=2),encoding="utf-8")
    logging.info("日报和公众号文章生成成功，正文约 %s 个中文字符",body_length)

if __name__=="__main__": main()
