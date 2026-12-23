'use strict';
const D=JSON.parse(document.getElementById('records').textContent);
document.getElementById('records').remove();
const page=document.getElementById('page'),$=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ABC=['A','B','C'],AB=['A','B'],rm={A:'三片刚性配准',B:'三片预训练配准',C:'全脑配准'},pm={A:'直接迁移',B:'重选层',C:'原三片搜索'};
const labels={T1:'T1w',T2:'T2w',PD:'PDw',T1map:'定量 T1 图',WMn:'白质抑制'},sites={HH:'Hammersmith',Guys:"Guy’s",IOP:'Institute of Psychiatry',LEI:'Leipzig'};
const studies={UNC:'配对 3T / 7T',THA:'手工丘脑分割',ED:'人工脑回边界',HE:'真实海马扫描'};
const titles={caudate:'尾状核',putamen:'壳核',thalamus:'丘脑',hippocampus:'海马',cerebellum:'小脑半球',thal_cor:'左丘脑 · 冠状位',thal_ax:'左丘脑 · 横断位',hippo_real:'海马 · 实际层组',cg:'扣带回',sfg:'额上回',smg:'缘上回'};
const panelTitle={a3_ax:'3T 横断位',a3_co:'3T 冠状位',a3_sa:'3T 矢状位',a7_ax:'7T 横断位',a7_co:'7T 冠状位',a7_sa:'7T 矢状位',wm_co:'7T 冠状位',wm_ax:'7T 横断位',b3_ax:'3T 对比度核对',b7_ax:'7T 对比度核对',ed_sa:'1.5T 矢状位'};
const title=k=>k.startsWith('wm')?'Saranathan 等':k.startsWith('ed')?'Mikhael 等':'Chen 等';
const cn={axial:'横断位',coronal:'冠状位',sagittal:'矢状位',acpc:'AC–PC',callosal:'胼胝体前后端',stem:'脑干参考线',midline:'大脑中线'};
const COLOR={A:'#ffb655',B:'#54ecd2',C:'#a6baff'};
const fmt=(v,d=2)=>Number.isFinite(v)?v.toFixed(d):'—';
const plus=(v,d=2)=>!Number.isFinite(v)?'—':(v>0?'+':'')+fmt(v,d);
const pct=(v,frac=false)=>Number.isFinite(v)?fmt(v*(frac?100:1),1)+'%':'—';
const vec=a=>a.map(n=>fmt(n,1)).join('，');
const U=a=>Array.from(new Set(a)),mean=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:NaN;
const get=(g,m,k)=>g?.methods?.[m]?.[k]?.mean, sort=(arr,f)=>[...arr].sort((a,b)=>f(a)-f(b));
const chip=(v,color='')=>`<span class="chip ${color}">${v}</span>`,tag=m=>`<span class="tag ${m}">${m}</span>`;
const meth=(m,names=rm)=>tag(m)+names[m],btn=(text,event,cls='')=>`<button type="button" class="${cls}" onclick="${event}">${text}</button>`;
const dot=m=>`<span class="dot ${m}"></span>`;
function jump(id){if(location.hash==='#'+id){render();return}location.hash=id}
const legend=(names=rm,ms=ABC)=>`<div class="legend">${ms.map(m=>`<span>${dot(m)}${m} · ${names[m]}</span>`).join('')}</div>`;
const taghead=(a,b,c)=>`<div class="page-head"><div class="kicker">${a}</div><h1>${b}</h1><p class="lead">${c}</p></div>`;
const table=(cols,rows,cls='')=>`<div class="tbl ${cls}"><table><thead><tr>${cols.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c??'—'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const card=(name,num,note)=>`<div class="card"><div class="statlabel">${name}</div><div class="stat">${num}</div><p class="small">${note}</p></div>`;
const num=(v,unit='',m='')=>`<span class="num text ${m}">${v}</span>${unit?`<i>${unit}</i>`:''}`;
const pair=(x,y,s='',a='A',b='B')=>num(x,'',a)+'<span class="arrow">→</span>'+num(y,s,b);
const sel=(name,id,options,val,handler,cls='')=>`<label class="${cls}">${name}<select aria-label="${name}" id="${id}" onchange="${handler}">${options.map(o=>`<option value="${esc(o[0])}" ${String(o[0])===String(val)?'selected':''}>${esc(o[1])}</option>`).join('')}</select></label>`;
const tabs=(options,selected,cb)=>`<div class="tabs">${options.map(([v,s])=>`<button class="${v===selected?'on':''}" aria-pressed="${v===selected}" onclick="${cb}('${v}')">${s}</button>`).join('')}</div>`;
function bars(data,ms=ABC,max=100,f=pct){
 return `<div class="barchart">${data.map(([name,desc,vals])=>`<div class="bargroup"><h3>${name}<small>${desc}</small></h3><div class="bars">${ms.map((m,i)=>`<div class="barline ${m}"><b>${m}</b><div class="track"><i style="width:${Math.min(100,Math.max(0,vals[i]/max*100))}%"></i></div><strong>${f(vals[i])}</strong></div>`).join('')}</div></div>`).join('')}</div>`;
}
function ci(v,mul=1,d=2){
 return !v?.ci?'—':`[${plus(v.ci[0]*mul,d)}, ${plus(v.ci[1]*mul,d)}]`;
}
const ext=(uri,label)=>`<a target="_blank" rel="noopener noreferrer" href="${esc(uri)}">${label} ↗</a>`;
const doi=(s,n)=>ext('https://doi.org/'+s,n);
const tile=(im,cap,foot='',mask='')=>`<div tabindex="0" role="button" aria-label="放大${esc(cap.replace(/<.*?>/g,''))}" class="tile" onclick="enlarge(this)" onkeydown="if(event.key==='Enter')enlarge(this)"><div class="cap">${cap}</div><div class="im">${im.startsWith('<canvas')?im:`<img alt="" src="${im}">`}${mask?`<img alt="参考标注" class="overlay" src="${mask}">`:''}</div>${foot?`<div class="foot">${foot}</div>`:''}</div>`;
function enlarge(el){
 let copy=el.cloneNode(true);copy.removeAttribute('onclick');copy.removeAttribute('onkeydown');
 const canvas=el.querySelector('canvas');
 if(canvas){let a=copy.querySelector('canvas');a.getContext('2d').drawImage(canvas,0,0)}
 if(el.closest('.overoff'))copy.classList.add('overoff');
 $('zoombody').replaceChildren(copy);$('zoom').showModal();
}
$('close').onclick=()=>$('zoom').close();
$('zoom').addEventListener('click',e=>{if(e.target===$('zoom'))$('zoom').close()});
function deriveExamples(){
 const main=D.reg.filter(r=>r.contrast!='T1map'),reliable=main.filter(r=>!r.flag);
 const gains=reliable.filter(r=>r.methods.B.pass===1&&!r.methods.A.pass&&r.contrast==='T1');
 const chosen=sort(gains,r=>Math.abs(r.methods.A.angle_deg-8)+Math.abs(r.methods.B.angle_deg-2)+Math.abs(r.methods.A.normal_offset_mm-4))[0]||main[0];
 const poor=sort(main.filter(r=>r.field===7&&!r.flag&&!r.methods.B.pass),r=>-r.methods.B.center_mm)[0];
 const q=sort(D.reg.filter(r=>r.contrast==='T1map'),r=>-r.methods.B.normal_offset_mm)[0];
 return [chosen,sort(main.filter(r=>r.methods.A.pass&&r.methods.B.pass&&!r.flag),r=>r.methods.B.center_mm)[0],poor,q,main.find(r=>r.flag)].map(o=>D.reg.indexOf(o))
}
const examples=deriveExamples();
let rid=examples[0],rg='weighted',basis='acpc',regfilter='weighted',visible={A:true,B:true,C:true},pgroup='UNC',ptype='paper',ptask='all',pi=0,overlay=true,regplane=17;
let regStat=0;
function regLegend(interactive){
 return `<div class="legend">${ABC.map(m=>`<label class="${m}">${interactive?`<input type="checkbox" ${visible[m]?'checked':''} onchange="visible['${m}']=this.checked;drawScout()">`:''}<i class="key"></i>${m} ${rm[m]}</label>`).join('')}</div>`;
}
const dot3=(a,b)=>a.reduce((x,v,i)=>x+v*b[i],0);
function lineOverlay(frame,geom,layer=17){
 const n=geom.normal,xyz=geom.xyz.map((v,i)=>v+5*(layer-17)*n[i]);
 const col=frame.slice(0,3).map(r=>r[0]),row=frame.slice(0,3).map(r=>r[1]),p=frame.slice(0,3).map((r,i)=>r[3]-xyz[i]);
 const f=dot3(n,col),g=dot3(n,row),h=dot3(n,p),den=f*f+g*g;
 if(den<1e-9)return null;
 const dx=-g/Math.sqrt(den),dy=f/Math.sqrt(den);
 const dist=(h+80*(f+g))/den,x=80-f*dist,y=80-g*dist;
 let low=-350,high=350;
 for(const [a,w] of [[geom.u,110],[geom.v,110]]){
   const q=dot3(a,p)+dot3(a,col)*x+dot3(a,row)*y,s=dot3(a,col)*dx+dot3(a,row)*dy;
   if(Math.abs(s)<1.e-8){if(Math.abs(q)>w)return null;continue}
   const j=(-w-q)/s,k=(w-q)/s;
   low=Math.max(low,Math.min(j,k));high=Math.min(high,Math.max(j,k));
 }
 if(high<low)return null;
 return [[x+dx*low+.5,y+dy*low+.5],[x+dx*high+.5,y+dy*high+.5]]
}
function paint(canvas,rec,axis,b,layer,show){
 const img=new Image(),ctx=canvas.getContext('2d');
 const token=canvas.dataset.token=String(Math.random());
 img.onload=()=>{
   if(canvas.dataset.token!==token)return;
   const size=canvas.width;
   ctx.setTransform(1,0,0,1,0,0);ctx.drawImage(img,0,0,size,size);ctx.setTransform(size/161,0,0,size/161,0,0);
   for(const m of ['A','B','C']){
     if(!show[m]||!rec.methods[m][b])continue;
     const pts=lineOverlay(D.frames[axis],rec.methods[m][b],layer);if(!pts)continue;
     ctx.beginPath();ctx.moveTo(...pts[0]);ctx.lineTo(...pts[1]);
     ctx.setLineDash(m==='C'?[4,2.5]:[]);ctx.lineWidth=1.8;ctx.strokeStyle='#001222bb';ctx.stroke();ctx.lineWidth=1.04;ctx.strokeStyle=COLOR[m];ctx.stroke();
   }
 };
 img.src=rec.scout[axis]
}
const canvases=(prefix='sc')=>[0,1,2].map(i=>`<canvas id="${prefix}${i}" width="580" height="580"></canvas>`);
function drawScout(){
 const r=D.reg[rid];
 for(let i=0;i<3;i++){const el=$('sc'+i);if(el)paint(el,r,i,basis,regplane,visible)}
 if($('sliceNo'))$('sliceNo').innerText=regplane;
}
const sn=['横断位','冠状位','矢状位'];
function home(){
 const g=D.summary.weighted,st=D.stability.repeat,delta=g['B-A'].pass,exp=D.reg[examples[0]];
 const hit=k=>AB.map(m=>get(D.summary[k],m,'pass')*100);
 const all=D.planSummary,ps=all?.paper;
 page.innerHTML=`<section class="hero">
 <div><div class="kicker">BME1332　/　独立测试</div><h1>三张定位像能把切片放准吗？</h1>
 <p>先用三片定位像估计头位，再按解剖目标选择切片。两组测试分别检查配准误差和最终选层，受试者与训练、验证名单相互独立。</p>
 <div class="line start">${btn('查看配准结果　↗',"jump('reg')",'action')}${ps?btn('比较规划策略',"jump('plan')",'subaction'):''}</div></div>
 <div class="stage"><div class="grid three thumbs">${canvases('hero').join('')}</div>
 <div class="line">${regLegend(false)}</div><p class="small" style="margin-top:6px">示例 ${exp.scan} · 第 ${exp.trial} 次扰动。线条表示 AC–PC 中心切面。</p></div>
 </section>
 <div class="grid three mod">
 ${card('配准达标率　A → B',pair(pct(get(g,'A','pass'),true),pct(get(g,'B','pass'),true)),`提高 ${fmt(100*delta.mean,1)} 个百分点，配对 95% 区间 ${ci(delta,100,1)}。`)}
 ${card('重复摆位后 FOV 角点偏差　A → B',pair(fmt(get(st,'A','corner_rms_mm')),fmt(get(st,'B','corner_rms_mm')),'mm'),`还原已知运动后，两两比较 8 个角点。全脑 C 为 ${fmt(get(st,'C','corner_rms_mm'))} mm。`)}
 ${card('7T T1w 达标率　A → B',pair(...hit('7T').map(v=>pct(v))),`22 人，66 次扰动。这个分组中 B 的达标率低于 A，不能把总体提升推广到每个场强。`)}
 </div>
 <div class="grid two mod">
 <section class="panel pad stack"><div class="line"><h2>01　头位配准</h2>${chip('58 人 · 390 次主测试')}</div>
 <p>全脑 C 给出比较参照。三片方法 A 和 B 在同一组定位像上独立估计位姿。下图按场强列出 AC–PC 切面达标率。</p>
 ${bars(['1.5T','3T','7T'].map(k=>[k,D.summary[k].people+' 人',hit(k)]),AB,100,q=>pct(q))}
 <div class="line">${legend(rm,AB)}${btn('查看分层与区间',"jump('reg')",'small')}</div>
 <div class="hint">每人三次加扰，每轴位移小于 10 mm，总旋转角小于 10°。另一组 66 次定量 T1 图测试单独报告。</div></section>
 <section class="panel pad stack"><div class="line"><h2>02　目标切片规划</h2>${chip(ps?D.audit.people+' 人 · '+ps.panels+' 个论文面板':'独立样本')}</div>
 ${ps?`<p>固定配准 B，比较三种选片策略。下表统计推荐层在目标处距论文切面的距离，越小越好。</p>
 ${table(['策略','距论文切面','方向差'],ABC.map(m=>[meth(m,pm),fmt(get(ps,m,'paper_rms_mm'))+' mm',fmt(get(ps,m,'paper_angle_deg'))+'°']))}
 <p class="small">论文切面来自 ${ps.people} 人，按面板再按人汇总。这里直接迁移的平均偏差最小。另用 10 人的配对序列检查，搜索使 5 mm 窗内目标相对含量提高了 ${fmt(all.UNC['C-A'].band_rel_pct.mean,1)} 个百分点。两项指标回答不同的问题。</p>
 <div class="line">${btn('核对论文图与模拟切片',"jump('review')",'dark small')}${btn('查看覆盖率',"jump('plan')",'small')}</div>`:'<p>正在整理配对参考。</p>'}
 </section></div>
 ${D.extra?`<section class="panel pad mod stack"><div class="line"><h2>同一批人在 64 mT 和 3T 的表现</h2>${btn('查看跨场强补充实验',"jump('field')",'small')}</div>
 <p>再用 11 名新受试者的 T1w、T2w、FLAIR 做配对比较。切换定位原点，观察图像坐标对三片配准的影响。结果与两组主测试分开报告。</p></section>`:''}
 ${D.human?humanJump():''}
 <div class="panel pad mod stack"><h2>两组 A、B、C 分别做什么</h2>
 ${table(['实验','A','B','C'],[['配准','三张定位像 + 固定图谱','三张定位像 + 重训模型','整幅三维图像配准'],['规划','沿用图谱推荐层','在原层组内重新选层','在原三片内搜索解剖目标']])}
 <p class="small">所有实验在离线模拟环境中运行。全脑配准只作为配准参照，规划阶段的三个策略都使用同一次三片预训练配准。论文图和被试标注只参与评分。</p></div>`;
 for(let i=0;i<3;i++)paint($('hero'+i),exp,i,'acpc',17,{A:true,B:true,C:true})
}


const groups=[
 ['weighted','主测试 · 全部加权像'],['reference_stable','敏感性 · C 稳定子集'],
 ['1.5T','1.5T · 三种加权像'],['3T','3T · 三种加权像'],['7T','7T · T1w'],
 ['T1','T1w · 所有场强'],['T2','T2w · 1.5T 和 3T'],['PD','PDw · 1.5T 和 3T'],
 ['T1map','附加挑战 · 定量 T1 图'],['1.5T_T1','1.5T · T1w'],['3T_T1','3T · T1w'],
 ['1.5T_T2','1.5T · T2w'],['3T_T2','3T · T2w'],['1.5T_PD','1.5T · PDw'],['3T_PD','3T · PDw'],
 ['angle1','总旋转 0–3.33°'],['angle2','总旋转 3.33–6.67°'],['angle3','总旋转 6.67–10°'],
 ['shift1','最大单轴位移 0–3.33 mm'],['shift2','最大单轴位移 3.33–6.67 mm'],['shift3','最大单轴位移 6.67–10 mm'],
 ...Object.entries(sites).map(([k,v])=>[k,'中心 · '+v])];
function selectReg(g){
 return D.reg.filter(r=>{
  if(g==='T1map')return r.contrast==='T1map';
  if(r.contrast==='T1map')return false;
  if(g==='weighted')return true;
  if(g==='reference_stable')return !r.flag;
  if(g.startsWith('angle'))return r.trial===+g.slice(-1);
  if(g.startsWith('shift'))return 1+Math.floor(.3*Math.max(...[r.tx_mm,r.ty_mm,r.tz_mm].map(Math.abs)))===+g.slice(-1);
  return g===r.field+'T'||g===r.contrast||g===r.field+'T_'+r.contrast||g===r.site
 })
}
function setBasis(b){basis=b;regplane=17;regpage()}
function regChange(g){rg=g;regfilter=g;let candidates=selectReg(rg);rid=D.reg.indexOf(candidates[0]);regpage()}
function scatter(raw,k){
 let people=U(raw.map(r=>r.id)),xy=people.map(id=>{
  let r=raw.filter(a=>a.id===id);
  return {id,x:mean(r.map(a=>a.methods.A[k])),y:mean(r.map(a=>a.methods.B[k])),field:r[0].field,index:D.reg.indexOf(r[0])}
 });
 let maximum=Math.max(5,Math.ceil(Math.max(...xy.flatMap(r=>[r.x,r.y]))/5)*5);
 let scale=v=>v*248/maximum,xx=v=>99+scale(v),yy=v=>289-scale(v);
 let marks=Array.from({length:5},(_,i)=>maximum*i/4).map(q=>`<path d="M99 ${yy(q)}H347 M${xx(q)} 41V289" stroke="#dce5eb"/><text text-anchor="end" x="90" y="${yy(q)+4}">${+q.toFixed(1)}</text><text text-anchor="middle" x="${xx(q)}" y="307">${+q.toFixed(1)}</text>`).join('');
 const color={1.5:'#008c7b',3:'#455db4',7:'#c47119'};
 return `<div class="chart-scroll"><svg viewBox="0 0 520 340" role="img" aria-label="每位受试者的 A 和 B 切面法向角误差，低于虚线表示 B 更小"><g font-family="Segoe UI, Microsoft YaHei, sans-serif" font-size="12" fill="#566c80"><path d="M99 289 L347 41 V289Z" fill="#e8f6f1"/>${marks}<path d="M99 289L347 41" stroke="#739198" stroke-dasharray="5 4" stroke-width="1.4"/>
 <text x="98" y="22" font-weight="600">B 法向夹角 (°)</text><text x="238" y="331" text-anchor="middle" font-weight="600">A 法向夹角 (°)</text>
 ${[1.5,3,7].map((f,i)=>`<circle cx="384" cy="${65+24*i}" r="5" fill="${color[f]}"/><text x="396" y="${69+24*i}">${f}T · ${xy.filter(a=>a.field===f).length} 人</text>`).join('')}
 <text x="377" y="161" fill="#12695f">绿色区内 B 更小</text><text x="377" y="192" font-size="22" font-weight="600" fill="#00796e">${xy.filter(a=>a.y<a.x).length} / ${xy.length}</text>
 ${xy.map(a=>`<circle class="pressable" onclick="pickReg(${a.index})" cx="${xx(a.x)}" cy="${yy(a.y)}" r="4.8" fill="${color[a.field]}" fill-opacity=".77" stroke="white" stroke-width=".9"><title>${a.id}　A ${fmt(a.x)}°　B ${fmt(a.y)}°</title></circle>`).join('')}</g></svg></div>`;
}
function regChecks(){
 const items=D.regdiag,di=items.sensitivity,pi=items.cnn.weighted,how=items.quality.B;
 const groups=[['primary','预设 · 5° 与 3 mm'],['bound_3deg_2mm','更严 · 3° 与 2 mm'],['bound_7deg_5mm','更宽 · 7° 与 5 mm'],['euclidean_below_10','三维合位移 <10 mm'],['euclidean_at_least_10','三维合位移 ≥10 mm'],['stable_C','C 稳定'],['flagged_C','C 需复核']];
 return `<section class="panel pad stack mod"><div class="line"><h2>改变达标条件，判断会变吗？</h2>${chip('补充分析 · 全部加权像 · AC–PC','warn')}</div>
 <p>收紧到 3° 和 2 mm 后，A 与 B 的达标率分别为 ${pct(get(di.bound_3deg_2mm,'A','pass'),true)} 和 ${pct(get(di.bound_3deg_2mm,'B','pass'),true)}，差值区间包含零。B 在预设条件下有优势，尚不能据此推断更严要求下也有优势。</p>
 <details><summary>核对阈值、位移范围和参照稳定性</summary>
 ${table(['条件','人','次','A 达标','B 达标','B − A (百分点)','差值 95% 区间'],groups.map(([k,name])=>{
   const s=di[k],v=s.delta.pass;
   return [name,s.people,s.n,pct(get(s,'A','pass'),true),pct(get(s,'B','pass'),true),plus(v.mean*100,1),ci(v,100,1)]
 }))}
 <p class="small">末四行使用预设 5° 和 3 mm。每轴位移小于 10 mm 时，合位移仍可能更大。同一人不同姿态可能分在两组，各组先按人取平均。以上补充分析固定展示 AC–PC 主测试，与顶部筛选相互独立。</p></details>
 <details><summary>神经网络之后的精配准带来多少变化？</summary>
 ${table(['阶段','达标率','完整旋转差','法向夹角','法向偏移'],[['initial','网络直接输出'],['refined','B 最终输出']].map(([k,n])=>[n,pct(pi[k].pass.mean,true),fmt(pi[k].rot_deg.mean)+'°',fmt(pi[k].angle_deg.mean)+'°',fmt(pi[k].normal_offset_mm.mean)+' mm']))}
 <p class="small">这两个值来自同一次推理的前后阶段。主测试中，B 对 ${how.review} / ${how.n} 次结果标记复核，其中 ${how.pass_review} 次仍达标。未提示复核的结果中也有 ${how.miss_no_review} 次未达标。标记不能用于自动放行。</p></details></section>`
}
function regpage(){
 const g=D.summary[rg],a=g.methods.A,b=g.methods.B,c=g.methods.C,cc=basis==='callosal'?'cc_':'';
 const cols=['angle_deg','normal_offset_mm','center_mm','corner_rms_mm','pass'].map(x=>cc+x);
 const delta=g['B-A'];
 const metric=[['rot_deg','三维旋转差','°'],['anchor_mm','图谱锚点误差','mm'],[cols[0],'切面法向夹角','°'],[cols[1],'法向偏移','mm'],[cols[2],'层组中心偏差','mm'],[cols[3],'FOV 角点偏差','mm'],[cols[4],'达标率','百分点']];
 const row=([k,n,u])=>{
   let success=k.endsWith('pass'),mult=success?100:1,d=success?1:2,e=delta[k];
   let sign=success?1:-1,valid=e.ci&&e.ci[0]*e.ci[1]>0;
   return [n+' <small>'+u+'</small>',success?pct(a[k].mean,true):fmt(a[k].mean),success?pct(b[k].mean,true):fmt(b[k].mean),`<b class="${valid?(sign*e.mean>0?'positive':'negative'):''}">${plus(e.mean*mult,d)}</b>`,ci(e,mult,d)];
 };
 const stability=D.stability;
 const row2=(k,label)=>{let z=D.summary[k];return [`<button class="link" onclick="regChange('${k}')">${label}</button>`,z.people,z.n,pct(get(z,'A',cols[4]),true),pct(get(z,'B',cols[4]),true),fmt(get(z,'A',cols[0])),fmt(get(z,'B',cols[0])),z.ref_flag]};
 page.innerHTML=`${taghead('实验 01　/　REGISTRATION','三片配准能否复现全脑规划？','A 和 B 看到完全相同的三张中心定位像。C 对每个扰动后的三维体独立配准。主分析按受试者等权，定量 T1 图单列。')}
 <section class="panel pad stack"><div class="line"><div class="control">
 ${sel('比较分组','rg',groups,rg,'regChange(this.value)')}
 ${tabs([['acpc','AC–PC'],['callosal','胼胝体前后端']],basis,'setBasis')}</div>
 <div class="badges">${chip(g.people+' 人')}${chip(g.volumes+' 份体数据')}${chip(g.n+' 次扰动')}${chip('C 需复核 '+g.ref_flag+' 次',g.ref_flag?'warn':'good')}</div></div>
 <div class="grid three">
 ${card('达标率　A → B',pair(pct(a[cols[4]].mean,true),pct(b[cols[4]].mean,true)),'法向夹角 ≤5° 且法向偏移 ≤3 mm。仅为本实验比较阈值。')}
 ${card('切面法向夹角　A → B',pair(fmt(a[cols[0]].mean)+'°',fmt(b[cols[0]].mean)+'°'),'比较两个切面的朝向。面内旋转另计入三维旋转差。')}
 ${card('FOV 角点偏差　A → B',pair(fmt(a[cols[3]].mean),fmt(b[cols[3]].mean),'mm'),'取层组包围盒 8 个对应角点的三维均方根距离。')}
 </div>
 ${rg==='T1map'?'<div class="note">这是训练未覆盖的定量图，B 只能在三种加权像中选择参考外观。此组与 7T T1w 是同一批 22 人，不加入主测试。</div>':''}
 </section>
 <div class="grid split mod">
 <section class="panel pad stack"><h2>以 C 为参照的配对比较</h2>
 ${table(['指标','A 均值','B 均值','B − A','差值 95% 区间'],metric.map(row))}
 <div class="smallnote">区间按人配对重抽样 5,000 次。误差越小越好，达标率越高越好。三维旋转差比较完整刚体变换。图谱锚点为 MNI 坐标 (0, −17, 7) mm。C 是本表的比较参照。</div></section>
 <section class="panel pad stack"><h2>每位受试者的方向误差</h2>
 ${scatter(selectReg(rg),cols[0])}
 <p class="small">一个点代表一人。悬停读数，点击点打开该受试者的定位像。</p></section></div>
 <section class="panel pad stack mod"><div class="line"><h2>用已知运动量核对 A、B、C</h2>${chip('独立于 C 的运动参照','good')}</div>
 ${table(['方法','旋转恢复误差 (°)','原点位移误差 (mm)','锚点误差 (mm)','FOV 角点偏差 (mm)','推理时间 (秒)'],ABC.map(m=>[meth(m),...['movement_deg','movement_origin_mm','movement_anchor_mm','movement_corner_rms_mm','seconds'].map(k=>fmt(get(g,m,k)))]))}
 <p class="small">同一方法分别估计零扰动和加扰后的位姿。比较两次估计间的相对运动与已知扰动。这里的 FOV 和锚点误差反映运动恢复能力，即使定位一直偏向同一方向，重复误差也可能很小。时间为本机并行运行时的单次平均耗时。</p></section>
 <div class="grid two mod">
 <section class="panel pad stack"><h2>换场强或对比度后</h2>
 ${table(['分组','人','次数','A 达标','B 达标','A 夹角 °','B 夹角 °','C 复核'],[['weighted','全部加权像'],['reference_stable','C 稳定子集'],['1.5T','1.5T'],['3T','3T'],['7T','7T'],['T1','T1w'],['T2','T2w'],['PD','PDw'],['T1map','定量 T1 图']].map(r=>row2(...r)))}
 <p class="small">点击行名可切换上方统计。7T 主测试仅含 T1w，1.5T 和 3T 含 T1w、T2w、PDw。场强和中心、序列有混杂，不能由此推断场强的因果作用。</p></section>
 <section class="panel pad stack"><h2>同一人反复规划，FOV 相差多远？</h2>
 ${bars([['repeat','主测试复位'],['paired_T2_PD','T2 与 PD'],['7T','7T 复位']].map(([k,n])=>[n,stability[k].subjects+' 人',ABC.map(m=>get(stability[k],m,'corner_rms_mm'))]),ABC,32,x=>fmt(x))}
 ${legend(rm)}<p class="small">探索性检查，单位为 mm，采用 AC–PC 层组。把同一人不同扰动的规划变回原空间，再两两比较 8 个 FOV 角点。另对 36 人检查形状和仿射矩阵完全一致的 T2 与 PD，保持扰动相同。</p>
 <div class="hint">C 在 ${D.summary.weighted.ref_flag} / 390 次主测试中触发复核。主分析保留全部，另报 C 稳定子集。复核条件包括不同初值结果相差超过 6° 或 6 mm，或已知运动恢复误差超过 5° 或 5 mm。</div></section>
 </div>${D.human?humanJump():''}${regChecks()}<div id="regviewer" class="mod"></div>`;regViewer()
}
function pickReg(i,all=false){
 rid=Number(i);regplane=17;
 if(all)regfilter=D.reg[rid].contrast==='T1map'?'T1map':'weighted';
 else if(!selectReg(regfilter).includes(D.reg[rid]))regfilter=rg;
 if(location.hash!=='#reg'){jump('reg');setTimeout(scrollReg,60)}else {regViewer();scrollReg()}
}
function scrollReg(){if($('regviewer'))window.scrollTo({top:$('regviewer').getBoundingClientRect().top+scrollY-100,behavior:'smooth'})}
function regViewer(){
 const r=D.reg[rid],cm=r.methods,cc=basis==='callosal'?'cc_':'';
 const opts=selectReg(regfilter),pos=opts.indexOf(r),ids=U(opts.map(t=>t.scan)),tr=opts.filter(t=>t.scan===r.scan);
 const optscan=ids.map(t=>{const z=opts.find(q=>q.scan===t);return [D.reg.indexOf(z),z.id+' · '+z.field+'T · '+labels[z.contrast]]});
 const sc=optscan[ids.indexOf(r.scan)][0];
 const cap=ABC.map(m=>`<label class="${m}"><i class="key"></i>${m}　${rm[m]}</label>`);
 $('regviewer').innerHTML=`<section class="panel pad stack"><div class="line"><h2>对照定位像与实际重切图</h2>${chip((pos+1)+' / '+opts.length+'　当前分组')}</div>
 <div class="control">${sel('浏览范围','rff',groups,regfilter,"regfilter=this.value;pickReg(D.reg.indexOf(selectReg(regfilter)[0]))")}
 ${sel('受试者与对比度','rslot',optscan,sc,'pickReg(this.value)','grow')}
 ${sel('姿态','rpos',tr.map(o=>[D.reg.indexOf(o),'第 '+o.trial+' 次 · '+fmt(o.move_deg,1)+'°']),rid,'pickReg(this.value)')}
 ${btn('上一例',`pickReg(${D.reg.indexOf(opts[(pos-1+opts.length)%opts.length])})`)}
 ${btn('下一例',`pickReg(${D.reg.indexOf(opts[(pos+1)%opts.length])})`)}
 </div>
 <div class="pillrow">${['B 达标、A 未达标','两者均达标','7T 大误差','定量图失败','C 需复核'].map((v,j)=>examples[j]!==-1?btn(v,`pickReg(${examples[j]},true)`,'small'):'').join('')}</div>
 <div class="line"><div><b>${r.scan}</b>　${sites[r.site]}　·　${cn[basis]}　${r.flag?chip('C 需复核','warn'):chip('C 稳定','good')}</div><span class="muted small">RAS 平移 (${vec([r.tx_mm,r.ty_mm,r.tz_mm])}) mm　·　总旋转 ${fmt(r.move_deg)}°</span></div>
 <div class="images">
 <div class="line">${regLegend(true)}<label class="legend">交线层号　<input aria-label="显示层号" type="range" min="1" max="33" step="1" value="${regplane}" oninput="regplane=+this.value;drawScout()"><span id="sliceNo">${regplane}</span> / 33 ${btn('回中心','regplane=17;regViewer()','small')}</label></div>
 <div class="grid three thumbs">${canvases().map((v,i)=>tile(v,sn[i]+'定位像')).join('')}</div>
 <div class="guide">上排为原始三片定位像。拖动层号只改变上排交线。平行或未相交时没有线条，近似重合的交线可分别勾选查看。</div>
 <div class="grid three thumbs bottom">${ABC.map((m,i)=>tile(cm[m][basis].img,cap[i],m==='C'?'全脑参照 · 第 17 层':`${fmt(cm[m][cc+'angle_deg'])}° · ${fmt(cm[m][cc+'normal_offset_mm'])} mm`)).join('')}</div>
 <div class="guide">下排为从加扰后的原始体数据模拟扫描的中心层。三种方法使用相同的 220 × 220 mm 视野和 5 mm 层厚，图像可点击放大。</div></div>
 ${table(['方法','层组中心 RAS (mm)','法向夹角','法向偏移','FOV 角点偏差','判定'],ABC.map(m=>{let t=cm[m];return [meth(m),vec(t[basis].xyz),...['angle_deg','normal_offset_mm','corner_rms_mm'].map((k,i)=>m==='C'?'—':fmt(t[cc+k])+(i===0?'°':' mm')),m==='C'?'参照':t[cc+'pass']?chip('达标','good'):chip('未达标','warn')]}))}
 <p class="small">B 选择的外观模板为 ${labels[cm.B.route]||cm.B.route}。切换浏览范围只改变此处的病例，不改变页面上方筛选的统计分组。</p></section>`;drawScout();
}


function pageStudyKey(k){return k==='HE'?'HE':k}
const labnames={UNC:'作者发布的自动分割',THA:'人工左丘脑分割',ED:'人工灰白质边界',HE:'实际采集的 T2 层组'};
const design={UNC:'10 人各有 3T 和 7T 影像。目标为双侧尾状核、壳核、丘脑、海马和左侧小脑半球。分割来自作者发布的 FreeSurfer 结果，不能视为人工金标准。',
 THA:'9 人的 7T 白质抑制 MPRAGE。按发布的人工左丘脑掩膜，分别规划冠状位和横断位。该对比度不在 B 的三类训练模板内。',
 ED:'使用原始 1.5T T2 定位，按左侧扣带回、额上回和缘上回的手工灰质及白质边界检查覆盖。这里统计边界点，不推算结构体积。',
 HE:'同一人 40 次扫描，每次以全脑 T1 生成三片定位像，对照当次实际采集的海马斜冠状 T2 层组。主结果保留真实头位，另报加扰结果。'};
function changeGroup(s){pgroup=s;studyContent()}
function decisionNote(k){
 const s=D.planSummary[k],q=D.post[k],a=q?.actions;
 const result=k==='HE'?`同一人的 40 次检查中，重选层最接近实际 T2 层组中面。但三种策略的平均夹角仍有 ${fmt(get(s,'A','actual_angle_deg'),1)}°。改变推荐层无法纠正通用冠状位与海马斜冠状处方之间的方向差。`:
 k==='UNC'?`搜索相比直接迁移平均提高 ${fmt(s['C-A'].band_rel_pct.mean)} 个百分点，按人配对的 95% 区间为 ${ci(s['C-A'].band_rel_pct)}。3T 的变化是 ${plus(D.planSummary['UNC/3T']['C-A'].band_rel_pct.mean)} 个百分点，7T 是 ${plus(D.planSummary['UNC/7T']['C-A'].band_rel_pct.mean)} 个百分点。`:
 k==='THA'?`54 次规划仅有 ${a.search_applied} 次接受局部校正。搜索和直接迁移的平均值相近，主要是因为其余 ${a.n-a.search_applied} 次结果完全相同。`:
 `本组实际纳入 ${s.people} 人。统计的是专家勾画的灰质和白质边界点。不同方向的边界密度有差异，含量不能解释为脑回体积。`;
 return `<div class="hint">${result}</div>${a?`<details><summary>搜索何时生效，原层组还能选得更好吗？</summary>
 <p>共 ${a.n} 个任务与姿态组合。${a.no_support} 次缺少足够的有效交面，${a.other_rejection} 次虽有交面但匹配未通过。余下 ${a.search_applied} 次接受校正。</p>
 ${table(['策略','5 mm 含量提高','持平','下降','已扫层中可达到的含量'],['B','C'].map(m=>[meth(m,pm),a[m].improved,a[m].same,a[m].worse,pct(get(q,m,'reachable_band_pct'))]))}
 <p class="small">计数逐次与 A 比较，重复姿态相互关联。最后一列为事后分析，按照标注在各自层组中寻找 5 mm 相对含量最高的现有层。该参考上限没有参与选层。</p></details>`:''}`
}
function detailOpen(s,t='all'){ptype=s;ptask=t;resetChoice();if(location.hash==='#review')review();else jump('review')}
function studyContent(){
 let k=pageStudyKey(pgroup),s=D.planSummary[k],q=D.planSummary[k==='HE'?'HE_stress':k+'_identity'];
 let obj=k!=='HE',subcats=Object.keys(D.planSummary).filter(v=>v.startsWith(k+'/')),methods=s.methods;
 let a=k1=>get(s,'A',k1),c=k1=>get(s,'C',k1);
 let behavior=`<div class="casefacts">
 <div><small>独立受试者 / 扫描</small><b>${s.people} 人 / ${s.scans} 份</b></div>
 <div><small>配对规划场景</small><b>${s.scenarios} 组</b></div>
 <div><small>B 改变推荐层</small><b>${pct(get(s,'B','change_layer_pct'))}</b></div>
 <div><small>C 实际采用搜索结果</small><b>${pct(c('search_apply_pct'))}</b></div>
 <div><small>C 回到原始规划</small><b>${pct(100-c('search_apply_pct'))}</b></div></div>`;
 $('studyContent').innerHTML=`<div class="line">${tabs(Object.entries(studies),pgroup,'changeGroup')}${btn('看该组病例　↗',`detailOpen('${pgroup}')`,'small')}</div>
 <div class="line start"><h3>${labnames[k]}</h3>${chip(k==='UNC'?'自动标注':k==='HE'?'同一人重复测量':'人工标注','good')}</div>
 <p>${design[k]}</p>
 ${behavior}
 ${decisionNote(k)}
 ${obj?`${table(['策略','5 mm 窗相对含量 ↑','单层相对含量 ↑','整组覆盖率 ↑','推荐层距质心 ↓','选层变化距离'],ABC.map(m=>[meth(m,pm),pct(get(s,m,'band_rel_pct')),pct(get(s,m,'slice_rel_pct')),pct(get(s,m,'coverage_pct')),fmt(get(s,m,'target_to_selected_mm'))+' mm',fmt(get(s,m,'shift_preview_mm'))+' mm']))}
 <div class="grid two"><div class="hint"><b>推荐层能看到多少目标？</b><br>以推荐层为中心，统计 5 mm 窗内的标注点数，除以同方向任意位置 5 mm 窗最多能包含的标注点数。推荐窗口受 FOV 和层组边界限制。单层指标只取实际层厚。</div>
 <div class="hint"><b>整组能覆盖多少目标？</b><br>统计所有层和实际面内 FOV 共同覆盖的标注点比例。B 不改变任何扫描几何，整组覆盖率必须和 A 相同。C 的目标搜索可以平移层组。</div></div>
 <div class="line"><h3>按目标和场强查看</h3><span class="muted small">点击目标名查看模拟切片</span></div>
 ${table(['目标或场强','A · 5 mm','B · 5 mm','C · 5 mm','B − A (百分点)','C − A (百分点)','C 采用率'],subcats.map(v=>{
 const f=v.split('/')[1],r=D.planSummary[v];
 return [titles[f]?btn(titles[f],`detailOpen('${pgroup}','${f}')`,'link'):f,...ABC.map(m=>pct(get(r,m,'band_rel_pct'))),plus(r['B-A'].band_rel_pct.mean,1),plus(r['C-A'].band_rel_pct.mean,1),pct(get(r,'C','search_apply_pct'))]
 }),'condensed')}
 <details><summary>配对差值与原始头位核对</summary>
 ${table(['主分析差值','5 mm 窗 (百分点)','按人 95% 区间','整组覆盖 (百分点)','按人 95% 区间'],['B-A','C-A','C-B'].map(t=>[t,plus(s[t].band_rel_pct.mean,1),ci(s[t].band_rel_pct,1,1),plus(s[t].coverage_pct.mean,1),ci(s[t].coverage_pct,1,1)]))}
 <p class="smallnote">主分析先按人汇总三次扰动、目标和序列，再算组均值。原始头位的 5 mm 相对含量分别为 ${ABC.map(m=>m+' '+pct(get(q,m,'band_rel_pct'))).join('，')}。样本很少时，重采样区间只作描述。</p></details>`:
 `${table(['策略','与真实层组夹角','推荐层中心距中面','层组中心距中面','落在实采范围的层中心','加扰后推荐层偏移'],ABC.map(m=>[meth(m,pm),fmt(get(s,m,'actual_angle_deg'))+'°',fmt(get(s,m,'actual_mid_offset_mm'))+' mm',fmt(get(s,m,'actual_stack_offset_mm'))+' mm',pct(get(s,m,'layers_in_actual_pct')),fmt(get(q,m,'actual_mid_offset_mm'))+' mm']))}
 <div class="hint">T2 层厚为 2 mm。39 次为 41 层，第 2 次为 40 层，逐次按图像文件头计算中面。推荐层中心距中面取沿实采法线的绝对投影。实采中面没有被标注为观察海马的最佳层。</div>
 <p class="small">实际扫描按海马长轴设斜冠状位，当前规划器使用通用冠状位规则。同次 T1 与 T2 之间可能出现头动。这里检查扫描几何，40 次记录只代表一位参与者。</p>`}
 <p class="small">搜索方法只读取原始三片。至少一侧局部匹配通过检查才算采用。缺乏交面或相似度不足时保留原规划，回退病例仍进入分母。</p>`;
}
function planningRepeat(){
 const q=D.reposition,main=q.UNC.methods,delta=main['C-A'].symmetric_offset_mm;
 const order=[['UNC','配对 T1'],['THA','白质抑制'],['ED','人工脑回边界'],['HE','海马实采对应 T1']];
 const make=(key,name)=>{
   const g=q[key];
   return [name,g.people,g.pairs,...['corner_rms_mm','symmetric_offset_mm'].map(x=>ABC.map(m=>fmt(get(g,m,x))).join(' / ')),pct(get(g,'C','same_index_pct'))]
 };
 const cols=['定位来源','人数','对数','角点差 A / B / C（mm）','推荐层间距 A / B / C（mm）','C 层号相同'];
 return `<section class="panel pad stack mod"><div class="line"><h2>只改变头位，推荐层会移动多少？</h2>${chip('同一体数据 · 事后分析')}</div>
 <p>同一人的同一份影像，固定指令，把三次扰动产生的计划两两配对。撤销各次已知运动，再比较 8 个 FOV 角点与推荐层中心的法向间距。单位为毫米，值越小越一致。</p>
 ${table(cols,order.map(([k,n])=>make(k,n)))}
 <div class="hint">在配对 T1 组的 300 对中，相比直接迁移，搜索后推荐层间距增加 ${fmt(delta.mean)} mm，按人配对 95% 区间 ${ci(delta)} mm。层号相同也可能因上游配准偏差落到不同的解剖位置。</div>
 <details><summary>核对两次搜索是否都被采用</summary>
 ${table(['配对 T1 中搜索状态',...cols.slice(1)],['neither','one','both'].map((v,i)=>make('UNC/'+v,['两次均未采用','仅一次采用','两次均采用'][i])))}
 <p class="smallnote">先按人平均。两次均未采用时 C 回退到 A。仅一次通过时，两个计划还可能使用不同的选层规则。这些分组按预测行为形成，不能推断搜索的独立因果效应。</p></details>
 <details><summary>按目标展开 11 项结果</summary>${table(['任务',...cols.slice(1)],Object.keys(q).filter(k=>k.startsWith('target/')).map(k=>make(k,titles[k.slice(7)])))}
 <p class="smallnote">海马实采对应组来自同一人的 40 次 T1，每次内部比较 3 对模拟摆位。不能将 120 对当作独立受试者。各组对应的参考类型不同，没有合并排名。</p></details></section>`
}
function planpage(){
 const s=D.planSummary,p=s.paper,duo=D.consistency.moved;
 const figures=Object.entries(D.panels).filter(([k,z])=>z.used);
 const totals=Object.keys(studies).map(k=>[studies[k],s[k].people+' 人',ABC.map(m=>get(s[k],m,'search_apply_pct'))]);
 page.innerHTML=`${taghead('实验 02　/　PLANNING','同一头位，怎样选中合适的切片？','固定三片预训练配准 B。每种策略接收相同的目标、侧别、方位与层厚。论文图、真实 T2 层组和分割均留到评分时使用。')}
 <section class="panel pad steps">
 <div class="step">${tag('A')}<div><h3>直接迁移图谱</h3><p>按配准变换转移层组和预设推荐层。</p></div></div>
 <div class="step">${tag('B')}<div><h3>在原层组内重选层</h3><p>比较各层的图谱目标截面积。双侧目标同时考虑左右可见性。层组不移动。</p></div></div>
 <div class="step">${tag('C')}<div><h3>利用原三片搜索目标</h3><p>检查个体图像是否支持局部校正。证据不足时保留 A，不追加定位像。</p></div></div></section>
 <div class="grid two mod">
 <section class="panel pad stack"><div class="line"><h2>与论文图的距离</h2>${chip(p.people+' 人 · '+p.panels+' 个切面','good')}</div>
 ${table(['策略','目标处距离 ↓','方向差 ↓','参考点进入 5 mm 窗 ↑'],ABC.map(m=>[meth(m,pm),fmt(get(p,m,'paper_rms_mm'))+' mm',fmt(get(p,m,'paper_angle_deg'))+'°',pct(get(p,m,'paper_5mm_pct'))]),'condensed')}
 <p class="small">把参考切面附近的目标标注点投影到该面，计算它们到推荐层的均方根距离。每人内部先按面板平均，避免一张图对应三个目标时重复计权。</p>
 <div class="line">${btn('打开论文切片对照',"detailOpen('paper')",'dark')}${chip('示例对照 · 不作显著性检验','warn')}</div></section>
 <section class="panel pad stack"><div class="line"><h2>原三片搜索实际生效多少次？</h2></div>
 ${bars(totals.map(r=>[r[0],r[1],[r[2][2]]]),['C'],100,q=>pct(q))}
 <div class="hint">三种策略的切面方向由共同的上游配准与方位规则决定。重选层和局部平移均不改变方向，因此角度相同。更有区分力的是位置、目标可见性和覆盖率。</div></section></div>
 <section class="panel pad stack mod"><div class="line"><h2>论文中的层面，是否已经扫到了？</h2>${chip('事后核查 · 用到参考答案','warn')}</div>
 <p>在这 ${p.panels} 个匹配面板中，A、B、C 的完整层组都覆盖了全部参考点。若用已知论文切面在 A 的原层组中逐层查找，最接近的一层平均相差 ${fmt(get(D.post.paper,'A','reachable_rms_mm'))} mm。A 实际推荐层相差 ${fmt(get(p,'A','paper_rms_mm'))} mm。这批示例的主要改进空间在推荐层选择。</p>
 <details><summary>对照推荐层和事后最近层</summary>
 ${table(['策略','推荐层偏差','事后最近层偏差','可缩小的距离','整组参考点覆盖'],ABC.map(m=>[meth(m,pm),...['paper_rms_mm','reachable_rms_mm','selection_excess_mm'].map(k=>fmt(get(D.post.paper,m,k))+' mm'),pct(get(D.post.paper,m,'paper_fov_pct'))]))}
 <p class="small">事后最近层只在模型给出的有限层组内搜索，层厚、层数和方向均保持原值。只用于分析偏差来源，不能当作模型实际成绩。</p></details></section>
 <section class="panel pad stack mod study-body"><div class="line"><h2>按参考类型分开比较</h2><span class="small muted">不同标注口径不合并排名</span></div>
 <div id="studyContent" class="stack"></div></section>
 <section class="panel pad stack mod"><div class="line"><h2>同一人换到另一台扫描仪，FOV 还一致吗？</h2>${chip('3T 与 7T · 10 人 · 150 对','good')}</div>
 <p>对同一受试者、相同目标和相同模拟头动配对，先还原头动，再用作者的仿射矩阵将 3T 规划映到 7T 空间。下表按人汇总，每人 5 个目标、3 种扰动。差值越小，重复规划的位置越一致。</p>
 ${table(['策略','FOV 角点差','层组中心差','方向差','推荐层中心差','推荐层法向间距'],ABC.map(m=>[meth(m,pm),...['corner_rms_mm','center_mm','angle_deg','selected_center_mm','symmetric_offset_mm'].map(k=>fmt(get(duo,m,k))+(k==='angle_deg'?'°':' mm'))]))}
 <div class="hint">相对直接迁移，搜索让 5 mm 窗内的目标相对含量平均增加 ${fmt(s.UNC['C-A'].band_rel_pct.mean)} 个百分点，但 FOV 角点差增加 ${fmt(duo['C-A'].corner_rms_mm.mean)} mm，95% 区间 ${ci(duo['C-A'].corner_rms_mm)} mm。目标可见性和跨场强一致性需要分开判断。</div>
 <details><summary>分目标核对推荐层法向间距</summary>
 ${table(['目标','A (mm)','B (mm)','C (mm)','C − A (mm)'],Object.keys(D.consistency).filter(k=>titles[k]).map(k=>[titles[k],...ABC.map(m=>fmt(get(D.consistency[k],m,'symmetric_offset_mm'))),plus(D.consistency[k]['C-A'].symmetric_offset_mm.mean)]))}
 <p class="small">探索性结果。法向间距为中心差在两个切面法线上的绝对投影均值。作者变换包含尺度变化，比较还受到配准和采集协议差异的影响。重复性高不保证定位准确。</p></details></section>
 ${planningRepeat()}
 <section class="panel pad stack mod"><div class="line"><h2>每个论文面板对应哪一层？</h2>${chip('层号从 0 起算')}</div>
 ${table(['来源','受试者与视图','目标','原网格层号','匹配相关','A 距离','B 距离','C 距离'],figures.map(([k,y])=>{
  const v=s['paper/'+k];
  return [btn(title(k)+' · '+y.figure,`openPanel('${k}')`,'link'),y.scan+' · '+panelTitle[k],y.tasks.map(t=>titles[t]).join('、'),y.index,fmt(y.ncc,3),...ABC.map(m=>fmt(get(v,m,'paper_rms_mm'))+' mm')]
 }),'condensed')}
 <p class="small">匹配分数为屏蔽文字、框线后的灰度相关估计。Chen 的 3T 面板层号来自作者已对齐图，再用作者矩阵还原为原始 3T 坐标。Mikhael 的第 5 位受试者由论文明确给出，层号来自差分影像反查。图示切面并不等同临床最优处方。</p>
 <p class="note">Saranathan 图 1b 的横断图最高相关为 ${fmt(D.panels.wm_ax.ncc,3)}，与下一人的差仅 ${fmt(D.panels.wm_ax.gap,3)}，无法可靠定位，未计入论文对照。其左丘脑横断位任务仍用独立人工分割评估。</p></section>`;
 studyContent()
}
function availableStudy(){
 return [['paper','论文对应切片'],...Object.entries(studies)]
}
function caseList(){
 return D.casebook.filter(a=>(ptype==='paper'?a.paper_panel:a.study===ptype)&&(ptask==='all'||ptask===a.task))
}
function resetChoice(){
 const v=caseList(),desired=ptype==='HE'?0:2,choice=v.find(a=>a.trial===desired)||v[0];
 pi=D.casebook.indexOf(choice)
}
function chooseStudy(k){ptype=k;ptask='all';resetChoice();review()}
function changeTask(k){ptask=k;resetChoice();review()}
function openPanel(k){
 const o=D.casebook.find(a=>a.paper_panel===k&&a.trial===2);ptype='paper';ptask='all';pi=D.casebook.indexOf(o);jump('review')
}
function moveCase(dir){
 const v=caseList(),i=v.indexOf(D.casebook[pi]),a=v[(i+v.length+dir)%v.length];
 pi=D.casebook.indexOf(a);review()
}
function selectPlan(i){pi=Number(i);review()}
function toggleMask(val){
 overlay=val;page.classList.toggle('overoff',!val);
 if($('maskcheck'))$('maskcheck').checked=val
}
function miniFact(title,data){return `<div><small>${title}</small><b>${data}</b></div>`}
function searchText(z){
 const flags={insufficient_intersection:'与原三片的有效交面不足',low_similarity:'匹配相似度偏低',outside_search:'校正超出搜索范围',low_local_contrast:'局部对比不足',scale_at_boundary:'尺度接近搜索边界',optimization_failed:'优化未收敛',unstable_match:'局部匹配不稳定',uncertain:'证据不足'};
 flags.insufficient_gain='匹配改善幅度不足';
 const why=z.search_flags?.split('|').map(t=>flags[t]||t).join('、')||'';
 if(z.search_apply_pct===100)return `C 采纳了 ${z.accepted_parts} 个目标分区的局部匹配，层组中心移动 ${fmt(z.shift_stack_mm)} mm。${why?'另有分区被保留，原因是'+why+'。':''}`;
 return `C 回退到 A。${why||'局部校正证据不足'}。`
}
function review(){
 const all=D.casebook;
 if(!caseList().includes(all[pi]))resetChoice();
 const list=caseList(),x=all[pi],j=list.indexOf(x),series=list.filter(a=>a.task===x.task&&a.scan===x.scan);
 const tasks=U(all.filter(a=>ptype==='paper'?a.paper_panel:a.study===ptype).map(a=>a.task));
 const opts=U(list.map(a=>a.scan+'|'+a.task)).map(k=>{
   const a=list.find(t=>t.scan+'|'+t.task===k);
   const c=list.find(t=>t.scan===a.scan&&t.task===a.task&&t.trial===x.trial)||a;
   return [all.indexOf(c),a.scan+' · '+titles[a.task]+(a.paper_panel?' · '+panelTitle[a.paper_panel]:'')]
 });
 const trialNames=['原始头位','轻度旋转','中度旋转','较大旋转'];
 const head=`${taghead('CASE REVIEW　/　逐例看图','从三张定位像到最终切片','选择同一病例下的不同策略。论文图和实际扫描图用于核对。所有模拟图都由原始体数据在预测空间重新采样，可点击放大。')}
 <section class="panel pad stack"><div class="line">${tabs(availableStudy(),ptype,'chooseStudy')}${chip((j+1)+' / '+list.length+' 组')}</div>
 <div class="control">${sel('影像目标','ptask',[['all','全部目标'],...tasks.map(k=>[k,titles[k]])],ptask,'changeTask(this.value)')}
 ${sel('病例与参考','pidx',opts,pi,'selectPlan(this.value)','grow')}
 ${sel('头位','pose',series.map(t=>[all.indexOf(t),trialNames[t.trial]+' · '+fmt(t.move_deg,1)+'°']),pi,'selectPlan(this.value)')}
 ${btn('上一组','moveCase(-1)')}${btn('下一组','moveCase(1)')}</div></section>`;
 if(x.error){page.innerHTML=head+`<section class="panel pad mod">本次计算未完成。${esc(x.error)}</section>`;return}
 const m=x.methods,cmd=D.commands[x.task],pp=x.paper_panel,ref=D.panels[pp],real=x.study==='HE';
 let pair='';
 if(ref){
  pair=`<div class="grid two panel pad mod">
   <div class="paper-strip">${tile(ref.paper,'论文原图裁块')+tile(ref.matched,'源影像匹配层')}</div>
   <div class="stack"><div class="line"><h2>${title(pp)}　${ref.figure}</h2>${doi(ref.doi,'阅读论文')}</div>
   <p>${panelTitle[pp]}，原网格第 ${ref.index} 层（从 0 起算）。${pp==='ed_sa'?'论文明确标出第 5 位受试者。按差分图的体素位置映回原始 T2。':pp.startsWith('a3')?'来源为论文 3T 对齐图。切面经作者提供的矩阵还原至原始 3T 空间。':'受试者和层号均由已公开的原始影像反查。'}</p>
   <div class="casefacts">${miniFact('当前图像相关',fmt(ref.ncc,3))}${miniFact(pp==='ed_sa'?'同人相隔 ≥5 mm 的候选':'其他受试者最高相关',fmt(ref.next,3))}</div>
   <p class="small">论文图与源影像的显示窗不同。下方用相同的目标视野比较，展示方向可能随图像坐标约定改变。${ref.tasks.length>1?'本面板同时标出三个目标，按同一面板计权。':''}</p>
   <label class="small">源影像显示亮度　<input type="range" min="0.7" max="2.5" step="0.1" value="1" aria-label="源影像显示亮度" oninput="document.querySelector('.paper-strip .tile:last-child img').style.filter='brightness('+this.value+')';this.nextElementSibling.value=Number(this.value).toFixed(1)+'×'"> <output>1.0×</output></label></div></div>`
 }else if(real){
  const z=D.actual[x.scan];pair=`<div class="panel pad mod grid aside">
   <div class="stack"><h2>同一次检查中的真实海马 T2</h2>
   <p>OpenNeuro 28andHe，${x.scan}。右图来自实际采集的斜冠状 T2，展示第 ${z.index_1} / ${z.count} 层。${z.count%2?'该层恰在层组中面。':'指标取两层之间的精确中面，图中展示相邻的一层。'}</p>
   <p>实际层组与目标局部规划的范围不同。下方四图统一用原始 T1 重切，便于隔离对比度差异。真实 T2 不进入配准或选层。</p>
   ${doi('10.18112/openneuro.ds005115.v1.2.0','查看原始扫描说明')}</div>${tile(z.img,'实际 T2 扫描 · 中心附近')}</div>`
 }
 const images=ABC.map(n=>{
  const a=m[n],img=x.frames[a.frame],detail=pp?`距论文切面 ${fmt(a.paper_rms_mm)} mm`:real?`距实采中面 ${fmt(a.actual_mid_offset_mm)} mm`:`5 mm 相对含量 ${pct(a.band_rel_pct)}`;
  return tile(img.img,`<span class="${n}"><i class="key"></i>${n}　${pm[n]}</span>`,`第 ${a.preview} / ${a.count} 层　·　${detail}`,real?'':img.mask)
 });
 if(x.ref)images.unshift(tile(x.ref.img,real?'实采中面 · T1 重切':'论文切面 · 同视野重切','按参考平面摆放，沿用 A 的面内范围',x.ref.mask));
 const rows=ABC.map(n=>{
    const t=m[n];let a=[meth(n,pm),t.preview+' / '+t.count,fmt(t.shift_stack_mm)+' mm'];
    if(pp)a.push(fmt(t.paper_rms_mm)+' mm',fmt(t.paper_angle_deg)+'°');
    if(!real)a.push(pct(t.band_rel_pct),pct(t.coverage_pct));
    else a.push(fmt(t.actual_angle_deg)+'°',fmt(t.actual_mid_offset_mm)+' mm',fmt(t.actual_stack_offset_mm)+' mm',pct(t.layers_in_actual_pct));
    return a
 });
 page.innerHTML=head+`<section class="panel pad mod stack"><div class="line"><h2>${cmd.text}</h2>
 <div class="badges">${chip(x.field+'T · '+labels[x.contrast])}${chip(cn[cmd.basis])}${chip(x.scan)}</div></div>
 <p>输入为原点三片定位像，RAS 平移 (${vec([x.move_R_mm,x.move_A_mm,x.move_S_mm])}) mm，总旋转 ${fmt(x.move_deg)}°。B 的对比度分支为 ${labels[x.route]||x.route}。</p>
 <details class="followup"><summary>查看原始三片定位像</summary><div class="images minirow"><div class="grid three thumbs">${D.scouts[x.scan][x.trial].map((img,i)=>tile(img,sn[i])).join('')}</div></div></details></section>
 ${pair}
 <section class="panel pad mod stack"><div class="line"><h2>${real?'模拟 T1 与实采层面':'策略输出的推荐层'}</h2>${real?'':`<label class="legend"><input type="checkbox" id="maskcheck" onchange="toggleMask(this.checked)" ${overlay?'checked':''}>显示参考标注</label>`}</div>
 <div class="images"><div class="grid ${images.length===4?'four':'three'}">${images.join('')}</div><div class="guide">${real?'实际中面和预测层均从同一份 T1 重建。':'黄色为'+labnames[x.study]+'与当前层相交的位置，未相交时没有色块。'} FOV 为 ${m.A.fov_u_mm} × ${m.A.fov_v_mm} mm，层厚 ${m.A.thickness_mm} mm。</div></div>
 ${table(['策略','推荐层 / 总层数','较 A 平移',...(pp?['目标处距离','方向差']:[]),...(real?['实采夹角','推荐层距中面','层组中心距中面','范围内层中心']:['5 mm 相对含量','整组覆盖率'])],rows)}
 <div class="hint">B ${m.A.preview===m.B.preview?'保留原推荐层。':'由第 '+m.A.preview+' 层改选为第 '+m.B.preview+' 层。'}${searchText(m.C)}${m.A.reg_flags?' 本例的上游配准带有需复核标记。':''}</div>
 ${x.nearest?`<details id="nearest"><summary>事后核对　A 的层组内哪一层最接近论文图？</summary>
 <p class="small">下面第三张图由已经扫描的层中事后选出，使用了论文答案。其他层的评分和推荐结果不变。</p>
 <div class="images"><div class="grid three">${tile(x.ref.img,'参考切面','论文匹配层',x.ref.mask)}
 ${tile(x.frames[m.A.frame].img,'A · 模型推荐第 '+m.A.preview+' 层',fmt(m.A.paper_rms_mm)+' mm',x.frames[m.A.frame].mask)}
 ${tile(x.nearest.img,'事后最近的第 '+m.A.best_available_paper_layer+' 层',fmt(m.A.reachable_rms_mm)+' mm',x.nearest.mask)}</div></div></details>`:''}
 <details><summary>展开推荐层在原始 RAS 空间的坐标</summary>
 ${table(['策略','中心 RAS (mm)','法向向量 RAS'],ABC.map(n=>[meth(n,pm),vec(['R','A','S'].map(k=>m[n]['native_selected_'+k])),['R','A','S'].map(k=>fmt(m[n]['native_normal_'+k],4)).join('，')]))}
 <p class="smallnote">已用已知扰动的逆变换还原坐标。此处用于核对，并未把真实扰动输入规划模型。</p></details></section>`;
 toggleMask(overlay)
}


function sources(){
 const a=D.fit.train,b=D.fit.valid,z=D.checks,n=D.audit.subjects_per_study.ED;
 const trainNames={SNSX:'SNSX · 7T',UCLA:'UCLA CNP · 3T',HH:'Hammersmith · 3T',Guys:'Guy’s · 1.5T',IOP:'IOP · 1.5T'};
 const refs=[
 ['IXI','三中心病例，配对 T1 / T2 / PD',ext('https://brain-development.org/ixi-dataset/','IXI 官网'),'CC BY-SA 3.0'],
 ['SNSX','7T，人工 AFIDs 训练监督',doi('10.18112/openneuro.ds004470.v1.0.1','ds004470'),'CC0'],
 ['UCLA CNP','训练和验证用 T1',doi('10.18112/openneuro.ds000030.v1.0.0','ds000030'),'CC0'],
 ['Leipzig','7T T1w 与定量 T1 图',doi('10.18112/openneuro.ds001168.v1.0.1','ds001168'),'CC0'],
 ['Chen 等','图 1a · 3T / 7T，自动分割',doi('10.1038/s41597-023-02400-y','论文')+'　'+doi('10.6084/m9.figshare.23706033.v2','影像'),'CC0'],
 ['Saranathan 等','图 1a · 7T 左丘脑，人工掩膜',doi('10.1038/s41597-021-01062-y','论文')+'　'+doi('10.5281/zenodo.5044472','影像'),'CC BY 4.0'],
 ['Mikhael 等','图 5a · 1.5T 脑回，人工边界',doi('10.1038/sdata.2019.1','论文')+'　'+doi('10.7488/ds/2239','影像'),'CC BY 4.0'],
 ['28andHe','3T 真实海马斜冠状 T2',doi('10.18112/openneuro.ds005115.v1.2.0','ds005115'),'CC0'],
 ['TemplateFlow','图谱基准与坐标系',ext('https://github.com/templateflow/tpl-MNI152NLin6Asym','MNI152NLin6Asym'),'MNI 许可']];
 const files=[['registration/trials.csv','配准逐次结果'],['registration/metrics.csv','配准分组统计'],['registration/packets.csv','定位像清单'],['registration/repeatability.csv','FOV 重复性'],['registration/paired_T2_PD.csv','T2 与 PD 一致性'],['planning/cohort.csv','规划人群清单'],['planning/trials.csv','规划全部结果'],['planning/paper.csv','文献对照'],['planning/acquired.csv','真实扫描对照'],['planning/metrics.csv','规划分组统计'],['diagnostics/locked_stacks.csv','事后最近层核查'],['development/volumes.csv','训练与验证清单'],['development/reproduction.json','重训复核']];
 files.push(['diagnostics/individuals.csv','逐人均值'],['diagnostics/registration.json','达标阈值核查'],['diagnostics/paired_plans.csv','配对 FOV 和选层'],['../manifests/availability_audit.json','可用性清单']);
 files.push(['paper_planes/display_audit.json','源切面显示核验'],['../rescore.py','独立复算脚本']);
 files.push(['repeat_plan/pairs.csv','固定影像重复摆位'],['repeat_plan/summary.json','重复摆位统计'],['../repeat_plan.py','重复摆位复算']);
 if(D.extra){
   refs.push(['Leiden','11 人 64 mT 与 3T 配对',doi('10.5281/zenodo.15862148','Zenodo v3'),'MIT']);
   files.push(['crossfield/trials.csv','跨场强逐次结果'],['crossfield/metrics.csv','跨场强分组统计'],['crossfield/paired.csv','跨场强配对差值'])
   files.push(['crossfield/support.csv','跨场强原点与采样范围'],['diagnostics/field_B_stages.csv','B 初始与精配准对照'],['integrity.json','独立性与复算核验'])
 }
 if(D.human){
   refs.push(['SNSX 和 LHSCPD','历史核查 · 人工 AFIDs',doi('10.18112/openneuro.ds004471.v1.0.1','ds004471')+'　'+doi('10.1038/s41597-023-02330-9','标志说明'),'CC0 · 标志按 CC BY 4.0 署名']);
   files.push(['manual/trials.csv','人工标志逐次核查'],['manual/metrics.csv','人工标志分组核查'],['../recheck_manual.py','人工标志独立复算'])
 }
 page.innerHTML=`${taghead('PROVENANCE　/　可复核性','数据来源、训练与公平比较','影像、模型和评估均在本机处理。这个页面内嵌了图像与分数，可离线使用。下方相对路径链接需要保留原项目目录。')}
 <div class="grid four"><div class="card"><h3>训练</h3><div class="stat">${num(a.participants,'人')}</div><p>${a.images} 份体数据 · ${a.n.toLocaleString('en-US')} 组三片</p></div>
 ${card('验证',num(b.participants,'人'),b.images+' 份体数据 · '+b.n+' 组三片')}
 ${card('配准测试',num(z.reg_people,'人'),'152 份体数据 · '+z.reg_packets+' 组三片，含零扰动')}
 ${card('规划测试',num(D.audit.people,'人'),D.audit.scans+' 份定位源 · '+z.plan_packets+' 组三片，含零扰动')}</div>
 <section class="panel pad mod stack"><h2>下载与复算</h2>
 <div class="linksrow"><a href="scout-lab/abc_eval/release/01-registration-test.zip" download>01　配准独立测试包</a><a href="scout-lab/abc_eval/release/02-planning-test.zip" download>02　规划独立测试包</a><a href="scout-lab/abc_eval/release/03-trained-model.zip" download>03　预训练模型与单例运行程序</a><a href="scout-lab/abc_eval/release/04-training-set.zip" download>04　训练与验证集</a></div>
 <div class="linksrow">${D.extra?'<a href="scout-lab/abc_eval/release/05-cross-field-test.zip" download>05　跨场强补充测试包</a>':''}${D.human?'<a href="scout-lab/abc_eval/release/06-retrospective-afids.zip" download>06　人工标志回顾性核查</a>':''}<a href="scout-lab/abc_eval/output/pdf/Atlas-MRI-evaluation.pdf">图文摘要 · PDF</a><a href="scout-lab/abc_eval/README.md">实验说明</a></div>
 <div class="linksrow"><a href="scout-lab/abc_eval/results/comparison_zh.csv" download>↓　中文指标总表</a>${files.map(([url,name])=>`<a href="scout-lab/abc_eval/results/${url}" download>↓　${name}</a>`).join('')}</div>
 <p class="small">独立性检查覆盖受试者标识、原始文件 SHA-256 及项目已有名单。同一个人的不同对比度、不同日期和不同姿态始终留在同一组。跨机构的匿名数据无法靠文件指纹排除一人使用不同化名的可能。</p>
 ${n<10?`<p class="note">Edinburgh 原定 10 人，完整的原始图与人工边界可用 ${n} 人。其余病例没有进入正式分母，详情见可用性清单。</p>`:''}
 </section>
 <div class="grid two mod"><section class="panel pad stack"><h2>训练资料</h2>
 ${table(['来源','人数','T1w','T2w','PDw'],D.training.map(x=>[trainNames[x.site],x.people,x.t1,x.t2,x.pd]).concat([['合计',92,92,56,56]]))}
 <p class="small">12 个 SNSX 病例使用人工 AFIDs。其他 T1 的训练位姿来自全脑配准。配对 T2 和 PD 经双向互信息对齐至对应 T1。标签还包含已知的模拟头动。模型没有用到独立测试者的图像、分割或论文面板。</p></section>
 <section class="panel pad stack"><h2>重训后的配准 B</h2>
 <p>三平面卷积网络输出 6 个位姿参数和 3 类图像外观概率。随后在训练集生成的外观模板上，结合局部和整体归一化相关进行刚性精配准。</p>
 <dl><dt>训练轮次</dt><dd>36，按验证集选第 ${D.cnn.valid.epoch} 轮</dd><dt>训练扰动</dt><dd>每份 36 个姿态，每轴位移 &lt;10 mm，总旋转 &lt;10°</dd>
 <dt>验证选择</dt><dd>A 比较两种相似性度量，B 比较三种初始位姿约束强度</dd>
 <dt>独立重训复核</dt><dd>空目录解压训练集，重新训练 ${D.cnn.config.epochs} 轮。验证集选中第 ${D.retrained.replicate.epoch} 轮，导出张量最大绝对差为 ${D.retrained.max_abs}。</dd>
 <dt>验证集初始误差</dt><dd>${fmt(D.cnn.valid.center)} mm，旋转向量差 ${fmt(D.cnn.valid.rotvec)}°</dd>
 <dt>推理输入</dt><dd>三张图和像素到扫描空间的坐标矩阵。无需在线 API。</dd></dl></section></div>
 <section class="panel pad mod stack"><h2>实验如何运行</h2>
 <div class="grid three"><div class="textblock"><h3>① 构造定位像</h3><p class="small">在原始 NIfTI 的 RAS+ 物理空间绕 (0, 0, 0) 旋转。三个平移分量各自均匀采样，合成长度可能超过 10 mm。旋转轴方向随机，三个角度区间各取一次。保留额外的零扰动姿态。</p></div>
 <div class="textblock"><h3>② 只交付三片</h3><p class="small">横断、冠状、矢状位均经过扫描原点。161 × 161 像素，面内 1.5 mm，层厚 5 mm。每层沿法线取 7 点平均，平滑并加噪。图像对比继承源序列，不能替代真实 GRE 物理仿真。</p></div>
 <div class="textblock"><h3>③ 锁定后评分</h3><p class="small">先锁定方法、受试者、指令和参考，再保存预测。全脑 C 在每个姿态的固定 1.5 mm 网格上独立执行多初值 Mattes 互信息刚性配准。规划评分前核对文件摘要及受试者隔离。</p></div></div>
 <div class="hint">A 的自由度与 B 相同，采用固定 MNI 图谱、平滑互信息与整体相关性。B 的神经网络、外观模板和相似性函数同时有变化，比较的是整套方法，无法把全部差异归因于网络本身。</div>
 <details><summary>模型和测试清单摘要</summary>
 <dl>${[['B 模型',D.cnn.portable],['配准锁定',D.registrationID],['配准输出',D.registrationSeal],['规划锁定',D.planningID],['规划输出',D.planningSeal]].map(([k,v])=>`<dt>${k}</dt><dd class="mono">${v}</dd>`).join('')}</dl></details></section>
 <section class="panel pad mod stack"><h2>数据与论文</h2>${table(['来源','用途','原始链接','影像许可'],refs)}
 <p class="small">论文插图分别出自 Chen 等（2023）图 1、Saranathan 等（2021）图 1、Mikhael 等（2019）图 5，均按 ${ext('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')} 展示。已按面板裁切和缩放。对应切片为独立检索和重建结果。IXI 相关衍生影像遵循 ${ext('https://creativecommons.org/licenses/by-sa/3.0/','CC BY-SA 3.0')}，来源为 IXI 项目 EPSRC GR/S21533/02。</p></section>`
}

function render(){
 page.classList.remove('overoff');
 let current=location.hash.substring(1)||'home';
 if(!['home','reg','plan','review','field','manual','data'].includes(current)||(current==='field'&&!D.extra)||(current==='manual'&&!D.human))current='home';
 if(!D.casebook&&['plan','review','data'].includes(current))current='home';
 const tab=current==='manual'?'reg':current;
 document.querySelectorAll('nav button').forEach(b=>{b.classList.toggle('on',b.dataset.page===tab);b.setAttribute('aria-current',b.dataset.page===tab?'page':'false')});
 switch(current){case 'home':home();break;case 'reg':regpage();break;case 'plan':planpage();break;case 'review':review();break;case 'field':fieldpage();break;case 'manual':manualpage();break;case 'data':sources();break}
 window.scrollTo({top:0,behavior:'instant'})
}
if(D.extra)document.querySelector('nav [data-page=field]').hidden=false;
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>jump(b.dataset.page)));
window.addEventListener('hashchange',render);
render();
