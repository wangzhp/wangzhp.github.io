const $=s=>document.querySelector(s);let matches=[],provider={};
const pct=n=>(Number(n||0)*100).toFixed(1)+"%";
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=n=>Number.isFinite(Number(n))?Number(n).toFixed(2):"-";
function marketLine(title,obj){if(!obj)return "";return '<div class="market-row"><b>'+title+'</b><span>主 '+pct(obj.home)+' · 平 '+pct(obj.draw)+' · 客 '+pct(obj.away)+'</span></div>'}
function render(){
 const q=$("#search").value.toLowerCase(),f=$("#filter").value;
 const rows=matches.filter(m=>(f==="all"||m.status===f)&&[m.match_no,m.league,m.home_team,m.away_team].join(" ").toLowerCase().includes(q));
 $("#matches").innerHTML=rows.length?rows.map(m=>{
  const p=m.prediction||{},a=m.ai||{},d=m.features||{},hf=d.home_form,af=d.away_form,top=(p.top_scores||[]).slice(0,3);
  const totals=Object.entries(p.total_goals||{}).sort((x,y)=>y[1]-x[1]).slice(0,4);
  const hfs=Object.entries(p.half_full||{}).slice(0,5);
  const injury=(d.injuries||[]).map(x=>esc(x.team)+" · "+esc(x.player)+"（"+esc(x.reason||x.type||"情况待核实")+"）").join("；");
  const lineups=(d.lineups||[]).map(x=>esc(x.team)+" "+esc(x.formation||"")+"："+(x.start_xi||[]).map(p=>esc(p.name)).join("、")).join("<br>");
  const odds=p.market_probabilities,external=p.external_market_probabilities,official=m.official_markets||{},h2h=d.head_to_head||[];
  const decision=m.decision||{},finalP=decision.final_probabilities||{home:p.home_win,draw:p.draw,away:p.away_win};
  const ev=decision.expected_value||{},flags=decision.risk_flags||[],weights=decision.effective_weights||{};
  const poolLabels={had:"竞彩胜平负",hhad:"竞彩让球胜平负",ttg:"竞彩总进球",hafu:"竞彩半全场",crs:"竞彩比分"},trendIcon={up:"↑",down:"↓",flat:"→"};
  const officialHtml=Object.entries(official).map(([key,obj])=>{
    const values=Object.entries(obj||{}).filter(([k,v])=>!["goalLine","updateTime"].includes(k)&&Number(v)>1);
    if(!values.length)return "";
    const shown=key==="crs"?values.sort((a,b)=>Number(a[1])-Number(b[1])).slice(0,5):values;
    return '<br><b>'+poolLabels[key]+'：</b>'+shown.map(([k,v])=>esc(k)+' '+fmt(v)+(obj.trends?.[k]?' '+(trendIcon[obj.trends[k]]||''):'')).join(' · ')+(obj.updateTime?'（'+esc(obj.updateTime)+'更新）':'');
  }).join("");
  const form=(x)=>x?('近'+x.matches+'场 '+esc(x.last5)+'，场均进 '+fmt(x.goals_for_avg)+' / 失 '+fmt(x.goals_against_avg)):'暂无';
  return '<article class="match"><div class="match-top"><span>'+esc(m.match_no)+' · '+esc(m.league)+'</span><span>'+esc(new Date(m.kickoff).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"}))+'</span></div>'+
  '<h3>'+esc(m.home_team)+' VS '+esc(m.away_team)+'</h3><div class="tagline">状态：'+esc(m.status)+' · 模型置信度：'+esc(p.confidence||"未知")+' · 数据源：'+esc(d.provider||"未配置")+'</div>'+
  '<div class="prob"><div><small>主胜</small><strong>'+pct(p.home_win)+'</strong></div><div><small>平局</small><strong>'+pct(p.draw)+'</strong></div><div><small>客胜</small><strong>'+pct(p.away_win)+'</strong></div></div>'+
  '<section class="decision"><div class="decision-head"><b>市场融合与决策诊断</b><span class="decision-status">'+esc(decision.status||"仅模型分析")+'</span></div>'+
  '<div class="decision-probs"><span>融合主胜 <b>'+pct(finalP.home)+'</b></span><span>融合平局 <b>'+pct(finalP.draw)+'</b></span><span>融合客胜 <b>'+pct(finalP.away)+'</b></span></div>'+
  '<div class="detail">有效权重：模型 '+pct(weights.model)+' · 市场 '+pct(weights.market)+' · EV：主 '+(ev.home==null?"—":pct(ev.home))+' / 平 '+(ev.draw==null?"—":pct(ev.draw))+' / 客 '+(ev.away==null?"—":pct(ev.away))+
  '<br>正 EV 信号：'+(decision.positive_ev_directions||[]).map(esc).join("、")+' · Shadow 模式，不执行投注'+
  '<br>风险提示：'+(flags.length?flags.map(x=>esc(x.message)).join("；"):"暂无")+
  '<br>决策摘要 SHA-256：'+esc(decision.trace_hash||"未生成")+'</div></section>'+
  '<div class="market"><b>让球胜平负（主队让球 '+esc(m.handicap??0)+'）</b><div>主胜 '+pct(p.handicap_1x2?.home)+' · 平 '+pct(p.handicap_1x2?.draw)+' · 客胜 '+pct(p.handicap_1x2?.away)+'</div>'+
  '<b>大小球 2.5</b><div>大于2.5球 '+pct(p.over_under_25?.over)+' · 小于等于2球 '+pct(p.over_under_25?.under)+'</div>'+
  '<b>总进球概率</b><div class="chips">'+totals.map(x=>'<span>'+esc(x[0])+'球 '+pct(x[1])+'</span>').join("")+'</div>'+
  '<b>半全场概率靠前</b><div class="chips">'+hfs.map(x=>'<span>'+esc(x[0])+' '+pct(x[1])+'</span>').join("")+'</div></div>'+
  '<div class="detail"><b>模型参考比分：</b>'+top.map(x=>esc(x.score)+'（'+pct(x.probability)+'）').join("、")+
  '<br><b>预期进球：</b>'+fmt(p.expected_goals?.home)+' : '+fmt(p.expected_goals?.away)+
  '<br><b>主队近期：</b>'+form(hf)+'<br><b>客队近期：</b>'+form(af)+'<br><b>近年交锋：</b>'+(h2h.length?h2h.map(x=>esc(x.date)+' '+esc(x.home_team)+' '+esc(x.score)+' '+esc(x.away_team)).join('；'):'暂无交锋数据')+
  (odds?'<br><b>官方/参考去水概率：</b>主 '+pct(odds.home)+' · 平 '+pct(odds.draw)+' · 客 '+pct(odds.away)+'（来源：'+esc(odds.source)+'）':'<br><b>市场赔率：</b>暂无可用数据')+
  (external?'<br><b>API-Football 市场概率：</b>主 '+pct(external.home)+' · 平 '+pct(external.draw)+' · 客 '+pct(external.away):'')+(sina?'<br><b>新浪辅助市场概率：</b>主 '+pct(sina.home)+' · 平 '+pct(sina.draw)+' · 客 '+pct(sina.away):'')+officialHtml+
  '<br><b>AI分析：</b>'+esc(a.summary||"未启用")+'</div>'+
  '<details><summary>查看伤停、首发和风险说明</summary><div class="detail"><b>伤停：</b>'+ (injury||"暂无已核验伤停数据")+
  '<br><b>首发：</b><br>'+(lineups||"暂无已公布首发")+
  '<br><b>风险提示：</b>'+(p.risk_notes||[]).map(esc).join("；")+'</div></details></article>';
 }).join(""):'<div class="empty">没有符合条件的赛事。</div>';
}
async function load(){
 try{
  const [d,s,ps]=await Promise.all(["latest.json","stats.json","provider_status.json"].map(x=>fetch("data/"+x+"?t="+Date.now()).then(r=>r.ok?r.json():{})));
  matches=d.matches||[];provider=ps;
  $("#updated").textContent="数据更新时间："+(d.generated_at||"暂无")+" · 赛事："+matches.length+" · API-Football："+(ps.api_football_enabled?"已配置":"未配置");
  $("#metrics").innerHTML=[["赛事总数",matches.length],["开售赛事",matches.filter(x=>x.status==="OPEN").length],["正 EV 信号",matches.filter(x=>(x.decision?.positive_ev_directions||[]).length>0).length],["风险提示",matches.reduce((n,x)=>n+(x.decision?.risk_flags||[]).filter(f=>f.level==="warning").length,0)],["已复盘",s.finished_matches||0],["方向命中率",s.one_x_two_accuracy==null?"暂无":pct(s.one_x_two_accuracy)],["平均 Brier",s.mean_brier_score==null?"暂无":fmt(s.mean_brier_score)],["平均 LogLoss",s.mean_log_loss==null?"暂无":fmt(s.mean_log_loss)]].map(x=>'<div class="metric"><span class="muted">'+x[0]+'</span><strong>'+x[1]+'</strong></div>').join("");
  $("#stats").innerHTML=s.finished_matches?'已复盘 '+s.finished_matches+' 场；胜平负方向命中 '+s.one_x_two_correct+' 场；准确率 '+pct(s.one_x_two_accuracy)+'；Brier '+fmt(s.mean_brier_score)+'；LogLoss '+fmt(s.mean_log_loss)+'.':'暂无已核验赛果。';
  $("#provider").textContent=(ps.api_football_enabled?'API-Football 已启用，本次请求 '+(ps.requests_used||0)+' / '+(ps.request_limit||"-")+'。':'API-Football 未配置；球队近期数据、伤停、首发和赔率增强功能暂不可用。')+(ps.sina_enabled?' 新浪辅助源已启用，调用 '+(ps.sina_requests_used||0)+' 次。':' 新浪辅助源未启用。');
  render();
 }catch(e){$("#matches").innerHTML='<div class="empty">数据加载失败，请稍后刷新。</div>'}
}
$("#search").addEventListener("input",render);$("#filter").addEventListener("change",render);load();