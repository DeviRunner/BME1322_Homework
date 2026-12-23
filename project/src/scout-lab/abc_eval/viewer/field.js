'use strict';
// This module only consumes the post-seal paired measurements embedded by report.py.
const fieldNames={lf:'64 mT',lr:'3T · lowres',hr:'3T · highres'};
const fieldKeys=Object.keys(fieldNames),fieldMods=[['T1','T1w'],['T2','T2w'],['FLAIR','FLAIR']];
const originLabels={header:'文件原点',grid:'网格中心'};
let fOrigin='header',fMod='T1',fID='',fTrial=1,fAxis=2,fLines=true;
function setField(k,v){
 if(k==='origin')fOrigin=v;
 if(k==='mod')fMod=v;
 if(k==='id')fID=v;
 if(k==='trial')fTrial=Number(v);
 if(k==='axis')fAxis=Number(v);
 if(k==='lines'){fLines=v;drawFields();return}
 fieldpage();
}
function drawFields(){
 const source=D.extra.records[fID][fMod];
 for(const o of Object.keys(originLabels)){
   for(const p of fieldKeys){
     const el=$('cross_'+o+'_'+p);
     if(el)paint(el,source[p][o][fTrial],fAxis,'acpc',17,{A:fLines,B:fLines,C:fLines})
   }
 }
}
function fieldpage(){
 const F=D.extra,ids=Object.keys(F.records);
 if(!ids.includes(fID))fID=ids[0];
 const scans=F.records[fID][fMod];
 const origins=Object.keys(originLabels),mod=labels[fMod]||fMod;
 const group=(p,o=fOrigin,c=fMod)=>F.summary[[o,p,c].join('/')];
 const asD=(r,s=1)=>!Number.isFinite(r?.mean)?'—':plus(s*r.mean,1)+'　'+ci(r,s,1);
 const output=(p,o=fOrigin)=>scans[p][o][fTrial];
 const r0=output('lf');
 const g=fieldKeys.map(p=>group(p));
 const physical=F.support['header/lf'];
 const coverage=origins.flatMap(o=>fieldKeys.map(p=>{
   const line=F.support[o+'/'+p];
   return [originLabels[o],fieldNames[p],fmt(line.midpoint_distance_mm,1),line.inside+' / '+line.n,pct(line.scout_grid_pct),pct(line.C_source_box_pct),ABC.map(m=>line.failed[m]).join(' / ')]
 }));
 const choices=fieldMods.map(([c,n])=>[c,n+(c==='FLAIR'?' · 未训练':'')]);
 const drawings=origins.map(o=>`<div class="grid three thumbs furow">${fieldKeys.map(p=>{
   const record=output(p,o),b=record.methods.B;
   const vals=b.failed?'算法失败':fmt(b.angle_deg,1)+'° · '+fmt(b.normal_offset_mm,1)+' mm';
   return tile(`<canvas id="cross_${o}_${p}" width="502" height="502"></canvas>`,
        fieldNames[p]+'<span class="fi-ol">'+originLabels[o]+'</span>',`B　${vals}${record.flag?'　C*':''}`)
 }).join('')}</div>`).join('');
 const summary=fieldKeys.map((p,i)=>{
   const k=g[i],a=get(k,'A','pass'),b=get(k,'B','pass');
   return [fieldNames[p],k.n,pct(a,true),pct(b,true),plus(k.delta.mean*100,1),ci(k.delta,100,1),k.ref_flag+' / '+k.n]
 });
 const stageRows=fieldKeys.map(p=>{
    const item=F.stages[[fOrigin,p,fMod].join('/')];
    const v=item.means;
    return [fieldNames[p],['T1','T2','PD'].map(c=>item.routes[c]||0).join(' / '),pct(v.init_pass,true),pct(v.final_pass,true),
       fmt(v.init_angle_deg)+'° / '+fmt(v.final_angle_deg)+'°',fmt(v.init_normal_offset_mm)+' / '+fmt(v.final_normal_offset_mm),
       item.gained+' / '+item.lost]
 });
 const paired=fieldKeys.map(p=>{
   const pp=m=>F.paired[[p,fMod,'grid-header',m].join('/')];
   return [fieldNames[p],pct(get(group(p,'header'),'B','pass'),true),pct(get(group(p,'grid'),'B','pass'),true),asD(pp('A').pass,100),asD(pp('B').pass,100)]
 });
 const acq=fieldKeys.slice(0,1).concat('hr').map(p=>{
    const pp=m=>F.paired[[fOrigin,fMod,p+'-lr',m].join('/')];
    return [fieldNames[p]+' 减 3T · lowres',asD(pp('A').pass,100),asD(pp('B').pass,100),asD(pp('C').movement_deg)]
 });
 const records=fieldKeys.map(p=>{
   const b=scans[p],a=output(p);
   return [fieldNames[p],b.shape.join(' × '),b.spacing.map(x=>fmt(x,2)).join(' × '),vec(b.midpoint),fmt(b.distance,1),
           a.inside?'在范围内':'在范围外',b.sform+' / '+b.qform]
 });
 const individual=origins.flatMap(o=>fieldKeys.map(p=>{
    const a=output(p,o);
    const ab=m=>{const z=a.methods[m];return z.failed?'失败':fmt(z.angle_deg)+'° / '+fmt(z.normal_offset_mm)+' mm'};
    return [originLabels[o],fieldNames[p],ab('A'),ab('B'),...ABC.map(m=>fmt(a.methods[m].movement_deg)+'°'),a.flag?'复核':'常规']
 }));
 const groups=origins.flatMap(o=>fieldKeys.map(p=>{
     let q=group(p,o);
     const one=m=>fmt(get(q,m,'movement_deg'))+'° / '+fmt(get(q,m,'movement_origin_mm'))+' mm'+(q.methods[m].movement_deg.samples<q.n?'（'+q.methods[m].movement_deg.samples+' 次）':'');
     return [originLabels[o],fieldNames[p],...ABC.map(one),q.ref_flag+' / '+q.n]
 }));
 const all=fieldMods.flatMap(([c,n])=>fieldKeys.map(p=>{
    const pair=o=>AB.map(m=>pct(get(group(p,o,c),m,'pass'),true)).join(' → ');
    return [n,fieldNames[p],pair('header'),pair('grid'),group(p,'header',c).ref_flag+' / '+group(p,'header',c).n,group(p,'grid',c).ref_flag+' / '+group(p,'grid',c).n]
 }));
 page.innerHTML=taghead('SUPPLEMENT　/　同人配对','同一批人换了场强，三片还能对准吗？',
  '莱顿大学医学中心的 11 名新受试者均有 64 mT 和两组 3T 扫描。每人三种对比度、三次相同的模拟头动。主实验结束后追加，模型和阈值均保持不变。')+`
 <section class="panel pad stack">
 <div class="line"><h2>与全脑 C 的 AC–PC 一致性</h2>
 <div class="control">${tabs(choices,fMod,'switchFieldMod')}${tabs(Object.entries(originLabels),fOrigin,'switchOrigin')}</div></div>
 ${table(['协议 · '+mod,'扰动次数','三片刚性 A','预训练 B','B 减 A（百分点）','配对 95% 区间','C 需复核'],summary)}
 <div class="hint">${fOrigin==='header'?`使用文件原点时，64 mT 组的 ${physical.at_corner_volumes} / 33 份原点位于网格角落。该组主要反映坐标错位风险，建议切换到“网格中心”对照。`:'先把整幅网格的物理中心移到原点，再施加相同随机头动。这个对照只使用文件头，不用解剖标志或参考答案。'} 达标要求法向夹角 ≤5°，沿 C 法向的偏移 ≤3 mm。保留全部 C 警告，无解计未达标。</div>
 <details><summary>核对每个协议的图像范围与无解次数</summary>
 ${table(['原点','协议','原图中心距零点（mm）','加扰后原点在图内','三片采样有效比例','C 网格覆盖比例','无解次数 A / B / C'],coverage,'condensed')}
 <p class="smallnote">每行合并三个对比度，共 99 次扰动。第三列为平移前的原始网格中心距文件原点的平均值。三片采样有效比例为三层中心面中落入原图插值范围的像素占比。C 网格覆盖比例按原图内 25 × 25 × 25 个等体积小格中心估计。两者只描述几何范围，无法衡量脑组织含量。</p></details>
 <p class="small">64 mT 和 FLAIR 均未参与训练。低场取首次访视的第一个序列组。3T 的 lowres、highres 沿用作者命名，重建体素间距因序列而异。设备、序列和访视也有差异，不能把差值全部归因于场强。</p>
 </section>
 <section class="panel pad mod stack">
 <div class="line"><h2>核对同一个人的六组三片</h2><div class="badges">${chip(mod)}${chip('第 '+(fTrial+1)+' 次扰动')}${chip(sn[fAxis])}</div></div>
 <div class="control">
 ${sel('受试者','fieldID',ids.map(id=>[id,id]),fID,"setField('id',this.value)")}
 ${sel('对比度','fieldMod',fieldMods,fMod,"setField('mod',this.value)")}
 ${sel('扰动','fieldTrial',[0,1,2].map(v=>[v,'第 '+(v+1)+' 次']),fTrial,"setField('trial',this.value)")}
 ${sel('显示方向','fieldAxis',sn.map((s,i)=>[i,s]),fAxis,"setField('axis',this.value)")}
 <label class="check"><input type="checkbox" ${fLines?'checked':''} id="fieldLines" onchange="setField('lines',this.checked)">显示中心切面</label></div>
 <div class="field-split"><div class="images">
 <div class="line">${regLegend(false)}</div>${drawings}
 <div class="guide">上排使用文件原点，下排使用网格中心。下方数字是 B 相对 C 的法向夹角和偏移，C* 表示参考需复核。交线不在当前视野内时不绘制。点击图像可放大。</div></div>
 <div class="stack field-side"><h3>三片都经过模拟原点</h3>
 <p class="small">本次平移 RAS 为 (${vec([r0.tx_mm,r0.ty_mm,r0.tz_mm])}) mm，总旋转 ${fmt(r0.move_deg)}°。三种协议的随机运动和噪声种子相同。</p>
 <h3>图像中心离文件原点多远？</h3>
 ${table(['来源','距离（mm）'],fieldKeys.map(p=>[fieldNames[p],fmt(scans[p].distance,1)]),'condensed')}
 <p class="small">距离按扰动前的影像头计算。两种原点定义都无法证明扫描当时的磁体等中心位于何处。图像均由 T1w、T2w 或 FLAIR 体数据模拟，未使用实采定位序列。</p>
 <div class="hint">观察定位原点变化后，横断位是否仍经过同一脑区。再切到矢状位，核对三种方法给出的 AC–PC 规划线。</div>
 </div></div>
 <details><summary>这次扰动的误差与原始网格</summary>
 ${table(['原点','协议','A 夹角 / 偏移','B 夹角 / 偏移','A 旋转恢复误差','B 旋转恢复误差','C 旋转恢复误差','C 标记'],individual,'condensed')}
 <p class="smallnote">下表检查当前选中的${originLabels[fOrigin]}。中心 RAS 坐标取自原文件，原点是否落入图像则按加扰后的网格计算。</p>
 ${table(['来源','矩阵','体素间距（mm）','几何中心 RAS（mm）','距原点','原点位置','sform / qform'],records,'condensed')}</details>
 </section>
 <section class="panel pad mod stack"><div class="line"><h2>网络初始位姿和精配准，哪一步有偏差？</h2>${chip(mod+' · '+originLabels[fOrigin])}</div>
 ${table(['协议','模板次数 T1 / T2 / PD','初始达标','最终达标','夹角 初 / 终','偏移 初 / 终（mm）','新增达标 / 失去达标'],stageRows,'condensed')}
 <p class="small">仅比较 B 留存的两阶段输出，均相对同一全脑 C。三类模板来自训练集。FLAIR 没有自己的分支。分支名称描述网络识别到的图像外观，不能作为真实扫描序列的依据。</p>
 <div class="hint">以网格居中的 3T · lowres T1w 为例，33 次都选了 PD 模板。网络初始和精配准后各有 2 次达标，1 次新通过，1 次失去达标。偏差在初始阶段就已存在，单凭这些结果不能断定模板是唯一原因。64 mT 的同一设置下，T1w 达标从 6 次增加到 27 次。</div>
 </section>
 <section class="panel pad mod stack"><div class="line"><h2>同人配对差值</h2>${chip(mod+' · '+originLabels[fOrigin])}</div>
 <p class="small">先在同一个人内计算配对差，再将 11 人等权平均。方括号为逐人重抽样 5,000 次得到的 95% 描述性区间。多个探索性比较未作多重校正。</p>
 ${table(['协议','文件原点 B','网格中心 B','A 变化（百分点）','B 变化（百分点）'],paired)}
 <p class="smallnote">变化量为网格中心达标率减文件原点达标率。正值表示使用网格中心时与全脑参照更一致。</p>
 ${table(['固定'+originLabels[fOrigin],'A 达标率差（百分点）','B 达标率差（百分点）','C 旋转恢复误差差值（°）'],acq)}
 <p class="smallnote">同一种对比度下，均以 3T · lowres 为比较基准。达标率越高越好，恢复误差越低越好。</p>
 </section>
 <section class="panel pad mod stack"><h2>用已知运动检查 A、B 和 C</h2>
 <p>当前对比度为 ${mod}。表内为旋转恢复误差与原点平移恢复误差，均相对于各自的零扰动结果。仅在两次均有解时计算。每格 33 次，不足时标出有效次数。固定偏差可能在相减时抵消。</p>
 ${table(['原点','协议','A 三片刚性','B 三片预训练','C 全脑','C 需复核'],groups)}
 <details><summary>同时查看三种对比度、三种协议</summary>
 ${table(['影像','协议','文件原点 A → B','网格中心 A → B','文件 C 复核','网格 C 复核'],all)}</details>
 <details><summary>补充资料及文件校验</summary><p>Ruben van den Broek, Beatrice Lena, Andrew Webb. ${doi('10.5281/zenodo.15862148','Paired 64mT and 3T Brain MRI Scans of Healthy Subjects for Neuroimaging Research, v3')}。定位像经过重采样、加噪、灰度映射及缩放。</p>
 <dl><dt>补充方案</dt><dd class="mono">${F.protocol}</dd><dt>预测锁定</dt><dd class="mono">${F.guard}</dd></dl>
 <pre class="fieldlicense">${esc(F.license)}</pre></details>
 <div class="line"><p class="small">99 份体数据，792 组三片输入，含零扰动。与主测试人群分开报告。</p>${btn('下载数据与复算脚本',"jump('data')",'small')}</div>
 </section>`;
 drawFields()
}
function switchFieldMod(v){setField('mod',v)}
function switchOrigin(v){setField('origin',v)}
