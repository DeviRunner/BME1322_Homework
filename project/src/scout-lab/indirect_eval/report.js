"use strict";
const $=id=>document.getElementById(id), set=(id,val)=>$(id).textContent=val;
const num=(v,n=2)=>v.toFixed(n),pct=v=>num(100*v,1)+"%",ci=a=>"["+a.map(v=>num(v)).join(", ")+"]";
const groups=["SNSX","LHSCPD"],methods=["anchor","prior","agent","rigid","labelled"];
const pval=x=>x<.0001?x.toExponential(2).replace("e-"," × 10<sup>−")+"</sup>":num(x,4);
const groupLabel=g=>g==="SNSX"?"SNSX · 7 T":"LHSCPD · 1.5 T 增强";
const two=f=>groups.map(f).join(""),short=g=>g==="SNSX"?"7 T":"1.5 T";
let target="pineal";
const pine=()=>target==="pineal",title=()=>pine()?"松果体":"中脑脑桥交界";
const block=g=>D.data[target][g],anchor=()=>pine()?"后连合":"脑干质心";
const name=m=>({anchor:anchor()+"作中心",prior:"B + 关系",agent:"B + 关系 + C",rigid:"A* + 关系 + C",labelled:"B + 已标注点"})[m];
const subtitle=g=>groupLabel(g)+"　·　"+block(g).n+" 人";
function showCase(){
  const g=$("cohort").value,id=$("person").value,t=+$("trial").value;
  const x=D.gallery.find(r=>r.target===target&&r.cohort===g&&r.id===id&&r.trial===t);
  if(!x)throw new Error("未找到该次扫描");
  const row=D.examples[x.uid];
  const [w,h]=x.fov;
  for(const k of ["actual","reference"]){
    $(k).src="data:image/png;base64,"+PIX[x.uid+"-"+k];
    $(k).style.aspectRatio=w+"/"+h;
  }
  $("scouts").src="data:image/png;base64,"+PIX[x.packet+"-scouts"];
  const dx=.5+x.du/w,dy=.5-x.dv/h;
  const inside=dx>=0&&dx<=1&&dy>=0&&dy<=1;
  const hit=Math.abs(x.dn)<=.5&&inside;
  const label=$("actual-label");
  label.style.left=100*dx+"%";label.style.top=100*dy+"%";
  label.hidden=!inside;label.classList.toggle("off",!hit);
  $("viewer").classList.toggle("unmarked",!$("marks").checked);
  set("actual-desc","第 10 层 · "+w+" × "+h+" mm");
  const reason=!inside?"投影超出面内视野":hit?"人工点在推荐层内":Math.abs(x.dn)>9.5?"人工点在层组外":"人工点位于第 "+Math.min(19,Math.max(1,Math.round(10+x.dn)))+" 层";
  const quality=x.review?"原配准程序建议复核。":"原配准程序未触发复核提示。";
  $("verdict").innerHTML=`<b>${x.id}　/　头位 ${x.trial}　·　${reason}</b>　 三维误差 ${num(x.tre)} mm，法向偏移 ${num(Math.abs(x.dn))} mm。${quality}`;
  set("motion","原点三片。施加旋转 "+num(row.angle,1)+"°，R / A / S 平移 "+row.translation.map(v=>num(v,1)).join(" / ")+" mm。");
  $("case-metrics").innerHTML=methods.map(m=>`<div class="mline ${m==="agent"?"hot":""}"><span>${name(m)}${m==="rigid"&&x.aFailed?"　<small>原 A 失败，显示补救值</small>":""}</span><b>${num(row[m])} mm</b></div>`).join("");
  const status={partial:"部分匹配，保守修正",complete:"参照通过匹配",insufficient:"参照不足，保留配准位置",disagreement:"参照位移不一致",displacement_limit:"位移超限，保留配准位置"};
  set("match",status[x.status]+"。局部修正 "+num(x.shift)+" mm。估计点与人工点的 RAS 坐标分别为 "+[row.prediction,row.truth].map(q=>"("+q.map(v=>num(v,1)).join(", ")+")").join(" 和 ")+" mm。");
}
function example(type){
  const g=$("cohort").value;
  const uid=D.cases[target][g][type];
  const r=D.gallery.find(a=>a.uid===uid);
  $("person").value=r.id;$("trial").value=r.trial;showCase();
}
function groupChanged(){
  const g=$("cohort").value;
  $("person").replaceChildren(...D.roster.filter(r=>r.cohort===g).map(r=>new Option(r.id,r.id)));
  example("typical");
}
function activate(key){
  target=key;
  document.querySelectorAll("[data-target]").forEach(e=>e.setAttribute("aria-pressed",String(e.dataset.target===target)));
  figures();groupChanged();
}
function table(id,header,rows){
  $(id).innerHTML="<thead><tr>"+header.map(v=>"<th>"+v+"</th>").join("")+"</tr></thead><tbody>"+
    rows.map(r=>'<tr class="'+(r.hot?"emph":"")+'">'+r.cols.map(c=>"<td>"+c+"</td>").join("")+"</tr>").join("")+"</tbody>";
}
function card(g){
  const d=block(g),b=d.methods.agent,t=b.tre;
  return `<div class="card"><div class="cardtop">${groupLabel(g)}<small>${d.n} 人 · ${d.trials} 次</small></div>
    <div class="value"><b>${num(t.mean)} <i>mm</i></b><small>均值的 95% CI　${ci(t.ci)}</small></div>
    <div class="smallstat"><span>中位数 <b>${num(t.median)} mm</b></span><span>误差 ≤ 5 mm <b>${pct(b.within5.mean)}</b></span></div></div>`;
}
function plot(g){
  const linear=$("linear").checked;
  const dataset=D.points[target];
  const max=Math.max(...groups.flatMap(h=>methods.flatMap(m=>dataset[h][m].map(a=>a[1]))));
  const end=10*Math.ceil(max/10),map=x=>linear?x:Math.log1p(x);
  const X=x=>112+map(x)/map(end)*319;
  const axis=linear?Array.from({length:end/10+1},(_,i)=>10*i):[0,1,2,5,10,20,40,end].filter((v,i,a)=>v<=end&&a.indexOf(v)===i);
  let s=`<svg viewBox="0 0 500 281" aria-label="${subtitle(g)}按人的三维误差箱线图，单位毫米" role="img">
    <text x="1" y="15">方法</text><text x="498" text-anchor="end" y="15">均值</text>`;
  for(const t of axis){
    const x=X(t),limit=t===5;
    s+=`<path d="M${x} 23V254" stroke="${limit?"#ad7743":"#d8e3e7"}" stroke-dasharray="${limit?"4 3":"none"}"/>
     <text x="${x}" y="272" text-anchor="middle">${t}</text>`;
  }
  methods.forEach((m,i)=>{
    const r=block(g).methods[m].tre, pts=dataset[g][m],v=pts.map(d=>d[1]),iqr=r.q3-r.q1;
    const lo=Math.min(...v.filter(t=>t>=r.q1-1.5*iqr)),hi=Math.max(...v.filter(t=>t<=r.q3+1.5*iqr));
    const y=42+46*i,hot=m==="agent",col=hot?"#00786b":m==="rigid"?"#526da3":"#637888";
    if(hot)s+=`<rect x="0" y="${y-21}" width="500" height="43" rx="5" fill="#b4e5de" opacity=".28"/>`;
    s+=`<text x="2" y="${y+5}" class="${hot?"hot":""}">${name(m)}</text>
      <path d="M${X(lo)} ${y} H${X(hi)} M${X(lo)} ${y-5}v10 M${X(hi)} ${y-5}v10" stroke="${col}" stroke-width="1.3"/>
      <rect x="${X(r.q1)}" y="${y-10}" width="${X(r.q3)-X(r.q1)}" height="20" fill="${hot?"#b7e5dc":"#e1ebf2"}" stroke="${col}" rx="2"/>
      <path d="M${X(r.median)} ${y-10}v20" stroke="${col}" stroke-width="2.8"/>
      <text x="498" y="${y+5}" text-anchor="end" class="m ${hot?"hot":""}">${num(r.mean)}</text>`;
    const placed=[];
    for(const [id,x] of [...pts].sort((a,b)=>a[1]-b[1])){
      const px=X(x),dy=[0,-6,6,-12,12,-16,16].find(d=>placed.every(([a,b])=>Math.hypot(a-px,b-d)>5.2))??0;
      placed.push([px,dy]);
      s+=`<circle cx="${px}" cy="${y+dy}" r="2.8" fill="${col}"><title>${id}　${num(x)} mm</title></circle>`;
    }
  });
  return `<div class="box"><h3>${subtitle(g)}</h3>${s}</svg></div>`;
}
function charts(){
  $("plots").innerHTML=two(plot);
  set("plot-note",($("linear").checked?"横轴按毫米等距。":"横轴标注原始毫米数，按 log(1 + 毫米数) 展开低误差区间。")+
    "两组共用刻度。B 是预训练配准，C 只搜索参照。A* 是固定图谱刚性配准，含 4 次单独报告的初始化补救。已标注点只在封存后作为对照使用。");
}
function comparisons(){
  const rows=[];
  for(const g of groups)for(const m of ["anchor","prior"]){
    const a=block(g).differences[m],cells=[short(g),name(m),(a.mean>0?"+":"")+num(a.mean),ci(a.ci),a.better+" / "+a.tie+" / "+a.worse];
    if(pine())cells.push(num(a.t),pval(a.p),pval(a.p_holm));
    rows.push({cols:cells,hot:pine()&&a.p_holm<.05});
  }
  table("pairs",["队列","对照","平均差 (mm)","95% CI","改善 / 持平 / 变差人数",...(pine()?["配对 t","原始 p","Holm 校正 p"]:[])],rows);
  set("test-note",pine()?"双侧配对 t 检验。两组分别有 19 和 39 个自由度。两个队列各做两项检验，共 4 项按 Holm 法校正，浅绿色标出校正后 p < 0.05。区间为逐项百分位区间，未做同时校正。":"中脑脑桥交界为预先指定的探索性目标，只报告效应量和描述性区间。");
  const all=[];
  for(const g of groups)for(const m of methods){
    const a=block(g).methods[m];
    all.push({hot:m==="agent",cols:[short(g),name(m),num(a.tre.mean),num(a.tre.p95),num(a.offset.mean),
      ...["within3","within5","slice1","slice5","stack"].map(k=>pct(a[k].mean)),num(a.repeat.mean)]});
  }
  table("fulltable",["队列","方法","均值","个人均值 P95","法向误差","≤ 3 mm","≤ 5 mm","推荐层","中间 5 层","全 19 层","重复性"],all);
}
function rates(g){
  const b=block(g),a=b.methods.agent;
  const labels={slice1:"推荐单层",slice5:"中间 5 层",stack:"完整 19 层",within5:"三维 ≤ 5 mm"};
  return `<div class="bars"><h3>${subtitle(g)}</h3>`+Object.entries(labels).map(([k,l])=>{
    const x=a[k].mean;
    return `<div class="rate"><span>${l}</span><div class="bar"><i style="width:${pct(x)}"></i></div><b>${pct(x)}<small>${Math.round(x*b.trials)}/${b.trials}</small></b></div>`;
  }).join("")+"</div>";
}
function figures(){
  set("tag",pine()?"主实验　/　AFID 14　·　松果体中心":"探索性实验　/　AFID 4　·　中脑脑桥交界");
  set("headline",title()+"的间接定位误差");
  set("case-tag","B 配准 + C 规划　/　"+title());
  $("cards").innerHTML=two(card);
  set("finding",pine()?"7 T 组比仅对准后连合平均少偏 2.93 mm。主要改善来自解剖关系，局部搜索没有显示额外获益。1.5 T 增强组局部搜索平均改善 0.29 mm，整体偏差仍然很大。":"利用脑干轮廓比直接瞄准整个脑干质心更接近交界点。不过两组只有 28.3% 与 33.3% 的扫描将中心误差控制在 5 mm 内，暂不适合精确点定位。");
  charts();comparisons();$("rates").innerHTML=two(rates);
  const diag=D.diag[target],keys=["proxy_rule_mm","pose_gap_mm","local_shift_mm","tre","acpc_mm"];
  table("diagnostic",["队列","参考系下规则误差","B 与参考系的点位差","C 修正幅度","最终三维误差","B 的 AC、PC 平均误差"],
    groups.map(g=>({cols:[short(g),...keys.map(k=>num(diag[g][k])+" mm")]})));
  set("diagnostic-note",pine()?"1.5 T 增强组的主要偏差与头位配准有关。把图谱里已标出的松果体点直接用 B 迁移，三维误差仍为 12.65 mm。保留全部三次原始 A 都成功的 38 人，固定图谱 A+C 的误差是 3.58 mm，同一批人 B+C 为 11.69 mm。":"7 T 组即便使用人工头位参考，轮廓规则仍偏离 5.50 mm。该规则推测的是脑干腹侧轮廓转折位置，不能保证与人工协议中的交界点一致。");
  set("method-copy",pine()?"本地解析“我想研究褪黑素分泌，应该观察哪里？”与直接指定松果体得到相同层组。取双侧丘脑最内缘的中点确定左右位置。前后位置取后连合与双侧丘脑后缘均值的中点，高度取后连合与双侧丘脑平均高度的中点。视野为 72 × 68 mm。":"本地解析“观察中脑脑桥交界”。取脑干中央 7 张矢状面的腹侧边界中位数，平滑轮廓，从脑桥隆起向上找到回缩最陡的位置。视野为 72 × 72 mm。该点不代表整块脑桥的定位。");
  set("evidence",groups.map(g=>{
    const a=block(g).methods.agent,v=a.status,n=block(g).trials;
    return groupLabel(g)+"组 "+n+" 次中，"+((v.complete||0)+(v.partial||0))+" 次做了局部修正，"+a.review+" 次触发原有配准复核提示。";
  }).join(""));
  set("failures","固定图谱刚性配准 A 在 176/180 次返回了结果。1.5 T 增强组有 4 次因一张定位像前景不足而失败，涉及 2 人。在读取标签之前另行记录补救规则，仅对失败输入用剩余两张的前景初始化，随后仍用原三张图优化。A* 包含这些补救结果。原始 A 若把失败计作未命中，1.5 T 增强组 5 mm 内命中率为 "+pct(diag.LHSCPD.strict_A_5mm_including_failures)+"。全部头位都成功的 38 人中，A+C 误差为 "+num(diag.LHSCPD.strict_A_mean_complete)+" mm，B+C 为 "+num(diag.LHSCPD.agent_mean_complete)+" mm。B+C 的 180 次预测均未改动。");
}
document.querySelectorAll("[data-target]").forEach(el=>el.onclick=()=>activate(el.dataset.target));
$("linear").onchange=charts;
$("cohort").onchange=groupChanged;
for(const k of ["person","trial","marks"])$(k).onchange=showCase;
for(const k of ["typical","worst"])$(k).onclick=()=>example(k);
for(const [key,v] of Object.entries(D.signatures)){
  const line=document.createElement("span"),hash=document.createElement("code");
  line.textContent=key+"　"+v.time.slice(0,19).replace("T"," ")+" UTC";
  hash.textContent=v.sha;$("hashes").append(line,hash);
}
const labels=["分组汇总","配对差值与 p 值","逐人均值","逐次坐标与误差","误差拆分"];
Object.entries(FILES).forEach(([key,b64],i)=>{
  const a=document.createElement("a");a.href="data:text/csv;base64,"+b64;
  a.download=key;a.textContent=labels[i]+" ↓";$("downloads").append(a);
});
activate("pineal");
