'use strict';
const previousGroups=[['SNSX','SNSX · 7T'],['LHSCPD','LHSCPD · 1.5T 增强']];
let humanGroup='SNSX',humanID='',humanTrial=1,humanPts='ac',humanOverlay=true;
function humanJump(){
 return `<section class="panel pad mod stack"><div class="line"><h2>全脑 C 与人工标志吻合吗？</h2>${btn('核对人工标志',"jump('manual')",'small')}</div>
 <p>用历史留出数据做了一次单独核查。相对人工参考，C 在 7T 组的达标率为 ${pct(get(D.human.groups.SNSX,'C','pass'),true)}，在 1.5T 增强组为 ${pct(get(D.human.groups.LHSCPD,'C','pass'),true)}。这 60 人没有计入本轮新测试。</p></section>`
}
function setHuman(k,v){
 if(k==='group'){humanGroup=v;humanID=''}
 if(k==='person')humanID=v;
 if(k==='trial')humanTrial=Number(v);
 if(k==='landmarks')humanPts=v;
 if(k==='overlay'){humanOverlay=v;drawHumans();return}
 manualpage()
}
function switchHumanGroup(k){setHuman('group',k)}
function switchLandmarks(k){setHuman('landmarks',k)}
function drawHumans(){
 const data=D.human,r=data.cases[humanID],o=r.trials[humanTrial];
 const pair=humanPts==='ac'?[0,1]:[2,3];
 for(const m of ['R',...ABC]){
   const c=$('hum'+m);
   if(!c)continue;
   const ctx=c.getContext('2d'),img=new Image();
   const stamp=c.dataset.stamp=String(Math.random());
   img.onload=()=>{
     if(c.dataset.stamp!==stamp)return;
     ctx.setTransform(1,0,0,1,0,0);ctx.drawImage(img,0,0,c.width,c.height);
     ctx.setTransform(c.width/data.width,0,0,c.height/data.height,0,0);
     const outline=(pts,col,ref)=>{
       const a=pts[pair[0]],b=pts[pair[1]];
       ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);
       ctx.setLineDash(ref?[6,4]:[]);ctx.lineWidth=3.5;ctx.strokeStyle='#041020aa';ctx.stroke();ctx.strokeStyle=col;ctx.lineWidth=1.9;ctx.stroke();
       ctx.setLineDash([]);
       for(const [x,y] of [a,b]){
         ctx.beginPath();ctx.arc(x,y,ref?6:3.5,0,2*Math.PI);ctx.strokeStyle='#030607';ctx.lineWidth=3.5;ctx.stroke();
         if(ref){ctx.strokeStyle=col;ctx.lineWidth=2.3;ctx.stroke()}else{ctx.fillStyle=col;ctx.fill()}
       }
     };
     if(m==='R'||humanOverlay)outline(r.pts,'#fff499',true);
     if(m!=='R'&&o.methods[m].pts)outline(o.methods[m].pts,COLOR[m],false);
   };img.src=r.img
 }
}
function manualpage(){
 const H=D.human,list=Object.values(H.cases).filter(v=>v.cohort===humanGroup);
 if(!list.some(r=>r.id===humanID))humanID=list[0].id;
 const q=H.cases[humanID],u=q.trials[humanTrial],mt=u.methods,ids=humanPts==='ac'?[0,1]:[2,3];
 const ptNames=['AC','PC','膝部','压部'];
 const name=m=>m==='R'?'人工标志':meth(m);
 const choose=a=>`<canvas id="hum${a}" width="720" height="540"></canvas>`;
 const display=['R',...ABC].map(m=>{
    let desc=m==='R'?'左为前，右为后':mt[m].failed?'无解':ids.map(i=>ptNames[i]+' '+fmt(mt[m].dist[i],1)).join('　')+' mm';
    return tile(choose(m),name(m),desc)
 }).join('');
 const sample=previousGroups.map(([k,n])=>{
    const g=H.groups[k],d=g['B-A'].pass;
    return [n,g.people,g.n,...ABC.map(m=>pct(get(g,m,'pass'),true)),plus(d.mean*100,1)+'　'+ci(d,100,1)]
 });
 const att=previousGroups.flatMap(([k,n])=>AB.map(m=>{
   const g=H.groups[k],z=g.counts[m];
   return [n,tag(m),z.c_pass+' / '+g.n,z.pass+' / '+g.n,z.c_pass_manual_miss,z.c_miss_manual_pass,pct(z.discrepancy/g.n,true)]
 }));
 const detail=previousGroups.flatMap(([k,n])=>ABC.map(m=>{
   const g=H.groups[k];
   return [n,tag(m),...['angle_deg','normal_offset_mm','ac_tre','pc_tre','tre32_mean','genu_splenium_deg','genu_splenium_mid_mm'].map(v=>fmt(get(g,m,v)))]
 }));
 const outcomes=ABC.map(m=>{
   const b=mt[m];
   return [meth(m),b.failed?'无解':b.pass?'通过':'未通过',m==='C'?'参照':b.c_pass?'通过':'未通过',fmt(b.angle_deg)+'°',fmt(b.normal_offset_mm)+' mm',fmt(b.ac_tre)+' mm',fmt(b.pc_tre)+' mm',fmt(b.tre32_mean)+' mm']
 });
 const offsets=['R',...ABC].map(m=>{
   const locations=m==='R'?q.pts:mt[m].pts;
   return [name(m),...ids.map(i=>locations?plus(locations[i][2])+' mm':'无解')]
 });
 const stability=previousGroups.flatMap(([k,n])=>[['/stable','无复核标记'],['/flagged','有复核标记']].map(([suffix,name])=>{
   const g=H.groups[k+suffix];
   return g?[n,name,g.people,g.n,pct(get(g,'C','pass'),true),fmt(get(g,'C','angle_deg')),fmt(get(g,'C','normal_offset_mm'))]:[n,name,0,0,'—','—','—']
 }));
 page.innerHTML=taghead('REFERENCE　/　回顾性核查','全脑 C 距人工解剖标志还有多远？','另用历史版本留出的两组数据，检查全脑参照与人工标志是否一致。这 60 人已在旧项目中用过，与本轮训练、验证和新测试均隔离。结果单独解释。')+`
 <section class="panel pad stack"><div class="line"><h2>以人工标志构建参考坐标系</h2>${btn('返回配准主测试',"jump('reg')",'small')}</div>
 ${table(['历史队列','人数','扰动次数','三片刚性 A','预训练 B','全脑 C','B 减 A（百分点）及 95% 区间'],sample)}
 <div class="hint">达标要求 AC–PC 规划面的法向夹角 ≤5°，沿参考法向的偏移 ≤3 mm。公开的 AC、PC 和中线标志定义参考位姿，FOV 仍用相同图谱规则。每人 3 次扰动，按人等权和配对重抽样。</div>
 <p class="small">SNSX 为 7T T1w。LHSCPD 为 1.5T 增强 T1w，在设备、采集协议和人群上均有差异。此前有 12 名不同的 SNSX 受试者参与训练。本页仅使用另 20 人。同一批人还用于旧版研究，不能当作从未见过的新队列。</p>
 </section>
 <section class="panel pad mod stack"><div class="line"><h2>从正中矢状面看每个点的偏差</h2>
 ${tabs(previousGroups,humanGroup,'switchHumanGroup')}</div>
 <div class="control">${sel('受试者','humanSubject',list.map(z=>[z.id,z.id]),humanID,"setHuman('person',this.value)")}
 ${sel('扰动','humanMove',[0,1,2].map(i=>[i,'第 '+(i+1)+' 次']),humanTrial,"setHuman('trial',this.value)")}
 ${tabs([['ac','AC / PC'],['cc','膝部 / 压部']],humanPts,'switchLandmarks')}
 <label class="check"><input type="checkbox" id="humanOverlay" ${humanOverlay?'checked':''} onchange="setHuman('overlay',this.checked)">叠加人工标志</label></div>
 <p class="small">平移 RAS (${vec([u.tx_mm,u.ty_mm,u.tz_mm])}) mm，总旋转 ${fmt(u.move_deg)}°。已逆向还原到被试原空间，背景为按人工参考重建的相同 T1 切面。模型推理时看不到这张图。</p>
 <div class="images"><div class="grid four human-images">${display}</div>
 <div class="guide">浅黄色空心圈为人工点，实心点为图谱标志迁移后的估计。下方是三维点误差，离开当前平面的偏差在投影中可能不可见。连线用于核对标志方向，与层组中心面有固定距离。</div></div>
 ${humanPts==='cc'?'<div class="note">这里比较的是作者标注的 AFID 19 和 20。它们位于胼胝体膝部和压部。项目采用的前后外缘线另有定义，不能将这两点当作外缘真值。</div>':''}
 ${table(['方法','相对人工','相对 C','面夹角','法向偏移','AC 点误差','PC 点误差','32 点平均误差'],outcomes)}
 <p class="smallnote">上表固定核对 AC–PC。全脑 C 本次${mt.C.ref_flag?'触发复核':'未触发复核'}。</p>
 <details><summary>各点在显示平面左右方向的坐标</summary>${table(['标志来源',...ids.map(i=>ptNames[i])],offsets)}<p class="smallnote">相对于由人工点拟合的正中面。正值代表受试者右侧。</p></details>
 </section>
 <section class="panel pad mod stack"><h2>更换参考后，哪些判断会改变？</h2>
 ${table(['历史队列','方法','对 C 达标','对人工达标','仅对 C 达标','仅对人工达标','不一致率'],att)}
 <p class="small">计数按扰动试次。“仅对 C 达标”表示方法与全脑配准一致，但按人工建立的参考系未通过同一门槛。最后一列合并两类不一致试次。LHSCPD 有 4 次扰动后可见解剖范围不足，A 无解，计为未达标。连续误差仅按有效输出统计。</p>
 <details><summary>人工参考下的点、面和连线误差</summary>
 ${table(['历史队列','方法','面夹角 °','偏移 mm','AC mm','PC mm','32 点 mm','膝压连线 °','连线中点 mm'],detail,'condensed')}
 <p class="smallnote">32 点为各 AFID 的三维欧氏距离平均值。连线比较图谱 AFID 19、20 经配准映射后的方向和中点。</p></details>
 <details><summary>全脑 C 未触发复核时，是否仍有偏差？</summary>
 ${table(['历史队列','C 标记','人数','扰动次数','C 达标率','面夹角 °','偏移 mm'],stability)}
 <p class="smallnote">按主测试规则判断 C 的稳定性，先在每个人内平均。不同子组可能重复包含同一个人。</p></details>
 </section><section class="panel pad mod stack"><h2>参考是怎样建立的？</h2>
 <p>原作者使用 3D Slicer 标注 32 个解剖点。读取原空间 AFIDs 汇总位置，以 AC、PC 的中点和方向定位。用 10 个中线标志以及 11 对双侧标志的中点拟合正中面。和图谱使用同一坐标定义，再迁移同一份全脑计划。人工标志只参与评分和显示。</p>
 <p class="small">来源为 ${doi('10.18112/openneuro.ds004470.v1.0.1','SNSX')}、${doi('10.18112/openneuro.ds004471.v1.0.1','LHSCPD')}。参见 ${ext('https://pmc.ncbi.nlm.nih.gov/articles/PMC7555067/','Lau 等，2020')}、${doi('10.1007/s00429-021-02408-3','Abbass 等，2022')}、${doi('10.1101/2022.11.21.516173','Taha 等，2022')} 和 ${doi('10.1038/s41597-023-02330-9','Taha 等，2023')}。图像做过重切及灰度映射，标志转换至 RAS+ 并投影。原始影像为 CC0，标志按 ${ext('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')} 署名。</p>
 <details><summary>回顾性分析记录</summary><dl><dt>核查方案</dt><dd class="mono">${H.protocol}</dd><dt>预测锁定</dt><dd class="mono">${H.guard}</dd></dl></details>
 <div class="line">${btn('核对主实验',"jump('reg')",'small')}${btn('查看 06 包与复算脚本',"jump('data')",'small')}</div>
 </section>`;
 drawHumans()
}
