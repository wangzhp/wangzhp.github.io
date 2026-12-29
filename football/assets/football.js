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
  const odds=p.market_probabilities;
  const form=(x)=>x?('近'+x.matches+'场 '+esc(x.last5)+'，场均进 '+fmt(x.goals_for_avg)+' / 失 '+fmt(x.goals_against_avg)):'暂无';
  return '<article class="match"><div class="match-top"><span>'+esc(m.match_no)+' · '+esc(m.league)+'</span><span>'+esc(new Date(m.kickoff).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"}))+'</span></div>'+
  '<h3>'+esc(m.home_team)+' VS '+esc(m.away_team)+'</h3><div class="tagline">状态：'+esc(m.status)+' · 模型置信度：'+esc(p.confidence||"未知")+' · 数据源：'+esc(d.provider||"未配置")+'</div>'+
  '<div class="prob"><div><small>主胜</small><strong>'+pct(p.home_win)+'</strong></div><div><small>平局</small><strong>'+pct(p.draw)+'</strong></div><div><small>客胜</small><strong>'+pct(p.away_win)+'</strong></div></div>'+
  '<div class="market"><b>让球胜平负（主队让球 '+esc(m.handicap??0)+'）</b><div>主胜 '+pct(p.handicap_1x2?.home)+' · 平 '+pct(p.handicap_1x2?.draw)+' · 客胜 '+pct(p.handicap_1x2?.away)+'</div>'+
  '<b>大小球 2.5</b><div>大于2.5球 '+pct(p.over_under_25?.over)+' · 小于等于2球 '+pct(p.over_under_25?.under)+'</div>'+
  '<b>总进球概率</b><div class="chips">'+totals.map(x=>'<span>'+esc(x[0])+'球 '+pct(x[1])+'</span>').join("")+'</div>'+
  '<b>半全场概率靠前</b><div class="chips">'+hfs.map(x=>'<span>'+esc(x[0])+' '+pct(x[1])+'</span>').join("")+'</div></div>'+
  '<div class="detail"><b>模型参考比分：</b>'+top.map(x=>esc(x.score)+'（'+pct(x.probability)+'）').join("、")+
  '<br><b>预期进球：</b>'+fmt(p.expected_goals?.home)+' : '+fmt(p.expected_goals?.away)+
  '<br><b>主队近期：</b>'+form(hf)+'<br><b>客队近期：</b>'+form(af)+
  (odds?'<br><b>市场去水概率：</b>主 '+pct(odds.home)+' · 平 '+pct(odds.draw)+' · 客 '+pct(odds.away)+'（来源：'+esc(odds.source)+'）':'<br><b>市场赔率：</b>暂无可用数据')+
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
  $("#metrics").innerHTML=[["赛事总数",matches.length],["开售赛事",matches.filter(x=>x.status==="OPEN").length],["已复盘",s.finished_matches||0],["方向命中率",s.one_x_two_accuracy==null?"暂无":pct(s.one_x_two_accuracy)],["平均 Brier",s.mean_brier_score==null?"暂无":fmt(s.mean_brier_score)],["平均 LogLoss",s.mean_log_loss==null?"暂无":fmt(s.mean_log_loss)]].map(x=>'<div class="metric"><span class="muted">'+x[0]+'</span><strong>'+x[1]+'</strong></div>').join("");
  $("#stats").innerHTML=s.finished_matches?'已复盘 '+s.finished_matches+' 场；胜平负方向命中 '+s.one_x_two_correct+' 场；准确率 '+pct(s.one_x_two_accuracy)+'；Brier '+fmt(s.mean_brier_score)+'；LogLoss '+fmt(s.mean_log_loss)+'.':'暂无已核验赛果。';
  $("#provider").textContent=ps.api_football_enabled?'API-Football 已启用，本次请求 '+(ps.requests_used||0)+' / '+(ps.request_limit||"-")+'。':'API-Football 未配置；球队近期数据、伤停、首发和赔率增强功能暂不可用。';
  render();
 }catch(e){$("#matches").innerHTML='<div class="empty">数据加载失败，请稍后刷新。</div>'}
}
$("#search").addEventListener("input",render);$("#filter").addEventListener("change",render);load();