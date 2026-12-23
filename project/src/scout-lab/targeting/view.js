"use strict";
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const app=$("#app"), token=$('meta[name="atlas-local"]').content, live=token.length>15&&location.protocol==="http:";
const db=JSON.parse($("#record").textContent);$("#record").remove();
$("#statusBadge").textContent=live?"本机计算可用":"本地回放";
const esc=x=>String(x??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const f=(x,d=2)=>Number(x).toFixed(d), pct=x=>Number(x)>99.99&&Number(x)<100?"&gt;99.99%":f(x,1)+"%";
const num=(v,d=2)=>v.map(t=>f(t,d)).join("，");
const study=id=>db.studies.find(x=>x.id===id);
const keyName={hippocampus:"海马",thalamus:"丘脑",amygdala:"杏仁核",pallidum:"苍白球",cerebellum:"小脑"};
const liveSites=Object.fromEntries(live?$('meta[name="atlas-sites"]').content.split(",").filter(Boolean).map(x=>x.split("=")):[]);
const modelLabels={calibrated:"C · 原模型（12 人）",c2:"C2 · 多中心模型（92 人）",mni:"A · MNI 模板"};
const modelList=live?$('meta[name="atlas-models"]').content.split(",").filter(k=>modelLabels[k]):[];
let initial=live?$('meta[name="atlas-default"]').content:"calibrated";
const subName=s=>s==="prisma-01"?"实采三片 · Prisma 3T":liveSites[s]?liveSites[s]+" · "+s:s.startsWith("chu")?"Chu · "+s.slice(4)+" 号":s.startsWith("cobra")?"CoBrALab · brain"+s.slice(6):s.startsWith("sub-C")?"SNSX · "+s:s;
const planeName={acpc:"AC–PC 横断位",callosal:"胼胝体横断位",perpendicular:"垂直长轴",parallel:"沿长轴",stem:"冠状位",midline:"矢状位"};
const flagNames={low_similarity:"相似度偏低",initialization_disagreement:"不同起点给出的姿态不一致",optimizer_stopped:"优化提前结束",insufficient_intersection:"可用切面不足",ambiguous_peak:"多个候选接近",outside_search:"峰值在搜索边界",off_midline:"超出中线范围",inconsistent_length:"基线长度异常",insufficient_gain:"图像改善不足",low_local_contrast:"局部对比度不足",no_local_geometry:"无可用局部几何"};
const flags=arr=>Array.from(new Set((typeof arr==="string"?arr.split("|"):arr).filter(Boolean))).map(x=>flagNames[x]||esc(x)).join("、");
const head=(title,desc,controls="")=>`<div class="between page"><div><h1>${title}</h1><p>${desc}</p></div>${controls}</div>`;
const tag=(s,t="")=>`<span class="tag ${t}">${s}</span>`;
const row=(a,b)=>`<div class="between"><span class="small">${a}</span><strong>${b}</strong></div>`;
const note=(s,b=false)=>`<div class="note section ${b?"caution":""}">${s}</div>`;
const kpi=(a,b,c="")=>`<div class="kpi"><small>${a}</small><b>${b}</b>${c?`<p>${c}</p>`:""}</div>`;
const step=(i,a,b)=>`<div class="step"><span class="idx">${i}</span><div class="copy"><strong>${a}</strong><p class="small">${b}</p></div></div>`;
const anchor=(u,t)=>`<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${t}</a>`;
const option=(v,n,s)=>`<option value="${esc(v)}" ${s===v?"selected":""}>${esc(n)}</option>`;
const seg=(id,pairs,val,kind="seg")=>`<div class="${kind}" id="${id}">${pairs.map(([v,n])=>`<button data-value="${v}" aria-pressed="${v===val}" class="${v===val?"on":""}">${n}</button>`).join("")}</div>`;
function listenSeg(id,handler){$$("#"+id+" button").forEach(b=>b.onclick=()=>handler(b.dataset.value))}
const choices=[["base","仅配准"],["local","配准后找目标"]];
const table=(cols,rows)=>`<div class="scroll"><table class="fit"><thead><tr>${cols.map(x=>`<th>${x}</th>`).join("")}</tr></thead><tbody>${rows.map(line=>`<tr>${line.map((x,i)=>`<td class="${i===line.length-1?"key":""}">${x}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const recent={};let runId=0;
let curPanel="2f",phase="local",sample="chu-12",region="hippocampus",sequence="T2",layer=null,whichMid="sub-C032",basis="acpc",idx=4;
let wantFit=true,wantReference=true;
function go(tab){
 if(location.hash.slice(1)===tab)show();
 else location.hash=tab;
}
function openScan(s,k,seq="T1",requested=null){sample=s;region=k;layer=requested;sequence=seq;go("scan")}
function show(){
 ++runId;
 const tab=location.hash.slice(1)||"paper";
 $$("#nav button").forEach(b=>{b.classList.toggle("on",b.dataset.tab===tab);b.setAttribute("aria-pressed",String(b.dataset.tab===tab))});
 ({paper:paperView,scan:scanView,mid:midView,stats:statsView,validation:validationView,try:tryView}[tab]||paperView)();
 window.scrollTo(0,0);
}
document.addEventListener("click",e=>{let b=e.target.closest("[data-tab],[data-go]");if(b)go(b.dataset.tab||b.dataset.go)});
window.addEventListener("hashchange",show);
function paperView(){
 if(!["base","local"].includes(phase))phase="local";
 const item=db.panels.find(x=>x.id===curPanel),r=item[phase],chu=item.sub==="chu-12";
 const ref=study(chu?"chu":"tullo");
 const controls=seg("paperMode",choices,phase);
 const sel=seg("panels",db.panels.map(o=>[o.id,o.id==="3ax"?"丘脑 · 图 3":o.id]),curPanel,"buttons");
 const queue=chu?db.panels.slice(0,8):[item];
 const linepos=k=>(100*(k-.5)/r.planned_count).toFixed(3)+"%";
 const slider=`<div class="meter"><div class="track" style="--step:${100/r.planned_count}%">${queue.map(o=>`<span class="tick ${curPanel===o.id?"active":""}" style="left:${linepos(o[phase].nearest_number)}">${o.id==="3ax"?"图3":o.id}</span>`).join("")}<span class="tick home" style="left:${linepos(r.preview_number)}">推荐 ${r.preview_number}</span></div></div>`;
 function tile(i,title,layerName,meta,style=""){
   return `<figure class="${style}"><div class="cap">${title}<em>${layerName}</em></div><img src="${item.images[i]}" alt="${title}，${layerName}"><figcaption>${meta}</figcaption></figure>`;
 }
 const pic=chu?"图 "+curPanel:"图 3 横断面";
 app.innerHTML=head("论文里的那一层，Agent 扫到了吗？","先根据研究目标给出整组切片，再用论文原图核对。切换图号可比较同一个推荐层和不同参考位置。",controls)+
 `<div class="paperlayout"><aside class="card">
 <div class="between"><div class="eyebrow">研究来源</div>${tag(chu?"标题给出目标":"正文补充目标",chu?"":"warn")}</div>
 <h2 class="topgap">${ref.author}</h2><p class="inline-title topgap">${ref.title}</p>
 <div class="line topgap small">${anchor(ref.url,"论文")} ${anchor(ref.data,"数据来源")} ${anchor(db.sources[chu?"chu2":"tullo3"],"完整原图")}</div>
 <div class="rule"></div>
 <h3>${chu?"标题转成的指令":"明确目标后的指令"}</h3>
 <p class="prompt topgap">${chu?db.intents.chu.selection.prompt:ref.clarified}</p>
 <p class="small topgap">${chu?"标题没有说明侧别、层厚和倾角。双侧与 1 mm 是仿真预设，垂直方向来自海马长轴。":"只读标题无法定位，规则会停下来等补充。这里按正文选丘脑，未将其计入纯标题识别。"}</p>
 ${step("01","中心三片定位","只输入 0,0,0 的轴、冠、矢三张 T1 模拟定位像，估计六自由度姿态。")}
 ${step("02",phase==="local"?"追加 9 张局部定位像":"保留原始配准",""+(phase==="local"?"在定位像上分别匹配两侧结构，修正模板位置，再确定层组和推荐层。":"直接把模板层组映射到仿真空间。"))}
 ${step("03","冻结规划后核对",chu?"只在此时读取 T2 和轮廓。以同一受试者的 T2 模拟原定切面。":"在 5 个高分辨率 T1 中复核论文三视图。原图与 brain1 高度匹配。")}
 </aside>
 <div><section class="card">
 <div class="between"><h2>${chu?"左海马  ·  12 号被试":"双侧丘脑  ·  brain1"}</h2>${tag(chu?"7T T2 · 斜冠状位":"3T T1 · 横断位","quiet")}</div>
 <div class="topgap">${sel}</div>
 <div class="compare">
 ${tile("paper","论文原图",pic,chu?"Chu 等  ·  局部裁窗":"Tullo 等  ·  局部裁窗")}
 ${tile(phase+"_preview","自动推荐","第 "+r.preview_number+" 层","灰度相关 <b>"+f(r.preview_ncc,3)+"</b>","auto")}
 ${tile(phase+"_nearest","几何最近","第 "+r.nearest_number+" 层","灰度相关 <b>"+f(r.nearest_ncc,3)+"</b>")}
 </div>
 ${slider}
 <div class="kgrid">
 ${kpi("推荐层距图窗中心",f(r.preview_center_distance_mm)+" mm","沿层组法向测量")}
 ${kpi("法向夹角",f(r.angle_deg)+"°","相对于论文切面")}
 ${kpi("最近层距图窗中心",f(r.nearest_center_distance_mm)+" mm","同组共 "+r.planned_count+" 层")}
 </div>
 ${note(chu?"图 2c 至 2j 的 8 个窗口都在层组范围内。"+(phase==="local"?"第 19 层靠近 2f，不能同时代表海马头部和尾部。":"原推荐第 28 层，更靠近 2i。")+"右图是在规划完成后用坐标找到的切片。":"标题没有指定丘脑，图注也没有指定被试。复核时，brain1 的三个图窗均与原图高度一致。这一例是补充信息后的定位测试。")}
 <div class="between section"><button class="primary" id="openScan">浏览完整 ${r.planned_count} 层 →</button><button id="openNear">查看第 ${r.nearest_number} 层</button></div>
 </section>
 <section class="card section"><h3>这些图能说明什么？</h3>
 <p class="small topgap">原图和虚拟切片来自同一套数据。灰度相关用 NCC 表示，范围为 −1 到 1。数值受裁窗、层厚和插值影响，不能当作独立准确率。最近层按图窗中心的物理距离选择，不以灰度相关选层。</p>
 <details><summary>展开查看参考层的核对方法与不确定性</summary>
 <p class="small">${chu?"在 12 号的公开 T2 上匹配图 2 上排的灰度纹理，推定图 "+curPanel+" 对应原始第 "+db.articles["chu-12"][curPanel].source_slice+" 层（从 1 计）。匹配 NCC "+f(r.source_ncc,3)+"，换用另一位被试为 "+f(db.articles["chu-12"][curPanel].other_person_ncc,3)+"。这是参考图的核对结果。T1 和 T2 独立刚性对齐，往返误差中位数约 0.29 mm。":"在五人各自的原始标签上匹配图 3 下排的轮廓，在上排灰度图核查。brain1 三视图 NCC 均超过 0.99，其余候选各视图不超过 0.66。这是根据数据推定的对应关系。"}</p>
 <p class="small">显示时按已知坐标把原图窗口投到固定的单层上，采用共同显示方向。当前最近层只有 ${pct(r.nearest_same_slab_pct)} 的图窗像素落入该层厚度。图 1 下排在 10 号被试中未能可靠逐层对应，已排除出图像相似度比较，保留其人工轮廓评分。</p></details></section>
 </div></div>`;
 listenSeg("paperMode",v=>{phase=v;paperView()});
 listenSeg("panels",v=>{curPanel=v;paperView()});
 $("#openScan").onclick=()=>openScan(item.sub,chu?"hippocampus":"thalamus",chu?"T2":"T1");
 $("#openNear").onclick=()=>openScan(item.sub,chu?"hippocampus":"thalamus",chu?"T2":"T1",r.nearest_number);
}


function scouts(list){
 return `<div class="black scouts topgap">${list.map((u,i)=>`<figure><img src="${u}" alt="初始定位像"><figcaption>${["横断","冠状","矢状"][i]}</figcaption></figure>`).join("")}</div>`;
}
const loadImage=src=>new Promise((ok,no)=>{const im=new Image();im.onload=()=>ok(im);im.onerror=()=>no(Error("无法读取切片数据"));im.src=src});
function panelGrid(arr){return `<div class="smallgrid topgap">${arr.map((u,j)=>`<img alt="局部定位像 ${j+1}" title="第 ${j+1} 张局部定位像" src="${u}">`).join("")}</div>`}
function scanView(){
 const rec=db.targets[sample+"_"+region]||recent[sample+"_"+region];
 if(!rec){sample="chu-12";region="hippocampus";return scanView()}
 const localRun=!!rec.dynamic;
 const possibilities=Object.values({...db.targets,...recent});
 const subjects=[...new Set(possibilities.map(v=>v.subject))];
 const here=possibilities.filter(t=>t.subject===sample);
 const rankIndex=rec.hist?.rerank??rec.rerank;
 const variants=Object.keys(rec.series);
 if(rankIndex)variants.splice(1,0,"rerank");
 if(!variants.includes(phase))phase=variants[variants.length-1];
 const underlying=phase==="rerank"?"base":phase;
 const active=rec.series[underlying],plan=phase==="rerank"?{...active.plan,preview:rankIndex}:active.plan;
 const hasT2=!!active.T2;
 if(!active[sequence])sequence="T1";
 const seq=active[sequence];
 if(layer===null||layer<1||layer>plan.count)layer=plan.preview;
 const score=rec.score;
 const sampler=`<div class="line"><select aria-label="被试" id="chooseSample">${subjects.map(s=>option(s,subName(s),sample)).join("")}</select><select aria-label="目标" id="chooseTarget">${here.map(x=>option(x.key,x.dynamic?x.label:keyName[x.key],region)).join("")}</select></div>`;
 const coords=sequence==="T2"?{...active.T2plan,preview:plan.preview}:plan;
 const names=active.parts||[];
 const acq=plan.basis;
 const strict=rec.strict?.parts;
 const qty=phase==="local"?12:3;
 const card=`<aside class="card">
 <div class="between"><h3>第一轮定位</h3>${tag(rec.realScout?"实采 · 三片":"000 · 三片","quiet")}</div>${scouts(rec.first||db.scouts[sample])}
 <div class="small topgap">${rec.realScout?"3T 实采 GRE · 层厚 7 mm。三片交点为局部原点，对应 DICOM RAS (0, 20, 0) mm。补扫与结果图均由同次 T1 模拟。":"T1 模拟定位像　·　层厚 5 mm"}</div>
 <div class="rule"></div><div class="between"><h3>个体目标搜索</h3>${tag(phase==="local"?"追加 9 片":phase==="strict"?"只用三片":"未追加",phase==="local"?"":"quiet")}</div>
 ${phase==="local"&&rec.localizer?panelGrid(rec.localizer):""}
 <p class="small topgap">${phase==="local"?(rec.mid?"围绕中线观察个体解剖标志，检测失败时保留原规划。":"沿图谱预测的位置补充稀疏冠状像，拟合局部位置、尺度与倾角。"):phase==="rerank"?"保留三片配准和整组几何，根据各层图谱面积与左右共同覆盖程度，重新选择推荐层。无需追加定位。":"首轮只有原点三张正交切片。未观察到足够结构时保留图谱位置。"}</p>
 ${strict?.length?`<details><summary>只用三片能找到吗？</summary><p class="small">${strict.map((z,i)=>`${strict.length===2?["左侧","右侧"][i]:"目标"} · ${z.observed_planes} 个平面提供局部证据，${z.flags.length?"保留原位置（"+flags(z.flags)+"）":"已作局部匹配"}`).join("<br>")}</p>${score?`<p class="small">纯三片尝试后的目标误差 ${f(score.strict_center_mm)} mm。</p>`:""}</details>`:""}
 <div class="rule"></div><h3>配准质量</h3>
 ${row("首轮配准",esc(rec.initial||"C"))}
 ${row(rec.initial==="C2"?"全局与局部加权相关":"三片平均相关",f(rec.quality.score,3))}
 ${rec.initial==="C2"?'<p class="small">不同模型的相似度定义有差异，数值不宜直接比较。</p>':""}
 <p class="small topgap ${active.flags?.length?"warnText":""}">${active.flags?.length?"建议人工复核 · "+flags(active.flags):"未触发预设警告，仍需核对位置。"}</p>
 ${names.length?`<details><summary>查看局部匹配证据</summary>${names.map((n,i)=>`<p class="small">${names.length===2?["左侧","右侧"][i]:"目标"}　${n.ncc_before!=null?f(n.ncc_before,2)+" → "+f(n.ncc_candidate,2):"信息不足"}<br>在模板轴上平移 ${num(n.delta,1)} mm<br>${n.flags?.length?flags(n.flags):"采用局部调整"}</p>`).join("")}</details>`:""}
 </aside>`;
 app.innerHTML=head(localRun?"自定义虚拟扫描":"个体切片与人工标注",localRun?esc(rec.prompt):"切换目标并逐层查看。青色表示迁移的模板，金色为独立参考。两者都可以关闭。",sampler)+
 `<div class="scanlayout">${card}<section>
 <div class="card"><div class="between">${seg("scanMode",variants.map(x=>[x,{base:"仅配准",rerank:"只重选层",strict:"纯三片匹配",local:"配准后找目标"}[x]]),phase)}
 ${hasT2?seg("contrast",[["T1","T1"],["T2","T2"]],sequence):tag("T1 · 虚拟重采样","quiet")}</div>
 <div class="black section"><div class="cap"><strong>${esc(plan.target?.name||"全脑")}　·　${planeName[acq]||esc(acq)}</strong><em>${qty} 张定位像　/　${plan.fov.join(" × ")} mm　/　层厚 ${plan.thickness} mm</em></div>
 <div class="stage"><canvas id="scanCanvas" aria-label="仿真切片"></canvas></div>
 <div class="between darkcap"><span id="layerLoc"></span><span>${sequence==="T2"?"规划完成后重切 T2":"虚拟 T1"}　·　${acq==="midline"?"左侧为前":"横向按 RAS 显示"}</span></div></div>
 <div class="slide topgap"><button id="minus" class="arrow" aria-label="上一层">−</button><input id="slice" aria-label="切片层号" type="range" min="1" max="${plan.count}" value="${layer}"><button class="arrow" id="plus" aria-label="下一层">+</button><span class="number" id="layerNo"></span><button id="homeSlice">推荐 ${plan.preview}</button></div>
 <div class="between topgap"><div class="legend">
 ${seq.mask?`<label><input type="checkbox" id="fit" ${wantFit?"checked":""}> <i class="teal"></i>模板估计</label>`:""}
 ${score?`<label><input type="checkbox" id="truth" ${wantReference?"checked":""}> <i class="gold"></i>人工参考</label><span class="small" id="targetHere"></span>`:""}
 </div><button id="savePlan">下载规划 JSON</button></div>
 ${score?`<div class="kgrid section">
 ${kpi("目标中心误差",f(score[underlying+"_center_mm"])+" mm","左右各算距离后取均值")}
 ${kpi("整组体积覆盖率",pct(score[underlying+"_coverage"]),"含层厚及面内视野限制")}
 ${kpi("推荐层附近 9 mm",pct(rec.compact[phase]),"探索性窄范围覆盖率")}</div>`:""}
 </div>
 <div class="card section"><h3>规划几何与证据</h3>
 <p class="small topgap">层组中心 RAS（mm）　<span class="mono">${num(plan.centerRAS)}</span>　　 法向量　<span class="mono">${num(plan.sliceDirection,3)}</span></p>
 ${score?`<p class="small topgap">仅配准时中心误差 ${f(score.base_center_mm)} mm，追加观察后为 ${f(score.local_center_mm)} mm。推荐层附近 9 mm 的覆盖率，原规划 ${pct(rec.compact.base)}，仅改变推荐层规则 ${pct(rec.compact.rerank)}，叠加局部调整 ${pct(rec.compact.local)}。</p>`:""}
 <p class="small topgap">${localRun?"这里仅显示个体图像和模型估计，自定义任务不读取参考标签。":hasT2?"7T 海马标注来自配套 T2，已剔除内嗅皮层标签。T1 和 T2 的变换仅用于显示、评估和虚拟读出。":"参考来自 CoBrALab。丘脑、苍白球使用人工修订版本。图谱与参考的解剖边界定义可能存在差异。"} </p>
 <p class="small">${score?"金色为手工或人工修订标签在该层厚度内的投影边缘。":""}青色为图谱形状的估计边缘，不能当作独立的个体分割。</p></div>
 </section></div>`;
 $("#chooseSample").onchange=e=>{sample=e.target.value;const al=possibilities.filter(t=>t.subject===sample);if(!al.some(v=>v.key===region))region=al[0].key;layer=null;scanView()};
 $("#chooseTarget").onchange=e=>{region=e.target.value;layer=null;scanView()};
 listenSeg("scanMode",v=>{phase=v;layer=null;scanView()});
 if(hasT2)listenSeg("contrast",v=>{sequence=v;scanView()});
 const cv=$("#scanCanvas"),ctx=cv.getContext("2d");
 const tmp=document.createElement("canvas");tmp.width=seq.w;tmp.height=seq.h;
 const tc=tmp.getContext("2d",{willReadFrequently:true});
 const zoom=Math.max(2,Math.min(4,Math.ceil(840/seq.w)));
 cv.width=seq.w*zoom;cv.height=seq.h*zoom;
 let images=null;
 function paint(){
  const n=layer-1;
  $("#layerNo").textContent=layer+" / "+plan.count;$("#slice").value=layer;
  $("#layerLoc").textContent="本层 RAS  "+num(coords.slices[n].centerRAS,1)+" mm";
  if(score){const h=rec.hist[underlying+"_hist"];$("#targetHere").textContent="本层含参考体积 "+f(h[n]/rec.hist.voxels*100,1)+"%"}
  if(!images)return;
  const from=[(n%seq.cols)*seq.w,Math.floor(n/seq.cols)*seq.h,seq.w,seq.h];
  ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality="high";
  ctx.drawImage(images[0],...from,0,0,cv.width,cv.height);
  if(images[1]&&(wantFit||wantReference)){
    tc.drawImage(images[1],...from,0,0,seq.w,seq.h);
    const mask=tc.getImageData(0,0,seq.w,seq.h).data;
    for(let i=0;i<seq.w*seq.h;i++){
      const bits=Math.round(mask[4*i]/85),a=wantFit&&(bits&1),b=wantReference&&(bits&2);
      if(!a&&!b)continue;
      const x=i%seq.w*zoom,y=Math.floor(i/seq.w)*zoom;
      ctx.fillStyle=a?"#32e1cc":"#ffc14b";
      ctx.fillRect(x,y,zoom,b&&a?zoom/2:zoom);
      if(b&&a){ctx.fillStyle="#ffc14b";ctx.fillRect(x,y+zoom/2,zoom,zoom/2)}
    }
  }
 }
 function update(v){layer=Math.max(1,Math.min(plan.count,Number(v)));paint()}
 $("#slice").oninput=e=>update(e.target.value);
 $("#minus").onclick=()=>update(layer-1);$("#plus").onclick=()=>update(layer+1);$("#homeSlice").onclick=()=>update(plan.preview);
 if($("#fit"))$("#fit").onchange=e=>{wantFit=e.target.checked;paint()};
 if($("#truth"))$("#truth").onchange=e=>{wantReference=e.target.checked;paint()};
 $("#savePlan").onclick=()=>{const a=document.createElement("a");a.download=sample+"_"+region+"_"+phase+"_"+sequence+".json";a.href=URL.createObjectURL(new Blob([JSON.stringify(coords,null,2)],{type:"application/json"}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)};
 paint();
 Promise.all([loadImage(seq.image),seq.mask?loadImage(seq.mask):null]).then(o=>{if(!cv.isConnected)return;images=o;paint()}).catch(e=>{if(cv.isConnected)$("#layerLoc").textContent=e.message});
}


function midView(){
 const rec=db.midline.find(x=>x.score.subject===whichMid),s=rec.score;
 const ac=basis==="acpc",external=s.site==="lhsc";
 const sel=`<select aria-label="基线被试" id="midSample">${db.midline.map(x=>option(x.score.subject,(x.score.site==="snsx"?"SNSX":"LHSCPD")+" · "+x.score.subject,whichMid)).join("")}</select>`;
 app.innerHTML=head("基线能跟着个体解剖走吗？","以冻结的 C 配准为起点。两种结果投影到同一张局部矢状定位像上，参考点仅用于核对。",sel);
 const error=!!s.error;
 const fig=(a,b)=>`<div class="black"><div class="cap"><b>${b}</b><em>${a==="start"?"3 张":"3 + 9 张"}</em></div><div class="stage"><canvas id="${a}"></canvas></div></div>`;
 const d=rec[basis];
 app.innerHTML+=`<div class="card"><div class="between">${seg("lines",[["acpc","AC–PC"],["callosal","胼胝体前后缘"]],basis)}
 ${seg("favorites",[["sub-C032","C032"],["sub-C034","C034"],["sub-127","恶化 127"],["sub-152","恶化 152"],["sub-124","拒绝 124"]],whichMid,"buttons")}</div>
 ${error?note("原点定位像缺少可用解剖信息，无法建立可靠的初始变换。这个样本计入 40 人通过率的分母，不报告虚构的距离和角度。",true):`
 <div class="row2 pair section">${fig("start","原图谱基线")}${fig("estimated",d.flags.length?"局部查找未通过，保留原位":"局部查找后")}</div>
 <div class="between topgap">
 <div class="legend"><span><i class="teal"></i>规划依据</span><span><i class="gold"></i>${ac?"AFIDs 人工 AC、PC":external?"人工膝部前缘":"既有目测点，非专家"}</span></div>
 <div class="line"><label for="midIndex" class="small">矢状定位层</label><input style="width:128px" type="range" min="1" max="9" value="${idx+1}" id="midIndex"><b id="midNo"></b></div></div>
 <div class="kgrid section">${ac?
 kpi("层面法向误差",f(s.base_angle)+"° → "+f(s.local_angle)+"°","参照人工 AC–PC 框架")+
 kpi("层组法向中心偏差",f(s.base_offset)+" → "+f(s.local_offset)+" mm","沿人工参考法向投影")+
 kpi("课程阈值",(+s.base_pass?"通过":"未通过")+" → "+(+s.local_pass?"通过":"未通过"),"不超过 5° 且不超过 3 mm"):
 kpi("膝部前缘距离",f(s.base_genu)+" → "+f(s.local_genu)+" mm","人工 AFID 19")+
 kpi("压部下缘距离",f(s.base_inferior)+" → "+f(s.local_inferior)+" mm","人工 AFID 20，单独定位")+
 kpi("前后缘连线角差",external?"缺少后缘参考":f(s.base_cc_angle)+"° → "+f(s.local_cc_angle)+"°","仅原 20 人有教学目测点")}</div>
 ${d.flags.length?note("局部匹配未通过，保留原规划。"+flags(d.flags),true):""}
 ${s.input_QC?note("初始配准曾触发复核提示。"+flags(s.input_QC)+"。此处仍展示仿真结果。",true):""}
 <p class="small topgap">${ac?"青线经过估计的 AC 与 PC，金线经过人工参考点。三维法向角差还受中线方向影响。":"青线连接膝部前缘和压部后缘。AFID 20 标的是压部下缘，不能代替后缘。外部组只画有人工参考的前缘点。" } 点位是三维结果的正投影，翻到邻层时位置保持不动。查看相邻层有助于检查解剖结构。</p>`}
 </div>
 <div class="row2 section">
 <article class="card"><h2>原留出组 · 20 人</h2><p class="topgap">AC–PC 通过人数从 17 人增加到 20 人，18 人的角度误差减小。3 人从未通过变为通过，样本量很小。</p></article>
 <article class="card"><h2>外部组 · 40 人</h2><p class="topgap">AC–PC 从 8 人增加到 13 人，7 人转好，2 人转差，1 人无法配准。39 个有效样本中有 16 个没有接受局部更新。</p></article></div>`;
 $("#midSample").onchange=e=>{whichMid=e.target.value;idx=4;midView()};
 listenSeg("lines",v=>{basis=v;midView()});
 listenSeg("favorites",v=>{whichMid=v;idx=4;midView()});
 if(error)return;
 let renderNo=0;
 function paint(){
   const seq=++renderNo;
   $("#midNo").textContent=(idx+1)+" / 9";
   loadImage(rec.views[idx]).then(img=>{
     if(seq!==renderNo||!$("#start"))return;
     for(const k of ["start","estimated"]){
       const cv=$("#"+k);cv.width=img.width*5;cv.height=img.height*5;
       const ctx=cv.getContext("2d");ctx.imageSmoothingQuality="high";ctx.drawImage(img,0,0,cv.width,cv.height);
       const draw=(pts,color,ref)=>{
         ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=ref?3.2:3;ctx.setLineDash(ref?[12,6]:[]);
         if(pts.length===2){
           ctx.beginPath();pts.forEach((p,i)=>ctx[i?"lineTo":"moveTo"]((p[0]+.5)*5,(p[1]+.5)*5));ctx.stroke();
         }
         ctx.setLineDash([]);pts.forEach((p,i)=>{const x=(p[0]+.5)*5,y=(p[1]+.5)*5;ctx.beginPath();ctx.arc(x,y,ref?10:5.5,0,Math.PI*2);if(ref)ctx.stroke();else ctx.fill()});
       };
       draw(d[k],"#42e4d1",false);draw(d.reference,"#ffd067",true);
       ctx.fillStyle="#fff";ctx.font="bold 23px Arial";ctx.fillText("A",18,cv.height/2);ctx.fillText("P",cv.width-36,cv.height/2)
     }
   });
 }
 $("#midIndex").oninput=e=>{idx=Number(e.target.value)-1;paint()};paint()
}
function statsView(){
 const records=Object.values(db.targets);
 const data=(filter,mode,what)=>filter.map(r=>Number(r.score[mode+"_"+what]));
 const med=values=>{let v=[...values].sort((a,b)=>a-b);return (v[Math.floor((v.length-1)/2)]+v[Math.floor(v.length/2)])/2};
 const header=head("哪些改善有证据？","20 人与 40 人用于基线核对，另 7 人用于三维目标核对。新增 18 位海马验证受试者单列，保留逐人结果。",'<button data-go="validation">查看新增的 18 人 →</button>');
 const groups=[["chu","Chu · 海马"],["hippocampus","CoBrA · 海马"],["cerebellum","CoBrA · 小脑"],["thalamus","CoBrA · 丘脑"],["amygdala","CoBrA · 杏仁核"],["pallidum","CoBrA · 苍白球"]];
 const subjects=k=>records.filter(x=>k==="chu"?x.subject.startsWith("chu"):x.subject.startsWith("cobra")&&x.key===k);
 const h=groups.map(([k,t])=>{const v=subjects(k);return [t,v.length,...["base","strict","local"].map(m=>f(med(data(v,m,"center_mm")))),db.summary[k].improved_center+" / "+v.length]});
 const volumeRows=groups.map(([k,t])=>[t,...["base","rerank","local"].map(m=>pct(med(subjects(k).map(x=>x.compact[m]))))]);
 const midRows=["snsx","lhsc"].flatMap(k=>["C","A"].map(a=>{const m=db.midstats[k][a];return [k==="snsx"?"SNSX":"LHSCPD",a,m.valid+" / "+m.total,f(m.angle.base)+" → "+f(m.angle.local),f(m.offset.base)+" → "+f(m.offset.local),m.pass.base+" → "+m.pass.local]}));
 app.innerHTML=header+`<section class="card">
 <h2>目标中心与覆盖范围</h2>
 <p class="statsdesc">计算每侧预测体积质心到同侧人工标签质心的三维距离，左右取均值后汇总组内中位数，单位 mm。仅配准和追加定位均用同一个 C 模型。纯三片分支只在目标有足够观察证据时更改位置。</p>
 ${table(["目标","人数","仅配准","三片匹配","3 + 9 片","中心改善"],h)}
 ${note("7 名被试贡献 27 个“被试 × 结构”任务，不能当作 27 位独立被试。26 组中心误差减小，brain1 的丘脑从 1.45 增至 1.69 mm。仅用三张中心定位像时，8 组至少能调整一侧，其余保留配准位置。")}
 <h3 class="section">如果只保留推荐层附近 9 mm</h3>
 <p class="statsdesc">原层组按图谱生成，层厚 1 mm，局部更新保持视野和总层数。所有任务原来已覆盖至少 99.98% 的标签体素，更新后均为 100%。另取连续 9 层做探索性分析，比较人工轮廓的体积覆盖率中位数。</p>
 ${table(["目标","原选层","只改推荐规则","局部匹配及新规则"],volumeRows)}
 <p class="small topgap">原选层与新规则选层准则不同。只改规则保留原几何，用模板在各层的面积重新推荐。部分任务仅重新选层就有改善。结果未证明额外扫描必然更划算。</p>
 <h3 class="section">同一被试换头位后，位置是否稳定？</h3>
 <p>7 位被试均做了 3 种头位的海马定位。把规划移回各自的原空间后，整组视野中心的成对距离中位数从 0.51 降到 0.28 mm，推荐层中心的距离从 0.52 升到 0.95 mm。小脑推荐层波动更大，从 0.60 升到 3.05 mm。做横向比较时建议保存整组几何，避免只依赖单张推荐层。</p>
 </section>
 <section class="card section">
 <h2>AC–PC 参考平面</h2>
 <p class="statsdesc">角度为层面法向夹角，偏移为层组中心沿参考法向的投影绝对值，均报告中位数。通过要求角度 ≤5° 且偏移 ≤3 mm，是课程阈值。拒绝样本计入通过率分母。</p>
 ${table(["队列","起点","有效 / 总数","角度 °","偏移 mm","通过人数"],midRows)}
 <div class="row2 topgap"><div><h3>不同头位下的稳定性</h3><p class="small topgap">原 20 人每人 3 种头位，先消除已知模拟运动，再计算同人三对结果的中位数。C 的层面角差从 0.56° 到 0.26°，中心差从 0.27 到 0.09 mm。这里只检验仿真重复性，不代表跨设备临床一致性。</p></div>
 <div><h3>保留失败与偏差</h3><p class="small topgap">外部有效样本 39 人中，C 的 PC 点误差从 4.20 增至 4.91 mm。原 20 人 C 的阈值变化配对检验 p = 0.25，外部组 p = 0.18。没有据此宣称跨站点有效。胼胝体后缘只有独立于本次拟合的既有目测点，缺少专家确认。</p></div></div>
 </section>
 <section class="card section long">
 <h2>论文原图与自动选层</h2>
 <p>12 号的八个论文局部均在 58 层内。对每个参考图窗取距离最近的既定层，NCC 中位数从 0.966 到 0.962，法向角从 4.33° 到 4.60°。推荐层对八个图窗的 NCC 中位数从 0.454 到 0.595。更准的目标质心没有带来更小的法向角。</p>
 <p>分割用的 7T T2 通过刚性互信息变换与 T1 对齐。10 号和 12 号双向配准往返偏差中位数为 0.92 和 0.29 mm，只反映数值稳定性。换用反方向估计或仅使用文件头，中心改善方向仍一致。10 号图 1 下排原图对应不确定，不报告逐层成功。</p>
 <p>人工轮廓评分不依赖图窗匹配。没有手工 FOV 框。海马排除内嗅皮层，丘脑与苍白球使用人工修订标签。皮层下亚区边界与迁移图谱不完全同义。扫描是已有影像的有限层厚重采样，不含射频、梯度、真实噪声或临床安全约束。</p>
 </section>
 <section class="card section long">
 <h2>数据与引用</h2>
 <p>基线使用 ${anchor("https://doi.org/10.18112/openneuro.ds004470.v1.0.1","SNSX")} 与 ${anchor("https://doi.org/10.18112/openneuro.ds004471.v1.0.1","LHSCPD")}，参考来自 ${anchor("https://doi.org/10.1038/s41597-023-02330-9","Taha 等的 AFIDs")}。A 使用 MNI，C 加入 12 人开发集的外观。第二阶段中线模板也只用该 12 人。原评估集在此前已查看，属于回顾性分析。</p>
 ${db.studies.map(x=>`<h3>${x.author}</h3><p>${anchor(x.url,x.title)}　${x.data?anchor(x.data,"配套数据"):""}</p><p class="small">${x.comparison}</p>`).join("")}
 <h3>可扩展的标注集</h3><p>${anchor("https://doi.org/10.5061/dryad.gc72v","MNI-HISUB25")} 提供 25 人的海马亚区和原空间影像，下载需要登录。${anchor("https://github.com/afids/afids-data","AFIDs-OASIS 和 AFIDs-HCP")} 可继续检验标志点，配套影像须遵守各自的使用协议。本页未把候选集计入已完成实验。</p>
 <h3>图像使用说明</h3><p class="small">Chu 等图 2、Tullo 等图 3 与 Figshare+ 数据按 ${anchor("https://creativecommons.org/licenses/by/4.0/","CC BY 4.0")} 使用，论文图窗有裁剪、缩放、调窗。CoBrALab 体数据与分割见 ${anchor("https://github.com/CoBrALab/atlases","原项目")}，该部分衍生展示遵循 ${anchor("https://creativecommons.org/licenses/by-nc-sa/4.0/","CC BY-NC-SA 4.0")}。图谱使用 MNI152NLin6Asym、Harvard–Oxford 和 Diedrichsen，沿用 Atlas MRI 原有许可与署名。仅限非商业教学使用。</p></section>`;
}


let inputMode="title",myText=study("chu").title,sourceSub="chu-12",extra=false;
function tryView(){
 const runsources=live?$('meta[name="atlas-subjects"]').content.split(",").filter(Boolean).sort((a,b)=>Number(b==="prisma-01")-Number(a==="prisma-01")||a.localeCompare(b)):[];
 if(live&&!runsources.includes(sourceSub))sourceSub=runsources[0];
 app.innerHTML=head("把研究问题转成定位指令",live?"当前页面可以在本机计算新方案。影像、规划和语义处理均留在本机。":"当前页面可以解析新标题，并打开已完成的同类案例。要采集新的虚拟切片，请使用项目中的本机计算版。")+
 `<div class="cols"><section class="card">
 <div class="between"><h2>输入内容</h2>${seg("intentMode",[["title","标题 / 问题"],...(live?[["command","直接指令"]]:[])],inputMode)}</div>
 <textarea aria-label="论文标题、研究问题或指令" id="question" placeholder="输入完整标题，或说明想观察哪个结构" class="section" maxlength="500">${esc(myText)}</textarea>
 <div class="line topgap"><button class="primary" id="analyze">${inputMode==="command"?"准备规划":"解析目标"}</button>${tag("本地规则 · 无外部 API","quiet")}</div>
 <h3 class="section">示例</h3><div id="examples"></div>
 <div class="small topgap">只填研究主题而没有明确脑区时，系统会要求补充目标。标题模式采用教学预设，输入明确方向、厚度或否定条件时请选择本机版的直接指令。</div>
 </section>
 <section><div class="card"><div class="between"><h2>识别结果</h2>${tag(live?"本机计算":"已保存案例")}</div>
 <div id="tryResult"></div></div>
 <div class="card section ${live?"":"hide"}"><h3>虚拟扫描</h3>
 <label class="label" for="source">本机影像</label><select id="source" class="wide">${runsources.map(s=>option(s,subName(s),sourceSub)).join("")}</select>
 <label class="label topgap" for="initial">三片配准模型</label><select id="initial" class="wide">${modelList.map(m=>option(m,modelLabels[m],initial)).join("")}</select>
 <p class="small topgap" id="modelHelp"></p>
 <p class="topgap small"><label><input id="extra" type="checkbox" ${extra?"checked":""}> 允许配准后追加 9 张局部定位像</label></p>
 <p class="small">不勾选时只使用三片。遇到结构不相交或证据不足时，保留原规划。未使用受试者的人工标签。</p>
 <button class="primary wide section" id="compute">运行本机仿真</button><div id="response" role="status"></div>
 </div>
 ${live?"":note("重新规划时，双击项目目录下的“启动个体定位.cmd”。本机版支持新标题、直接指令，以及严格三片和追加定位两种模式。")}
 </section></div>`;
 const examples=inputMode==="title"?[["海马亚区数据集",study("chu").title],["小脑图谱与分割",study("park").title],["抑郁、近期压力与两个脑区",study("treadway").title],["没有明确结构的论文标题",study("tullo").title],["只有研究问题","记忆和学习能力有什么关系？"]]:[
   ["海马 · 局部短轴","观察双侧海马，垂直目标长轴，只覆盖目标区，层厚1毫米"],
   ["左侧丘脑 · 横断位","观察左侧丘脑，横断位，只覆盖目标区，层厚2毫米"],
   ["脑干 · 矢状位","观察脑干，矢状位，只覆盖目标区，层厚2毫米"],
   ["全脑 · AC–PC","全脑横断位，AC-PC，层厚5毫米"],["全脑 · 胼胝体","全脑横断位，胼胝体前后缘，层厚5毫米"]];
 $("#examples").innerHTML=examples.map((x,i)=>`<button class="casebtn" data-id="${i}">${esc(x[0])}</button>`).join("");
 $$("#examples button").forEach(b=>b.onclick=()=>{$("#question").value=examples[Number(b.dataset.id)][1];analyze()});
 listenSeg("intentMode",v=>{inputMode=v;myText=inputMode==="command"?"我想看双侧丘脑的横断位，只覆盖目标区":study("chu").title;tryView()});
 function analyze(){
   myText=$("#question").value.trim();
   const result=inputMode==="command"?{actions:[{prompt:myText}],hints:["直接调用原有中英解剖与规划引擎。"]}:interpret(myText);
   const ready=myText&&result.actions.length;
   $("#tryResult").innerHTML=(ready?result.actions.map((a,i)=>{
     const candidates=Object.values(db.targets).filter(r=>r.key===a.key);
     const example=a.key==="hippocampus"?candidates.find(r=>r.subject==="chu-12"):candidates[0];
     const match=example&&db.intents[({hippocampus:"chu",cerebellum:"park",thalamus:"tullo",pallidum:"pallidum",amygdala:"amygdala"})[a.key]];
     const exact=match&&((match.clarification||match).selection.prompt===a.prompt);
     return `<div class="topgap">${a.token?tag(esc(a.token)):""}${a.assumedSide?tag("默认双侧","quiet"):""}${a.key&&live?`<label class="small"><input type="radio" name="chosen" value="${esc(a.key)}" ${i===0?"checked":""}> 本轮目标</label>`:""}<div class="prompt topgap">${esc(a.prompt)}</div>
       ${example?`<button class="topgap" data-open="${example.subject}" data-key="${a.key}">${exact?"回放相同指令":"查看同结构案例（参数可能不同）"} →</button>`:""}</div>`
   }).join(""):note("请明确要观察的脑区。没有自动生成扫描方案。",true))+
   result.hints.map(h=>`<p class="small topgap">${esc(h)}</p>`).join("");
   $$("#tryResult button").forEach(b=>b.onclick=()=>{phase="local";openScan(b.dataset.open,b.dataset.key)});
   $("#compute").disabled=!ready;
   $("#response").innerHTML="";
 }
 $("#analyze").onclick=analyze;
 $("#question").oninput=()=>{$("#compute").disabled=true;$("#tryResult").innerHTML=note("内容已修改。请重新解析后再查看方案。")};
 $("#source").onchange=e=>{sourceSub=e.target.value;modelHelp()};
 function modelHelp(){
   $("#modelHelp").textContent=({c2:"用五个来源的图像训练，兼顾全局与局部对比。仅用于课程仿真。",calibrated:"原始 7T 训练模板。已有论文案例与验证页均使用 C。",mni:"仅用 MNI 图谱进行刚性配准，作为基础对照。"})[initial];
   if(sourceSub==="prisma-01")$("#modelHelp").textContent+=" 首轮使用三张真实 3T GRE 定位像。后续切片由同次结构 T1 模拟。";
 }
 modelHelp();
 $("#initial").onchange=e=>{initial=e.target.value;modelHelp()};
 $("#extra").onchange=e=>extra=e.target.checked;
 $("#compute").onclick=async()=>{
  if(!live)return;
  const id=runId;
  const elem=$("#compute"),status=$("#response");
  elem.disabled=true;status.innerHTML=note("正在读取三片定位像、估计头位并计算虚拟切片…");
  try{
    const resp=await fetch("/run",{method:"POST",headers:{"Content-Type":"application/json","X-Atlas-Local":token},
         body:JSON.stringify({text:myText,mode:inputMode,choice:$('input[name="chosen"]:checked')?.value||"",subject:sourceSub,follow:extra,initial})});
    const obj=await resp.json();
    if(!resp.ok)throw Error(obj.error||"本机计算失败");
    if(id!==runId)return;
    const ref=obj.subject+"_"+obj.key;
    recent[ref]=obj;
    phase=obj.series.local?"local":obj.rerank?"rerank":obj.series.strict?"strict":"base";
    openScan(obj.subject,obj.key,"T1");
  }catch(err){status.innerHTML=`<div class="errorbox">${esc(err.message)}</div>`;elem.disabled=false}
 };
 analyze();
}
show();
