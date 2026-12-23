"use strict";
const $=id=>document.getElementById(id),d=JSON.parse($('data').textContent);
const pn={axial:'轴位',sagittal:'矢状位',coronal:'冠状位'},fmt=(x,n=2)=>x==null?'—':Number(x).toFixed(n);
const row=(id)=>d.summary.find(x=>x.id===id),intent=id=>d.semantics.find(x=>x.id===id);
const bit=(x,y)=>`<span class="tag ${y||''}">${x}</span>`;
const srcLink=(txt,url)=>`<a target="_blank" rel="noopener noreferrer" href="${url}">${txt} ↗</a>`;
const state={arm:'EN',s:'CH',ref:null,tr:1};
const txt=(id,s)=>$(id).textContent=s;
const apiName={whole:"全脑",suggest:"候选结构",unsupported:"超出支持范围",clarify:"需要澄清",measurement:"测量请求"};
const stageName={preflight:"本地预检停止",interpret:"语义解析停止",atlas:"图谱规划停止"};
const flags={large_refinement:"精配准修正幅度大",optimizer_stopped:"优化停止",low_similarity:"图像相似度低",initialization_disagreement:"初始位姿不一致"};
const planeTag=s=>s.completed_stacks?(s.orientation_match?'方向有对应':'方向不同'):'未出图';
const psource=r=>r.source==='UN3'?'3 T':r.source==='UN7'?'7 T':'';
function press(el,on){el.setAttribute('aria-pressed',on?'true':'false')}
function changeStudy(k){state.s=k;state.tr=1;state.ref=null;render()}
function changeArm(k){state.arm=k;state.ref=null;state.tr=1;render()}
$('en').onclick=()=>changeArm('EN');$('zh').onclick=()=>changeArm('ZH');
$('window').onchange=()=>{state.ref=$('window').value;render()};
$('pose').onchange=()=>{state.tr=+$('pose').value;render()};
function selectStudy(k){
  changeStudy(k);$('studies').scrollIntoView({block:"start",behavior:"instant"})
}
function header(){
  const en=state.arm==='EN',t=d.totals[state.arm];
  press($('en'),en);press($('zh'),!en);
  txt('armNote',en?'主测试 · 每篇输入一句英文原文':'补充测试 · 限定为结构观察，单独计分');
  const stats=[[t.completed+'/6','全程出图'],[t.matched+'/6','方向有对应'],[t.single_match+'/3','单一参考方向命中'],[t.review+'/'+t.stacks,'触发复核的层组']];
  $('stats').innerHTML=stats.map(x=>`<div class="stat"><strong>${x[0]}</strong><span>${x[1]}</span></div>`).join('')+
  `<p>方向有对应只要求命中一个可核对方位。角度、层位与画面覆盖还要分别看。</p>`;
  const nav=$('studies');nav.replaceChildren();
  for(const [i,c]of d.studies.entries()){
    const s=row(c.key+'-'+state.arm);const b=document.createElement('button');b.dataset.key=c.key;
    b.innerHTML=`<b>0${i+1}　${c.area}</b><span>${c.name.split(" ")[0]} · ${planeTag(s)}</span>`;
    b.onclick=()=>changeStudy(c.key);press(b,c.key===state.s);nav.append(b)
  }
  txt('summaryName',en?'英文原句 · 主测试':'中文结构问题 · 补充测试');
  const cols=['研究','可核对方向','GUI 最终动作','法向夹角','中心偏移','复核','整窗达标'];
  let rows=d.studies.map(c=>{
    const k=c.key+'-'+state.arm,s=row(k),i=intent(k);
    return [`<button data-jump="${c.key}">${c.name}</button>`,s.ref_views.map(a=>pn[a]).join('、'),
     s.output?i.name+' · '+pn[i.plane]:stageName[i.stage],s.angle==null?'—':fmt(s.angle)+'°',s.offset==null?'—':fmt(s.offset)+' mm',
     s.output?s.review+'/'+s.completed_stacks:'—',s.output?s.strict_window+'/'+s.compared:'—']
  });
  $('ledger').innerHTML=table(cols,rows);
  for (const b of $('ledger').querySelectorAll('button'))b.onclick=()=>selectStudy(b.dataset.jump)
}
function table(cols,a){return `<table><thead><tr>${cols.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${a.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table>`}
const statusToZH={CH:"海马",TH:"丘脑",ED:"皮层脑回",TU:"基底节与丘脑",UN:"全脑",NF:"脑掩膜"};
function picture(r){
  const [x,y,a,b]=r.bbox;
  return `<svg viewBox="0 0 ${a-x} ${b-y}" role="img" aria-label="${r.caption} ${pn[r.plane]}"><svg width="${a-x}" height="${b-y}" overflow="hidden"><use x="-${x}" y="-${y}" href="#src-${r.study}"/></svg></svg>`
}
function writeChoice(s,i,panels){
  const menu=$('window');menu.replaceChildren();
  for(const c of panels){
    const option=document.createElement('option');option.value=c.key;
    option.textContent=c.caption+' · '+pn[c.plane];menu.append(option)
  }
  if(!panels.find(x=>x.key===state.ref))state.ref=(panels.find(x=>x.plane===i.plane)||panels[0]).key;
  menu.value=state.ref;
  $('pose').value=String(state.tr);$('pose').disabled=!s.output;
  $('movectl').style.display=s.output?'':'none'
}
let current=0,buf=null,filmHash=null;
async function frames(k){
  if(k===filmHash&&buf)return buf;
  const pkt=atob($('film-'+k).textContent.trim()),b=new Uint8Array(pkt.length);
  for(let i=0;i<b.length;i++)b[i]=pkt.charCodeAt(i);
  const ds=new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'));
  const raw=new Uint8Array(await new Response(ds).arrayBuffer());
  buf=raw;filmHash=k;return raw
}
function showLayer(image,a,k){
  const n=a.w*a.h,st=(k-1)*n;
  const cv=$('slice');cv.width=a.w;cv.height=a.h;
  const ctx=cv.getContext('2d'),dest=ctx.createImageData(a.w,a.h);
  for(let j=0;j<n;j++){const u=image[st+j];dest.data.set([u,u,u,255],j*4)}
  ctx.putImageData(dest,0,0);
  txt('layerText',k+' / '+a.n+' 层');
  txt('planName',k===a.preview?'自动推荐层':'手动浏览层');
  $('layer').value=k;$('minus').disabled=k<=1;$('plus').disabled=k>=a.n;
  $('reset').disabled=k===a.preview;
  $('reset').textContent=k===a.preview?'当前为推荐层':'返回推荐层 '+a.preview;
}
async function motionPanel(a,seq){
  $('sim').innerHTML=`<img src="${a.previewPNG}" alt="自动模拟采集的原始推荐层"><span class="layer" id="layerText">${a.preview} / ${a.n} 层</span>`;
  $('film').innerHTML='<p class="small muted">正在读取本地层组…</p>';
  try{
    const arr=await frames(a.film);
    if(seq!==current)return;
    if(arr.length!==a.w*a.h*a.n)throw Error("film size");
    $('sim').querySelector('img').replaceWith(Object.assign(document.createElement("canvas"),{id:"slice"}));
    $('slice').setAttribute("aria-label","虚拟扫描层");
    $('film').innerHTML=`<div class="controls"><button id="minus" aria-label="上一层">−</button><input type="range" id="layer" min="1" max="${a.n}" value="${a.preview}" aria-label="浏览已采集切片"><button id="plus" aria-label="下一层">+</button><button id="reset">推荐层</button></div>`;
    const move=k=>showLayer(arr,a,k);
    $('layer').oninput=()=>move(+$('layer').value);$('minus').onclick=()=>move(+$('layer').value-1);
    $('plus').onclick=()=>move(+$('layer').value+1);$('reset').onclick=()=>move(a.preview);
    move(a.preview)
  }catch(err){
    if(seq!==current)return;
    $('film').innerHTML='<div class="small">推荐层已显示。请用新版 Chrome 或 Edge 浏览完整层组。</div>'
  }
}
function detail(s,t,i,a){
  const tags=[bit(t.same_plane?"方向相同":"方向不同",t.same_plane?"":"warn"),
    bit(t.strict?"中心达标":"中心未达标",t.strict?"":"neutral"),bit(t.strict_window?"整窗达标":"整窗未达标",t.strict_window?"":"neutral")];
  const ms=[[fmt(t.angle_deg)+'°','法向夹角'],[t.same_plane?fmt(t.offset_mm)+' mm':'不比较','图窗中心到推荐面'],
     [fmt(t.window_in_stack_pct,1)+'%','图窗落入层组'],[fmt(t.footprint_pct,1)+'%','图窗投影在视野内']];
  let line=t.same_plane?
    '图窗中心距最近已采集层 '+fmt(t.nearest_offset_mm)+' mm（第 '+t.nearest_layer+' 层）。该层只用于事后分析。':
    '两个方向不同。即使两平面在某处相交，中心距离很小也不能代表切面一致。';
  if(t.NCC!=null)line+=' 参考窗灰度相关系数为 '+fmt(t.NCC,3)+'。';
  if(t.ncc_state==='different_contrast')line+=' 两种图像对比度不同，不计算灰度相关。';
  if(t.ncc_state==='insufficient_overlap')line+=' 有效重叠不足 60%，不计算整窗灰度相关。';
  return `<h3>自动推荐层与所选原图</h3><div class="tags">${tags.join('')}</div>
  <div class="mgrid">${ms.map(x=>'<div><small>'+x[1]+'</small><strong>'+x[0]+'</strong></div>').join('')}</div>
  <p class="why">${line}</p><p class="small muted">切换模拟摆位和原图会更新数字。手动翻层时，评分仍锁定在第 ${t.preview} 层。</p>`;
}
function drawScouts(v,j,t){
 const pair=d.cross[t.run+'/'+t.window][j];
 function line(seg,col,dash){
   if(!seg)return "";
   const [x,y,x1,y1]=seg;
   const pos=`x1="${x}" y1="${y}" x2="${x1}" y2="${y1}"${dash?' stroke-dasharray="5 2.8"':''}`;
   return `<line ${pos} stroke="#07131d" stroke-opacity="0.73" stroke-width="2.4"/><line ${pos} stroke="${col}" stroke-width="1.36"/>`
 }
 return `<svg class="local" viewBox="0 0 161 161" role="img" aria-label="定位像及切面交线"><image href="${v}" width="161" height="161"/>${line(pair[1],"#38f3d4",false)}${line(pair[0],"#ffc560",true)}</svg>`
}
$('lines').onchange=()=>$('scoutBox').classList.toggle('nolines',!$('lines').checked);
function render(){
  const seq=++current;header();
  const c=d.studies.find(x=>x.key===state.s),id=c.key+'-'+state.arm,en=state.arm==='EN',s=row(id),i=intent(id);
  const pp=d.panels.filter(r=>r.study===c.key);
  writeChoice(s,i,pp);const r=pp.find(z=>z.key===state.ref);
  const t=d.scores.find(z=>z.id===id&&z.window===r.key&&z.trial===state.tr);
  txt('title',c.area);txt('src',c.name+'　·　'+c.fig);
  $('links').innerHTML=srcLink('原论文',c.url)+srcLink('原图',c.paper)+srcLink('数据',c.data);
  txt('quote',en?c.excerpt:c.prompt);$('quote').lang=en?'en':'zh';
  txt('locator',en?c.heading+' · 第 '+c.para+' 段 · '+(c.excerpt.includes('…')?'此处节选，实际输入完整句子':'原文输入'):'中文结构观察问题，未指定切面');
  txt('refName',r.caption+' · '+pn[r.plane]);$('original').innerHTML=picture(r);
  txt('paperNote',r.type+'　/　'+(r.recovered_index!=null?'来源索引 '+r.recovered_index+'（从 0 起）':'按世界坐标反查')+'　/　图源匹配相关 '+fmt(r.retrieval_ncc,3)+'。该值仅确认图源。');
  const send=i.provider?('Sol 建议　'+(i.api_plane&&i.api_plane!=='none'?pn[i.api_plane]+' · ':'')+(i.api_targets?i.api_targets.split(',').map(q=>d.names[q]||q).join('、'):apiName[i.api_decision])):'未发送模型请求';
  const a=d.media[t.run];
  $('trace').innerHTML=`<div class="small muted">${send}</div><b>${a?'最终规划　'+i.name+' · '+pn[i.plane]:stageName[i.stage]}</b><p>${i.reason}</p>`;
  txt('planName','自动推荐层');
  $('scoutDetails').hidden=!a;
  $('scoutDetails').open=!!a;
  $('modeTag').innerHTML=bit(a?(a.review?'已出图，配准提示复核':'已出图，无复核标记'):'未生成切片',a&&!a.review?'':'warn');
  if(!a){
    txt('stackName','未启动扫描');$('sim').innerHTML=`<div class="empty"><strong>${stageName[i.stage]}</strong>没有生成模拟扫描图</div>`;
    $('film').innerHTML='';$('scoutBox').replaceChildren();
    txt('outNote','原句与补充问题各自计分，不用另一组的图补缺。');
    $('geometry').innerHTML=`<h3>没有可比较的切面</h3><p class="why">${d.stops[id]}</p><p class="small muted">保留在 6 篇输入的分母里。角度、距离和图像相关均留空。</p>`;
  }else{
    txt('stackName',pn[i.plane]+' · '+a.mm+' mm / 层');
    motionPanel(a,seq);
    txt('outNote',d.src[t.volume]+'　/　视野 '+a.fov.join(' × ')+' mm　/　推荐第 '+a.preview+' 层');
    $('geometry').innerHTML=detail(s,t,i,a);
    $('scoutBox').innerHTML=`<div class="scout">${a.scouts.map((v,j)=>'<figure>'+drawScouts(v,j,t)+'<figcaption>'+['轴位','冠状位','矢状位'][j]+' · 通过原点</figcaption></figure>').join('')}
    <div class="info">旋转 ${fmt(a.angle)}°，平移 RAS [${a.shift.map(v=>fmt(v,1)).join(', ')}] mm<br>配准 B · ${a.search==='whole'?'全脑层组直接迁移':a.search==='refined'?'C 启用局部调整':'C 未采用局部调整，保留图谱迁移'}<br>推荐层中心 RAS [${a.center.map(v=>fmt(v,1)).join(', ')}] mm<br>${a.flags.length?'建议复核　'+a.flags.map(u=>flags[u]||u).join('、'):'无配准提示'}</div></div>`;
  }
  $('conclusion').innerHTML=`<p><b>本例解读</b>${d.comment[id]}</p><p class="muted">${c.note}</p>`;
  const detailRows=d.scores.filter(x=>x.id===id&&(s.output||x.trial===1)).map(x=>{
    const f=pp.find(q=>q.key===x.window);
    const same=s.output&&x.same_plane;
    return [`<button data-origin="${x.window}" data-trial="${x.trial}">${f.caption} · ${pn[f.plane]}</button>`,s.output?x.trial:'—',s.output?fmt(x.angle_deg)+'°':'—',same?fmt(x.offset_mm):'—',same?fmt(x.recommended_RMS_mm):'—',
     s.output?fmt(x.window_in_stack_pct,1)+'%':'—',s.output?(x.strict?'是':'否'):'—',s.output?(x.strict_window?'是':'否'):'—']
  });
  $('percase').innerHTML=table(['图窗','摆位','夹角','中心偏移 (mm)','整窗 RMS (mm)','层组覆盖图窗','中心达标','整窗达标'],detailRows);
  for(const b of $('percase').querySelectorAll('button'))b.onclick=()=>{state.ref=b.dataset.origin;state.tr=+b.dataset.trial;render();$('case').scrollIntoView({block:'start'})}
  txt('summaryName',en?'英文原句 · 主测试':'中文结构问题 · 补充测试');
}
render();
