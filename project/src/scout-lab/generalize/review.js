"use strict";
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const d=JSON.parse($("#bundle").textContent); $("#bundle").remove();
const S=d.stats, G=d.gallery, records=d.rows.registration;
const short={LHSCPD:"LHSCPD",SNSX:"SNSX",IXI_UCLA:"IXI + UCLA",Guys:"IXI · Guy’s",HH:"IXI · HH",IOP:"IXI · IOP",UCLA:"UCLA",Real:"实采 GRE"};
const manual=["LHSCPD","SNSX"], sources=[...manual,"Guys","HH","IOP","UCLA"];
const f=(x,n=2)=>x==null?"—":x.toFixed(n);
const signed=(x,n=2)=>(x>0?"+":"")+f(x,n);
const pct=(a,b)=>f(100*a/b,1)+"%";
const mark=(m,n)=>'<b class="'+({C:"old",C2:"new",Ref:"ref"}[m]||"")+'">'+n+"</b>";
const diff=(data,key)=>{const a=data.paired[key];return signed(a.median)+" ["+signed(a.ci95[0])+", "+signed(a.ci95[1])+"]"};
function table(h,rs){return '<div class="table"><table><thead><tr>'+h.map(x=>'<th scope="col">'+x+'</th>').join("")+'</tr></thead><tbody>'+rs.map(row=>"<tr>"+row.map(x=>"<td>"+x+"</td>").join("")+"</tr>").join("")+"</tbody></table></div>"}
function linkBlob(el,key,name) {
 const a=document.createElement("a"),file=new Blob(["\ufeff",d.csv[key]],{type:"text/csv;charset=utf-8;"});
 const url=URL.createObjectURL(file);a.href=url;a.download=name;el.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$("#regCsv").onclick=()=>linkBlob(document.body,"alignment","C2-alignment.csv");
$("#roiCsv").onclick=()=>linkBlob(document.body,"targets","C2-targets.csv");
function meter(m,x){let r=x.passed/x.n*100;return '<div class="meter '+(m==="C"?"old":"new")+'"><i style="width:'+r+'%"></i></div>'}
function overview(){
 $("#takeaway").textContent=d.conclusion;
 const groups=[["LHSCPD","主检验 · 人工","1.5T · 外部数据集"],["SNSX","回顾性 · 人工","7T · 原来源留出"],["IXI_UCLA","自动参考","1.5T 与 3T · 新来源留出"]];
 $("#overviewCards").innerHTML=groups.map(([k,tag,note])=>{
   const u=S[k],a=u.C,b=u.C2;
   return '<article class="metric"><div class="row"><h3>'+short[k]+'</h3><span class="badge '+(k==="LHSCPD"?"":"sub")+'">'+tag+'</span></div>'+
       '<div class="num">'+mark("C",a.passed+"/"+a.n)+'<small>→</small>'+mark("C2",b.passed+"/"+b.n)+'</div>'+
       meter("C",a)+meter("C2",b)+'<p>'+note+'<br>通过率 '+pct(a.passed,a.n)+" → "+pct(b.passed,b.n)+"</p></article>";
 }).join("");
 function summaryRow(k,m){
   let a=S[k][m];
   return [short[k],mark(m,m),a.valid+"/"+a.n,a.passed+"/"+a.n,f(a.angle_deg.median)+"°",f(a.normal_offset_mm.median),f(a.acpc_mid_mm.median),f(a.tre32_mean.median),(a.review-a.n+a.valid)+"/"+a.valid];
 }
 let header=["来源","模型","有输出","两项通过","角度","法向偏移 mm","AC–PC 中点 mm","32 点误差 mm","提示复核 / 有输出"];
 $("#humanTable").innerHTML=table(header,manual.flatMap(k=>["C","C2"].map(m=>summaryRow(k,m))))+
     table(["配对分析","新增通过","失去通过","双侧 p 值","角度变化 ° [95% CI]","偏移变化 mm [95% CI]"],manual.map(k=>{
       let x=S[k];return [k,x.joint.gained.length,x.joint.lost.length,x.joint.exact_p<.001?x.joint.exact_p.toPrecision(3):f(x.joint.exact_p,3),diff(x,"angle_deg"),diff(x,"normal_offset_mm")]}));
 $("#humanNote").textContent="每人取一次预定头位。连续误差报告有效者中位数，32 点误差先对每人 32 点求均值。技术失败计为未通过。通过状态使用双侧精确 McNemar 检验。配对变化为逐人计算 C2 减 C 后取中位数，95% 区间按人重采样 10,000 次，负值表示误差减小。旧数据集的基线结果已知，本次属于回顾性验证。";
 $("#ablation").innerHTML=table(header,manual.flatMap(k=>["A","C","C2-T","C2"].map(m=>summaryRow(k,m))));
 $("#quality").textContent="复核提示与几何达标是两件事。外部 40 人中 1 人因定位像可见范围过小而未输出。其余 39 人中有 38 人触发 C2 复核提示，含全部 27 名达标者。中心偏差最大的两人为 47.5 mm 和 39.9 mm。任何结果都需要人工核对。";
 if(d.control){
   const q=d.control, a=q.LHSCPD.R12.passed,b=q.LHSCPD.C2.passed;
   $("#controlCsv").onclick=()=>linkBlob(document.body,"single_source","C2-R12.csv");
   $("#contribution").textContent="单换模板（C2-T）在外部组只通过 4/40 人。查看主结果后补做了 R12，只用原来 12 人重算模板和可靠性权重，其余配准步骤与 C2-R 相同。固定新版算法后，外部通过人数由 "+a+" 人变为 "+b+" 人，新增通过 8 人，失去通过 6 人，双侧 p = "+f(q.LHSCPD.joint.exact_p,3)+"。算法改动已经带来大部分提升。现有数据不足以证明扩充训练集本身提高了通过率。补充分析未参与选型。";
   $("#control").innerHTML=table(["方案","训练人数","外部 1.5T","原 7T","新增组自动参考","FOV 角点 RMS mm","海马中心 mm"],
    ["R12","C2"].map(k=>[k==="C2"?"C2-R":"R12 · 补充",k==="C2"?92:12,q.LHSCPD[k].passed+"/40",q.SNSX[k].passed+"/20",q.IXI_UCLA[k].passed+"/26",
      f(k==="R12"?q.IXI_UCLA.R12.repeat_corner_mm:d.repeat.C2.corner_rms_mm),f(q.Chu[k].center_mm.median)]));
 }else $("#contribution").textContent="单换模板（C2-T）在外部组只通过 4/40 人。";
}
function extra(){
 const t=d.repeat;
 const r=[["层组中心位移","center_mm","mm"],["法向角差","angle_deg","°"],["视野八角点 RMS","corner_rms_mm","mm"]];
 $("#repeat").innerHTML='<div class="row"><h3>三种头位的配对差异</h3><button class="download" id="repCsv">导出重复性 ↓</button></div>'+
     table(["项目",mark("C","C"),mark("C2","C2"),"配对变化 [95% CI]","有效对数"],r.map(([title,k,u])=>[title+" "+u,f(t.C[k]),f(t.C2[k]),diff(t,k),t.paired[k].n+"/26"]))+
     '<p class="caption">八个对应角点的三维位移均方根反映有限扫描范围的一致性，属于补充分析。重复性高说明同一个人的扫描更稳定，无法单独证明定位准确，也没有验证不同受试者间 FOV 尺寸的自动选择。</p>';
 $("#repCsv").onclick=()=>linkBlob(document.body,"repeatability","C2-repeatability.csv");
 $("#autoTable").innerHTML=table(["来源","C 通过","C2 通过","C 角度","C2 角度","C 偏移 mm","C2 偏移 mm","参考需复核"],[...sources.slice(2),"IXI_UCLA"].map(k=>{
   const v=S[k],a=v.C,b=v.C2;
   const q=records.filter(z=>z.model==="C"&&z.reference_flags&&(k==="IXI_UCLA"||z.site===k)).length;
   return [short[k],a.passed+"/"+a.n,b.passed+"/"+b.n,f(a.angle_deg.median)+"°",f(b.angle_deg.median)+"°",f(a.normal_offset_mm.median),f(b.normal_offset_mm.median),q+"/"+a.n];
 }));
 $("#autoWarn").textContent="独立全脑参考有 "+S.pseudo_reference_qc.length+" 人触发质控提示。这些受试者全部保留。自动参考与 C2 共享 MNI 坐标系，存在共同偏差的可能。";
 $("#chuTable").innerHTML=table(["模型","有输出","质心误差 mm","最差一人 mm","9 mm 预览覆盖率","完整层组覆盖率"],["C","C2-T","C2"].map(m=>{
   const a=S.Chu[m];return [mark(m,m),a.valid+"/"+a.n,f(a.center_mm.median),f(a.center_mm.worst),f(a.slab9_pct.median)+"%",f(a.volume_pct.median)+"%"]}));
 const q=S.Chu.paired.center_mm;
 $("#chuNote").textContent="质心误差减小 "+q.lower+" 人，增大 "+q.higher+" 人。配对变化及 95% 区间为 "+diff(S.Chu,"center_mm")+" mm。T2 到 T1 的配准也会贡献误差。两名曾用于图示的受试者未计入。";
 const names={amygdala:"杏仁核",hippocampus:"海马",pallidum:"苍白球",thalamus:"丘脑",cerebellum:"小脑"};
 $("#cobraTable").innerHTML=table(["目标","C 质心 mm","C2 质心 mm","C 预览覆盖率","C2 预览覆盖率"],Object.entries(S.CoBrA).map(([k,{C:a,C2:b}])=>[names[k],f(a.center_mm.median),f(b.center_mm.median),f(a.slab9_pct.median)+"%",f(b.slab9_pct.median)+"%"]));
 $("#fitTable").innerHTML=table(["来源","场强与设备","候选人数","质控后","验证","本次三片留出","模板权重"],d.fit);
 $("#templateImg").src=d.templates;
 $("#selectionTable").innerHTML=table(["版本","新增部分","验证分数 ↓","与全脑参考一致","头位间中心差 mm"],Object.entries(d.selection.costs).map(([k,v])=>[mark(k==="R"?"C2":k,k==="C"?"C":"C2-"+k),({C:"旧基线",T:"等权模板",R:"再加局部对比与可靠性权重",X:"再加自动外观适配"})[k],f(v.average,4),v.passed+"/26",f(v.repeat_median.center_mm)]));
 $("#methods").innerHTML=d.methods;
 $("#links").innerHTML=d.sources;
}
const colors={C:"#ffab6d",C2:"#46ebc4",Ref:"#98bbff"};
const explanation={both:"两者均通过",gain:"只有 C2 通过",loss:"只有 C 通过",neither:"两者均未通过"};
const labels={low_similarity:"相似度低",initialization_disagreement:"多起点不一致",optimizer_stopped:"优化提前停止",unstable_fit:"全脑参考对初值敏感",template_disagreement:"两套模板给出的参考不一致",insufficient_anatomy:"可用解剖信号有限"};
const txtFlags=s=>s.split("|").filter(Boolean).map(z=>labels[z]||z).join("、");
const byId={};
for(const v of records){(byId[v.id]??={})[v.model]=v}
byId["Prisma-01"]={};
for(let m of ["C","C2"]){
 const a=d.real.scores.results[m];
 byId["Prisma-01"][m]={...a,valid:true,flags:a.flags.join("|"),reference_flags:""};
}
$("#realTable").innerHTML=table(["方案","夹角","法向偏移 mm","中心距离 mm","提示复核"],["C","C2","R12"].map(m=>{
  const a=d.real.scores.results[m];return [mark(m,m),f(a.angle_deg)+"°",f(a.normal_offset_mm),f(a.center_mm),txtFlags(a.flags.join("|"))||"无"]}));
function outcome(k){const {C:a,C2:b}=byId[k];return a.joint?(b.joint?"both":"loss"):(b.joint?"gain":"neither")}
let ids=[],layer=1;
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
const add=(a,b,t=1)=>a.map((x,i)=>x+t*b[i]);
// Intersect the selected physical plane with the 0-mm locator, then clip to both FOVs.
function segment(plan,F,dist){
 const [x,y,p]=[0,1,3].map(j=>F.slice(0,3).map(v=>v[j]));
 const c=add(plan.center,plan.n,dist),o=add(p,c,-1);
 const a=dot(plan.n,x),b=dot(plan.n,y),k=dot(plan.n,o),h=a*a+b*b;
 if(h<1e-8)return null;
 const X=-a*k/h,Y=-b*k/h,dx=-b/Math.sqrt(h),dy=a/Math.sqrt(h);
 const start=add(add(o,x,X),y,Y),step=add(x.map(q=>q*dx),y,dy);
 let low=-Infinity,high=Infinity;
 for(const [v,q,r] of [[X-80,dx,80.5],[Y-80,dy,80.5],[dot(start,plan.u),dot(step,plan.u),110],[dot(start,plan.v),dot(step,plan.v),110]]){
   if(Math.abs(q)<1e-8){if(Math.abs(v)>r)return null;continue}
   const t=(-r-v)/q,w=(r-v)/q;low=Math.max(low,Math.min(t,w));high=Math.min(high,Math.max(t,w));
 }
 if(low>high)return null;
 return [X+low*dx,Y+low*dy,X+high*dx,Y+high*dy];
}
function draw(){
 if(!ids.length)return;
 const id=$("#subject").value, r=G[id]||d.real.image, z=byId[id], man=manual.includes(r.site);
 const name=man?"人工点参考":"全脑自动参考";
 const show=$$("[data-show]:checked").map(t=>t.dataset.show);
 $("#pos").textContent=(ids.indexOf(id)+1)+" / "+ids.length;
 for(let i=0;i<3;i++){
   let svg="";
   if(i>0)for(const m of ["Ref","C","C2"]){
     if(!show.includes(m)||!r.stacks[m])continue;
     let v=segment(r.stacks[m],r.mats[i],(layer-1)*40);
     if(!v)continue;
     const [x,y,u,w]=v,style={C:'stroke-dasharray="4.5 2.5"',Ref:'stroke-dasharray="1 2.4"',C2:""}[m];
     svg+='<line x1="'+x+'" x2="'+u+'" y1="'+y+'" y2="'+w+'" stroke="'+colors[m]+'" stroke-width="'+(m==="Ref"?1.38:1.03)+'" '+style+' stroke-linecap="round"/>';
   }
   $("#p"+i).innerHTML='<img alt="输入定位像 '+(i+1)+'" src="'+r.scouts[i]+'"><svg viewBox="-.5 -.5 161 161" aria-hidden="true">'+svg+'</svg>';
 }
 $("#refName").textContent=name;
 $("#viewLabel").textContent="全脑横断位　/　第 "+[9,17,25][layer]+" 层，共 33 层　/　层厚 5 mm";
 for(let m of ["C","C2","Ref"]){
   const g=r.stacks[m];$("#shot"+m).innerHTML=g?'<img alt="'+m+' 方案的模拟 T1" src="'+g.scans[layer]+'">':"<span>未得到规划</span>";
 }
 $("#caseLegend").innerHTML="<b>"+short[r.site]+"　"+id+"</b><span class='pill'>"+explanation[outcome(id)]+"</span>";
 $("#caseTable").innerHTML=table(["模型","法向夹角","法向偏移 mm","中心距离 mm","角点 RMS mm","两项通过","复核提示"],["C","C2"].map(m=>{
   const a=z[m];return [mark(m,m),a.valid?f(a.angle_deg)+"°":"—",f(a.normal_offset_mm),f(a.center_mm),f(a.corner_rms_mm),a.valid?(a.joint?"通过":"未通过"):"失败",a.valid?(txtFlags(a.flags)||"无"):"可见解剖过少"];
 }));
 $("#caseWarn").textContent=(!man?"本例使用全脑自动参考。"+(z.C.reference_flags?"参考质控提示为"+txtFlags(z.C.reference_flags)+"。":""):"")+
   ((!z.C.valid||!z.C2.valid)?"原点定位像可见解剖范围过小，保留为失败病例。":"");
 if(r.site==="Real")$("#caseWarn").textContent="首轮为实采 7 mm GRE 定位像。下排为同次 T1 的 5 mm 模拟切片，参考来自独立全脑配准。";
}
function filter(){
 const s=$("#site").value,c=$("#change").value;
 ids=(s==="Real"?["Prisma-01"]:Object.keys(G).filter(k=>s==="all"||s===G[k].site)).filter(k=>c==="all"||outcome(k)===c||(c==="failed"&&(!byId[k].C.valid||!byId[k].C2.valid))).sort();
 const prev=$("#subject").value;
 $("#subject").innerHTML=ids.map(k=>'<option value="'+k+'">'+k+'</option>').join("");
 if(ids.includes(prev))$("#subject").value=prev;
 $("#subject").disabled=!ids.length;
 $("#prev").disabled=$("#next").disabled=ids.length<2;
 $("#empty").hidden=!!ids.length;$("#caseBody").hidden=!ids.length;
 if(!ids.length)$("#pos").textContent="0 / 0";
 draw();
}
function explorer(){
 $("#site").innerHTML=sources.map(k=>'<option value="'+k+'">'+short[k]+' · '+S[k].C.n+' 人</option>').join("")+'<option value="all">全部模拟 · 86 人</option><option value="Real">实采 GRE · 1 人</option>';
 $("#showReal").onclick=()=>{$("#site").value="Real";$("#change").value="all";layer=1;$$("[data-layer]").forEach(t=>t.setAttribute("aria-pressed",String(t.dataset.layer==="1")));filter();$(".viewer").scrollIntoView()};
 $("#site").onchange=$("#change").onchange=filter;
 $("#subject").onchange=draw;
 const move=x=>{if(ids.length){$("#subject").value=ids[(ids.indexOf($("#subject").value)+ids.length+x)%ids.length];draw()}};
 $("#prev").onclick=()=>move(-1);$("#next").onclick=()=>move(1);
 for(const b of $$("[data-show]"))b.onchange=draw;
 for(const b of $$("[data-layer]"))b.onclick=()=>{layer=Number(b.dataset.layer);$$("[data-layer]").forEach(t=>t.setAttribute("aria-pressed",String(t===b)));draw()};
 filter();
}
overview();extra();explorer();
