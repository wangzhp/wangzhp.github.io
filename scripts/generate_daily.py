#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, logging, os, re, difflib, time
from datetime import datetime, timezone, timedelta
from html import escape
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
HOT=ROOT/"data/hot.json"; DAILY=ROOT/"data/daily.json"; ART=ROOT/"articles"
CST=timezone(timedelta(hours=8))
logging.basicConfig(level=logging.INFO,format="%(asctime)s [%(levelname)s] %(message)s")


def post_with_connect_retry(url, *, timeout=120, **kwargs):
    """Retry transient connection failures without retrying slow model responses."""
    read_timeout = timeout[1] if isinstance(timeout, tuple) else timeout
    for attempt in range(1, 4):
        try:
            return requests.post(url, timeout=(15, read_timeout), **kwargs)
        except requests.ConnectionError:
            if attempt >= 3:
                raise
            delay = 5 * attempt
            logging.warning("AI 接口连接失败，第 %s/3 次；%s 秒后重试", attempt, delay)
            time.sleep(delay)


def dashscope_error_info(response):
    """Extract a safe, concise DashScope error code/message for actionable logs."""
    try:
        payload=response.json()
        error=payload.get("error",payload) if isinstance(payload,dict) else {}
        if not isinstance(error,dict):
            error={}
        code=str(error.get("code") or error.get("type") or "")
        message=str(error.get("message") or response.text[:500])
    except (ValueError,TypeError):
        code=""
        message=response.text[:500]
    return code, message.replace(os.getenv("DASHSCOPE_API_KEY",""),"[已隐藏]")


def main():
    date=datetime.now(CST).strftime("%Y-%m-%d")
    md_path=ART/(date+".md"); html_path=ART/(date+".html")
    if md_path.exists() and DAILY.exists():
        try:
            old_daily=json.loads(DAILY.read_text(encoding="utf-8"))
            old_body=str((old_daily.get("article") or {}).get("markdown") or "")
            old_length=len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]",old_body))
            old_digest=str(old_daily.get("digest_markdown") or "")
            old_items=old_daily.get("digest_items") or []
            generic_markers=("相关讨论持续受到关注","围绕“","具体背景、后续进展及实际影响仍需结合权威信息进一步核实","今日精选","更新时间：")
            digest_is_valid=(
                1 <= len(old_items) <= 20
                and all(isinstance(x,dict) and bool(str(x.get("title") or "").strip()) for x in old_items)
                and not re.search(r"\]\(https?://",old_digest)
                and not any(marker in old_digest for marker in generic_markers)
            )
            if old_length>1000 and digest_is_valid:
                logging.info("今日文章和新闻摘要均已生成且通过质量检查，跳过重复生成（日报 %s 条）",len(old_items)); return
            if old_length>1000:
                logging.warning("检测到今日旧日报摘要缺失或仍为模板文案，将重新生成日报和文章")
            else:
                logging.warning("今日已有文章仅 %s 个中文字符，不超过 1000 字，将重新生成",old_length)
        except (OSError,ValueError,TypeError):
            logging.warning("今日文章数据不完整，将重新生成")
    data=json.loads(HOT.read_text(encoding="utf-8"))
    # 汇总各平台新闻候选；知乎热榜以问答问题为主，按需求完全排除。
    candidates=[]
    seen_exact=set()
    source_order=(
        "weibo","baidu","douyin","toutiao",
        "thepaper","36kr","huxiu","wallstreetcn","cls"
    )
    for key in source_order:
        source=(data.get("sources") or {}).get(key,{})
        if not isinstance(source,dict):
            continue
        for item in source.get("items",[])[:20]:
            if not isinstance(item,dict):
                continue
            title=re.sub(r"\\s+"," ",str(item.get("title") or "")).strip()
            if not title:
                continue
            norm=re.sub(r"[\\W_]+","",title).lower()
            if len(norm)<4 or norm in seen_exact:
                continue
            seen_exact.add(norm)
            candidates.append({
                "id":f"{key}_{len(candidates)+1}",
                "source_key":key,
                "source":str(source.get("name") or key),
                "rank":item.get("rank",""),
                "heat":item.get("heat",0),
                "title":title[:160],
                "url":str(item.get("url") or "").strip()
            })
    if not candidates:
        raise RuntimeError("当前没有可用的热点候选数据，无法生成日报。")
    if len(candidates)<20:
        logging.warning("当前仅采集到 %s 条热点候选，将按实际有效数量生成，不因不足 20 条而中断",len(candidates))
    api_key=os.getenv("DASHSCOPE_API_KEY","").strip()
    if not api_key: raise RuntimeError("缺少 GitHub Secret：DASHSCOPE_API_KEY（阿里云百炼 API Key）")
    # 默认使用百炼北京地域兼容接口；如 API Key 属于其他地域，请设置 DASHSCOPE_BASE_URL 为该地域控制台提供的地址。
    base=(os.getenv("DASHSCOPE_BASE_URL","").strip() or "https://dashscope.aliyuncs.com/compatible-mode/v1").rstrip("/")
    model=os.getenv("DASHSCOPE_MODEL","qwen3-vl-plus")

    # 由模型跨平台合并同一事件，筛选最值得关注的 20 条热点；日报仅展示标题。
    digest_candidates=json.dumps(candidates[:180],ensure_ascii=False)
    digest_prompt=f"""
你是中文新闻编辑。请从不同平台采集的候选新闻中，编辑一份面向普通读者的每日热点日报。
必须跨平台综合筛选，不得按应用/平台分组罗列。知乎数据已由程序排除，不得补入知乎问题。

编辑规则：
1. 最终目标输出 20 条独立热点；如果候选中确实不足 20 条有新闻价值的独立事件，可以按实际数量输出，不得编造凑数。
2. 对同一新闻事件、同一人物事件、同一政策/产品发布的不同标题进行语义去重。跨平台重复只保留一条，source_ids 可包含多个候选 id。
3. 按综合新闻价值排序：公共影响、时效性、社会关注度、跨平台出现情况优先；兼顾社会民生、国内外时事、财经科技、文娱体育等，但不要为类别配额牺牲新闻价值。
4. 排除纯粹的知乎式提问、主观求看法、无事实内容的灌水话题、营销软文、纯粉圈应援和明显重复/低价值标题。其他平台如果只是提问句且没有明确新闻事件，也排除。
5. 每条只输出一个准确、清晰的新闻标题，不生成简要描述，不附加新闻链接。
6. 不要提及平台名称、热搜、榜单、排名或采集过程；不要添加点评、评论或预测。
7. 只返回 JSON 对象：{{"items":[{{"title":"新闻标题","source_ids":["候选id"]}}]}}。source_ids 必须来自输入候选，且每条至少一个。

日期：{date}
候选新闻：
{digest_candidates}
"""
    digest_items=[]
    try:
        digest_resp=post_with_connect_retry(base+"/chat/completions",
          headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
          json={"model":model,"messages":[
            {"role":"system","content":"你是严谨的中文新闻编辑，擅长跨来源事件聚类、去重和新闻价值排序。"},
            {"role":"user","content":digest_prompt}
          ],"temperature":0.25,"max_tokens":5000,"enable_thinking":False,
          "response_format":{"type":"json_object"},"stream":False},timeout=150)
        if not digest_resp.ok:
            raise RuntimeError(f"HTTP {digest_resp.status_code}: {digest_resp.text[:500]}")
        digest_obj=digest_resp.json()["choices"][0]["message"]["content"]
        if isinstance(digest_obj,str):
            digest_obj=json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",digest_obj.strip(),flags=re.I))
        if isinstance(digest_obj,list):
            digest_obj=next((x for x in digest_obj if isinstance(x,dict) and "items" in x),{})
        digest_items=digest_obj.get("items",[]) if isinstance(digest_obj,dict) else []
        if not isinstance(digest_items,list):
            digest_items=[]
    except (requests.RequestException,RuntimeError,ValueError,KeyError,IndexError,TypeError) as exc:
        # 初筛模型异常不终止流程，后续按平台热度/排名从原始候选中兜底筛选。
        logging.warning("AI 热点初筛失败，忽略本次初筛结果并使用原始候选排序：%s",exc)
        digest_items=[]

    candidate_by_id={item["id"]:item for item in candidates}
    curated=[]
    used_candidate_ids=set()
    seen_events=[]

    def clean_title(value):
        return re.sub(r"\s+"," ",str(value or "")).strip()

    def similar_title(left,right):
        a=re.sub(r"[\W_]+","",left).lower()
        b=re.sub(r"[\W_]+","",right).lower()
        if not a or not b:
            return False
        if a in b or b in a:
            return min(len(a),len(b))>=5
        if difflib.SequenceMatcher(None,a,b).ratio()>=0.56:
            return True
        pairs_a={a[i:i+2] for i in range(len(a)-1)}
        pairs_b={b[i:i+2] for i in range(len(b)-1)}
        overlap=len(pairs_a & pairs_b)/max(1,min(len(pairs_a),len(pairs_b)))
        return overlap>=0.38

    def add_curated(title,description,matched):
        title=clean_title(title)[:100]
        description=clean_title(description)[:180]
        if not title or not matched:
            return False
        if any(similar_title(title,old["title"]) for old in seen_events):
            return False
        urls=[x["url"] for x in matched if x.get("url","").startswith(("http://","https://"))]
        source_names=list(dict.fromkeys(x["source"] for x in matched))
        curated.append({
            "title":title,
            "description":description,
            "url":urls[0] if urls else "",
            "sources":source_names,
            "evidence_titles":list(dict.fromkeys(x["title"] for x in matched))
        })
        seen_events.append({"title":title})
        used_candidate_ids.update(x["id"] for x in matched)
        return True

    # 优先采用模型筛选结果。source_ids 不可靠时，再按标题与候选标题进行相似度匹配。
    for item in digest_items:
        if len(curated)>=20:
            break
        if not isinstance(item,dict):
            continue
        title=clean_title(item.get("title"))
        description=clean_title(item.get("description"))
        ids=item.get("source_ids") or []
        if isinstance(ids,str):
            ids=[ids]
        matched=[candidate_by_id[x] for x in ids if isinstance(x,str) and x in candidate_by_id]
        if not matched and title:
            ranked=sorted(
                candidates,
                key=lambda x:difflib.SequenceMatcher(
                    None,
                    re.sub(r"[\W_]+","",title).lower(),
                    re.sub(r"[\W_]+","",x["title"]).lower()
                ).ratio(),
                reverse=True
            )
            if ranked:
                best=ranked[0]
                ratio=difflib.SequenceMatcher(
                    None,
                    re.sub(r"[\W_]+","",title).lower(),
                    re.sub(r"[\W_]+","",best["title"]).lower()
                ).ratio()
                if ratio>=0.30:
                    matched=[best]
        if matched:
            add_curated(title,description,matched)

    # 模型可能少返回条目或 source_ids 格式不一致。用原始候选按各平台排名补足，
    # 绝不因模型输出少量/错误 ID 让整份日报失败。
    fallback_candidates=sorted(
        candidates,
        key=lambda x:(
            -1.0/max(1,int(x.get("rank") or 25)),
            -float(x.get("heat") or 0)
        )
    )
    for candidate in fallback_candidates:
        if len(curated)>=20:
            break
        if candidate["id"] in used_candidate_ids:
            continue
        title=clean_title(candidate["title"])
        if re.search(r"(如何看待|怎么看|怎么评价|为什么|是否应该|值不值得|有哪些|怎么办)[？?]?$",title):
            continue
        # 避免把同一事件在不同平台的重复标题再次加入。
        if any(similar_title(title,old["title"]) for old in seen_events):
            continue
        # 先保留空描述，待最终入选名单确定后统一生成新闻摘要，避免模板化兜底文案。
        add_curated(title,"",[candidate])

    if not curated:
        raise RuntimeError("原始候选经过去重和过滤后没有可用热点，无法生成日报。")
    logging.info("热点标题筛选完成：保留 %s 条，目标最多 20 条",len(curated))

    # 日报只展示热点标题，不追加来源链接和简要描述。
    digest=[f"# 每日热点日报｜{date}",""]
    for index,item in enumerate(curated,1):
        digest.append(f"## {index}. {item['title']}")
    # 文章创作也只接收热点标题，避免摘要和链接混入标题清单。
    topics=[{"title":item["title"]} for item in curated]
    prompt=(f"""
你是一位长期写作的中文微信公众号作者，熟悉普通人的生活处境，擅长从公共事件和社会话题中找到值得讨论的切口。请先阅读素材，在内部完成选题判断，再只围绕最值得写、彼此有联系的一个核心主题（必要时带出 1—2 个相关话题），写成一篇有真实阅读感、能引发读者讨论或共鸣的原创公众号文章。

【最重要的写作目标】
读者看到的应该是一篇自然、完整、有观点的文章，而不是热点汇总、新闻播报、数据盘点或 AI 生成的评论稿。素材只是帮助你发现选题的编辑资料，不是文章的叙述对象。

【选题要求】
1. 不要贪多。优先选择有现实影响、情绪张力、讨论空间或普遍生活关联的主题；宁可把一个问题讲透，也不要把多个不相关话题硬拼在一起。
2. 选择主题时考虑：它为什么会让普通人关心？背后有什么真实的生活压力、利益冲突、观念差异或社会变化？读者能从中看到什么？
3. 如果素材之间缺乏自然联系，就只写其中最有价值的一个主题，不要为了覆盖素材而拼盘。
4. 不要为了追逐流量选择耸动、猎奇或缺乏事实基础的角度。

【成文要求】
1. 文章要有明确主旨和鲜明但审慎的作者观点。可以提出问题、表达判断，也可以呈现不同立场，但不要故作深刻或强行上价值。
2. 开头尽快进入具体问题或生活感受，不要写“今天的热搜”“打开热搜榜”“在各大平台刷屏”等引导语，也不要用日期、节气、平台排名作为开场。
3. 正文严禁出现“热搜榜、热榜、热搜、榜单、排名、热度、平台热议、冲上榜单、登上热搜”等描述素材来源的词语；不要提及文章是根据热点素材、榜单或采集数据写成的。
4. 不要逐条复述素材标题，不要写成“现象—原因—影响—建议”的模板化分析，也不要机械使用“首先、其次、最后”“值得注意的是”“归根结底”“从某种意义上说”等 AI 套话。
5. 用自然的中文表达，像一个有观察、有判断、愿意和读者平等交流的成熟作者。句子长短有变化，段落不要整齐划一；允许有适度口语感、反问和留白，但避免网络段子堆砌。
6. 可以用日常生活中的常见场景帮助读者理解，但不得编造具体人物、采访、亲历故事、对话或案例。不要假装自己有真实生活经历。
7. 不得虚构新闻细节、当事人原话、统计数字、政策内容、专家观点、因果关系或权威结论。素材只有标题时，不要把标题当成已经核实的事实；对无法确认的细节不要展开断言。尽量把文章落在可成立的社会观察、普遍处境和观点讨论上。
8. 不要为了凑篇幅反复解释同一观点，不要堆砌形容词、口号或空洞建议。每一段都应提供新的信息、观察或推进。
9. 结尾自然收束，留下一个值得思考的问题或有分寸的判断，不要强行升华，不要写“愿我们……”之类的万能鸡汤。
10. 文章应适合公众号直接排版阅读：主标题有吸引力但不标题党；摘要简洁、有信息量；正文建议 1200—1800 个中文字符，必须超过 1000 个中文字符；设置 3—5 个自然的小标题（使用 ##），不必为了结构完整硬凑标题。开头和结尾均应有完整段落。
11. 只返回严格 JSON 对象，字段为 title、summary、content。content 是完整 Markdown 正文，不要在正文开头重复主标题，不要输出代码围栏或 JSON 以外的说明。

【内部编辑流程】
- 先从素材中挑选最有讨论价值的主题，不要把挑选过程写进文章。
- 再确定一个能贯穿全文的核心问题和作者立场。
- 最后围绕核心问题写成完整文章；其他素材只有在能自然补充论证时才使用。
- 输出前自行检查：是否像真人作者写给普通读者？是否提到了热搜或榜单？是否存在未经证实的具体事实？是否有重复段落和套话？如有，先自行修改。

日期：{date}
编辑参考素材（仅供你判断选题与理解话题，不得在成文中提及素材来源）：
{json.dumps(topics[:35],ensure_ascii=False)}
""")
    try:
        resp=post_with_connect_retry(base+"/chat/completions",headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
          json={"model":model,"messages":[{"role":"system","content":"你是一名严谨的中文新媒体编辑，优先保证事实边界与可读性。"},{"role":"user","content":prompt}],"temperature":0.7,"max_tokens":8192,"enable_thinking":False,"response_format":{"type":"json_object"},"stream":False},timeout=120)
    except requests.Timeout as exc:
        raise RuntimeError("阿里云百炼请求超时，请稍后重新运行。") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"连接阿里云百炼失败：{exc}") from exc

    if resp.status_code == 401:
        raise RuntimeError("百炼 API 认证失败（HTTP 401）。请检查 DASHSCOPE_API_KEY 是否正确，并确认 API Key 与 DASHSCOPE_BASE_URL 属于同一地域。")
    if resp.status_code in (402,403):
        error_code,error_message=dashscope_error_info(resp)
        if error_code == "insufficient_quota" or "quota" in error_message.lower():
            raise RuntimeError(f"百炼模型 {model} 额度不足（HTTP {resp.status_code}，{error_code or 'quota'}）：{error_message}。请检查该模型当前地域的免费额度、有效期及付费设置。")
        raise RuntimeError(f"百炼 API 认证/权限异常（HTTP {resp.status_code}，{error_code or 'unknown'}）：{error_message}。请检查 API Key、地域及模型开通状态。")
    if resp.status_code == 404:
        raise RuntimeError("百炼接口或模型不存在（HTTP 404）。请检查 DASHSCOPE_BASE_URL 和模型 ID qwen3-vl-plus。")
    if resp.status_code == 429:
        raise RuntimeError("百炼请求频率超限（HTTP 429）。请稍后重试，或检查 qwen3-vl-plus 的 RPM/TPM 限流。")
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
        raw=re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",raw,flags=re.I)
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
            return "\n".join(parts)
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
    if body_length<=1000:
        logging.warning("首次生成正文仅 %s 个中文字符，不超过 1000 字，触发一次完整重写",body_length)
        expand_prompt=prompt+"""
【重要：重新完整撰写】
上一次正文篇幅不足。请重新完整写作，不要只补几段，也不要改变核心选题。
正文必须超过 1000 个中文字符，建议控制在 1200—1800 字。通过补充有价值的观察、不同立场和现实影响展开，不得重复凑字数。
继续遵守所有写作要求：文章中不得提及热搜、热榜、榜单、平台排名或素材来源；不要写成热点盘点或 AI 模板评论。只返回 title、summary、content 三个字段组成的严格 JSON。
"""
        retry=post_with_connect_retry(base+"/chat/completions",
          headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},
          json={"model":model,"messages":[{"role":"system","content":"你是严谨、成熟的中文微信公众号主编，必须完整执行篇幅要求。"},{"role":"user","content":expand_prompt}],"temperature":0.75,"max_tokens":8192,"enable_thinking":False,"response_format":{"type":"json_object"},"stream":False},timeout=180)
        if retry.status_code==401: raise RuntimeError("百炼 API 认证失败（HTTP 401），请检查 DASHSCOPE_API_KEY。")
        if retry.status_code in (402,403):
            error_code,error_message=dashscope_error_info(retry)
            if error_code == "insufficient_quota" or "quota" in error_message.lower():
                raise RuntimeError(f"百炼模型 {model} 额度不足（HTTP {retry.status_code}，{error_code or 'quota'}）：{error_message}")
            raise RuntimeError(f"百炼 API 认证/权限异常（HTTP {retry.status_code}，{error_code or 'unknown'}）：{error_message}")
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
        if body_length<=1000:
            raise RuntimeError(f"AI 正文仍然过短：{body_length} 个中文字符，要求超过 1000 个中文字符；本次不会覆盖已有文章，也不会进入推送步骤。")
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
    page='''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#f7f8fa"><title>'''+escape(title)+'''</title>
<style>
*{box-sizing:border-box}body{max-width:860px;margin:32px auto;padding:0 16px;font:17px/1.95 system-ui,"Microsoft YaHei",sans-serif;color:#252a32;background:#f7f8fa}
main{background:#fff;padding:clamp(20px,5vw,38px);border-radius:16px;box-shadow:0 8px 30px rgba(30,45,65,.05)}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:22px}
a{color:#df7043;text-decoration:none}.copy-btn{border:0;border-radius:9px;background:#ef7545;color:#fff;padding:10px 16px;font-size:14px;font-weight:700;cursor:pointer}
.copy-btn:disabled{opacity:.7}h1{font-size:clamp(25px,5vw,34px);line-height:1.45;margin:8px 0 18px}
.summary{color:#687080;border-left:4px solid #ff7548;padding:10px 16px;background:#fff8f4;margin:0 0 25px}
article h2{font-size:22px;margin:30px 0 12px;line-height:1.5}article h3{font-size:19px;margin:25px 0 10px}article p{margin:0 0 17px}article ul{padding-left:24px}
footer{color:#929aa5;font-size:13px;border-top:1px solid #edf0f3;margin-top:30px;padding-top:18px}
@media(max-width:600px){body{margin:12px auto}main{padding:20px 16px}}
</style></head><body><main>
<div class="top"><a href="/">← 返回每日热搜榜</a><button class="copy-btn" id="copyArticle" type="button">一键复制全文</button></div>
<h1>'''+escape(title)+'''</h1><div class="summary">'''+escape(summary)+'''</div>
<article id="articleContent">'''+render(body)+'''</article>
<footer>本文由 AI 辅助生成，发布前请核实事实与相关信息。</footer>
</main>
<script>
(function(){
 const button=document.getElementById('copyArticle');
 const title='''+json.dumps(title,ensure_ascii=False)+''';
 const summary='''+json.dumps(summary,ensure_ascii=False)+''';
 const body='''+json.dumps(body,ensure_ascii=False)+''';
 const text='# '+title+'\\n\\n> '+summary+'\\n\\n'+body;
 button.addEventListener('click',async function(){
  try{
   if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(text);}
   else{
    const area=document.createElement('textarea');area.value=text;area.style.position='fixed';area.style.opacity='0';
    document.body.appendChild(area);area.select();const ok=document.execCommand('copy');area.remove();
    if(!ok)throw new Error('copy failed');
   }
   button.textContent='已复制全文 ✓';setTimeout(()=>button.textContent='一键复制全文',2200);
  }catch(error){button.textContent='复制失败，请手动选择正文';setTimeout(()=>button.textContent='一键复制全文',2600);}
 });
})();
</script></body></html>'''

    DAILY.parent.mkdir(parents=True,exist_ok=True)
    DAILY.write_text(json.dumps({"date":date,"generated_at":datetime.now(CST).isoformat(),"hot_update_time":data.get("update_time"),"digest_markdown":"\n".join(digest),"article":{"title":title,"summary":summary,"markdown":body,"markdown_path":"articles/"+date+".md","html_path":"articles/"+date+".html","url":url},"topic_count":len(curated),"digest_count":len(curated),"digest_items":[{"title":item["title"]} for item in curated]},ensure_ascii=False,indent=2),encoding="utf-8")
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
