/* Secondary, locked 18-person experiment. Shared helpers are defined in view.js. */
let valModel="C",valId="chu-01",valMarked=true,valLeft="base";
function validationView(){
 const studyData=db.validation, info=studyData.summary[valModel], group=info.primary;
 const ids=Object.keys(studyData.cases), rowfor=id=>studyData.cases[id].views[valModel].metrics;
 const cur=studyData.cases[valId], view=cur.views[valModel], v=view.metrics;
 const end=Math.max(1,Math.ceil(Math.max(...ids.flatMap(s=>rowfor(s).error?[]:[rowfor(s).base_center_mm,rowfor(s).local_center_mm]))));
 const axis=x=>100*x/end;
 const signed=x=>Math.abs(x)<.0001?"0.00":(x>0?"+":"")+f(x);
 const qp=x=>x<.0001?"< 0.0001":"= "+f(x,4);
 function item(s){
    const t=rowfor(s),a=t.base_center_mm,b=t.local_center_mm;
    const palette=t.change_mm>.0001?"worse":Math.abs(t.change_mm)<.0001?"tied":"better";
    const label=t.error?"无有效预测":f(a)+" → "+f(b)+" 毫米";
    return `<button class="person ${palette} ${s===valId?"active":""}" data-person="${s}" aria-pressed="${s===valId}" aria-label="${s.slice(-2)} 号，${label}" title="${label}">
       <b>${s.slice(-2)}</b>${t.error?"<span>未完成</span><span>—</span>":`<span class="axis"><i style="left:${axis(Math.min(a,b))}%;width:${axis(Math.abs(b-a))}%"></i><i class="basepoint" style="left:${axis(a)}%"></i><i class="endpoint" style="left:${axis(b)}%"></i></span><strong>${signed(t.change_mm)}</strong>`}</button>`
 }
 function panel(key,title){
    const content=view.images[key];
    return `<figure><div class="cap">${title}<em>推荐 ${v[key+"_preview"]} / 58</em></div>
    <img src="${valMarked?content.marked:content.plain}" alt="${title}的 T1 虚拟切片">
    <figcaption>中心误差 <b>${f(v[key+"_center_mm"]??v.base_center_mm)} mm</b>　9 mm 覆盖 <b>${pct(v[key+"_slab9_pct"])}</b></figcaption></figure>`
 }
 function card(){
    if(v.error)return note("本次规划未完成。"+esc(v.error),true);
    const checks=flags([...(v.qc||"").split("|"),...(v.local_flags||"").split("|")]);
    const left=f(v.base_left_mm)+" → "+f(v.local_left_mm)+" mm";
    const right=f(v.base_right_mm)+" → "+f(v.local_right_mm)+" mm";
    return `<div class="between"><h2>${subName(valId)}　${tag(signed(v.change_mm)+" mm",v.change_mm>0?"warn":"")}</h2>
       <label class="small"><input type="checkbox" id="valMasks" ${valMarked?"checked":""}> 显示轮廓</label></div>
    <div class="line topgap"><span class="small">左图</span>${seg("valLeft",[["base","仅配准"],["rerank","只重选层"]],valLeft)}</div>
    <div class="compare checkpics">${panel(valLeft,valLeft==="base"?"仅配准":"只重选层")}${panel("local","配准后找目标")}</div>
    <p class="small topgap">两张图分别取各自的推荐层。青色是迁移的图谱轮廓，金色是人工标签，重合边缘显示为白色。数值由三维体积计算。</p>
    <div class="row2 topgap">${kpi("左海马质心误差",left)}${kpi("右海马质心误差",right)}</div>
    <div class="topgap">${row("整组覆盖率",pct(v.base_volume_pct)+" → "+pct(v.local_volume_pct))}${row("严格三片的中心误差",f(v.strict_center_mm)+" mm")}${row("局部更新","调整了 "+v.local_sides_matched+" 侧")}
       ${row("T2 ↔ T1 往返偏差",f(cur.closure)+" mm")}</div>
    ${v.local_volume_pct===0?note("本例整组未覆盖人工海马标签。只有模板轮廓，必须复核初始配准。",true):""}
    ${checks?note("本例需复核　"+checks,true):""}
    <details class="section"><summary>查看 3 张原始中心定位像</summary><div class="row3 topgap">${cur.first.map((src,j)=>`<img class="valScout" src="${src}" alt="中心定位像 ${j+1}">`).join("")}</div></details>`
 }
 const summaryRows=[["base","仅配准"],["strict","严格三片匹配"],["rerank","仅更换选层规则"],["local","3 + 9 片"]].map(([k,name])=>[
    name,f(group.center_mm[k]??group.center_mm.base),pct(group.volume_pct[k]??group.volume_pct.base),
    pct(group.slab9_pct[k]),pct(group.area_pct[k])]);
 app.innerHTML=head("同一篇论文，换成另外 18 个人","按同一句海马亚区指令规划。排除论文示例 10 号和 12 号，逐人比较同一初始模板下的两种结果。",seg("valModels",[["C","C · 校准模板"],["A","A · 纯 MNI"]],valModel))+
 `<div class="grid4">
 ${kpi("质心误差中位数",f(group.center_mm.base)+" → "+f(group.center_mm.local)+" mm","仅配准 → 追加定位")}
 ${kpi("个体误差下降",group.better+" / "+group.total,group.worse+" 人上升，"+group.tied+" 人不变，"+(group.total-group.valid)+" 人未完成")}
 ${kpi("配对变化中位数",signed(group.median_change_mm)+" mm","95% 区间　"+num(group.median_change_ci))}
 ${kpi("仅三片时有更新",group.strict_used+" / "+group.total,"追加定位后有 "+group.local_used+" 人得到更新")}
 </div>
 <div class="validation section"><section class="card">
    <div class="between"><h2>逐人误差</h2><div class="small">空心为原值，实心为更新值</div></div>
    <div class="line topgap"><button id="valBest">改善最大</button><button id="valWorst">变化最不利</button>${valModel==="A"?'<button id="valMiss">查看漏扫</button>':""}</div>
    <div class="scale small"><b>编号</b><div class="between"><span>0</span><span>${end/2}</span><span>${end} mm</span></div><b>变化</b></div>
    <div id="persons">${ids.map(item).join("")}</div>
    <p class="small topgap">点任意一行查看图像。青色表示误差减小，橙色表示增大，灰色表示未变。</p>
 </section><section id="valCase" class="card">${card()}</section></div>
 ${valModel==="A"?note("A 的整组覆盖率中位数为 100%，04、05 和 06 号却只有 37.7%、15.5% 和 0%。这三例局部相似度太低，保留了原位置。只看推荐层附近的 9 mm 时，05 和 06 号都没有覆盖海马。",true):note("C 的 18 人中有 11 人改善、7 人变差。两组中位数都约为 3.09 mm。配对变化会先在同一个人身上相减，再取中位数，因此可以得到不同的数值。")}
 <section class="card section"><h2>定位改善和选层改善可以分开看</h2>
 <p class="statsdesc">全部使用 58 层、层厚 1 mm。下表为组内中位数。9 mm 指在原层组里取推荐层及相邻 8 层，与用来定位的 9 张稀疏图像分开计算。面积比以同一层组内人工标签最多的层为分母。</p>
 ${table(["条件","质心误差 mm","全组覆盖","9 mm 覆盖","推荐层面积比"],summaryRows)}
 <p class="small topgap">仅更换选层规则时，沿用刚性配准的中心、角度、视野与层数，只对图谱投影评分。没有用人工轮廓选层。</p></section>
 <section class="card section long"><h2>这 18 人能回答什么？</h2>
 <p>预测和评分方法先锁定，再下载这 18 人的评分影像及轮廓。主分析使用 C，A 检查对初始模板的依赖。两者共用同一局部查找算法。所有人来自 Chu 等同一个采集队列，不能据此推断跨设备表现。</p>
 <p>每人先计算左右海马的平均三维质心距离，再对“更新后减原值”取中位数。95% 区间按人重采样 20,000 次。双侧精确符号检验 p ${esc(qp(group.exact_p))}，不计平局。${group.qc} 人触发初始质量提示，仍计入结果。</p>
 <p>参考采用同人原始 7T T2 与 T1 的刚性互信息配准，按原空间映射标注，剔除内嗅皮层。用反方向配准估计，配对变化中位数为 ${signed(info.reverse.median_change_mm)} mm。仅采用影像头坐标时为 ${signed(info.header.median_change_mm)} mm。往返偏差反映数值稳定性，无法给出真实配准误差。</p>
 <div class="line topgap">${anchor(study("chu").url,"原论文")} ${anchor(study("chu").data,"标注数据")} <button data-go="paper">回到原图</button></div>
 </section>`;
 listenSeg("valModels",s=>{valModel=s;validationView()});
 listenSeg("valLeft",s=>{valLeft=s;validationView()});
 function choose(s){
   valId=s;
   // Recreate the case using the new view, without changing the page's position.
   const pos=window.scrollY;
   validationView();
   if(innerWidth<=880)$("#valCase").scrollIntoView({block:"start"});
   else {window.scrollTo(0,pos);$("#persons [data-person='"+s+"']").focus({preventScroll:true})}
 }
 $$("#persons button").forEach(b=>b.onclick=()=>choose(b.dataset.person));
 $("#valBest").onclick=()=>choose(studyData.pairs[valModel].helpful);
 $("#valWorst").onclick=()=>choose(studyData.pairs[valModel].worst);
 if($("#valMiss"))$("#valMiss").onclick=()=>choose("chu-06");
 if($("#valMasks"))$("#valMasks").onchange=e=>{
    valMarked=e.target.checked;
    $$(".checkpics img").forEach((img,i)=>img.src=view.images[i?"local":valLeft][valMarked?"marked":"plain"]);
 }
}
