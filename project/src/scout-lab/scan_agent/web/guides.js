"use strict";
globalThis.GuidePanel=function(api,semantic){
  const {$,text,action,toast}=ScanControls,{node}=ScanScenes,G=MRIPlanner;
  const select=$("guide-mode"),dialog=$("guides"),query=$("guide-query"),filter=$("guide-filter");
  const labels={fixed:"固定规则",model:"检索 + 模型",locked:"指令与目标约束",only:"唯一候选",
                local:"本地检索",tie:"保留原方案",empty:"未匹配协议"};
  let data,loading;
  function load(){
    if(!loading)loading=fetch("/protocols.json").then(async res=>{
      if(!res.ok)throw Error();
      const body=await res.json();
      if(!Array.isArray(body.protocols)||!body.sources)throw Error();
      data=body;
      return body;
    }).catch(()=>{loading=null;throw Error("本机定位知识库未能加载。请检查文件，或切换到原始规划。")});
    return loading;
  }
  function refresh(){
    const label={base:"沿用原始切面和默认定位基线。",fixed:"按目标和关键词选基线，保留你指定的切面。",
      retrieve:semantic.enabled?"本机检索，多个候选时可再调用一次模型。":"按本地检索结果选基线，全程离线。"};
    text("guide-help",label[select.value]);
    try{sessionStorage.setItem("atlas-guide-mode",select.value)}catch{}
  }
  try{
    const last=sessionStorage.getItem("atlas-guide-mode");
    if(["fixed","base","retrieve"].includes(last))select.value=last;
  }catch{}
  select.onchange=refresh;refresh();
  function find(id){return data?.protocols.find(c=>c.id===id)}
  function sources(c){
    const list=node("div","guide-refs");
    for(const ref of c.refs){
      const s=data.sources[ref.source];
      const a=node("a","",s.title+" · "+ref.location+" ↗");
      const url=new URL(s.url);
      if(url.protocol!=="https:")continue;
      if(ref.page)url.hash="page="+ref.page;
      a.href=url.href;a.target="_blank";a.rel="noopener noreferrer";a.title=s.version+" · 在新标签页打开原始资料";
      list.append(a);
    }
    return list;
  }
  function render(){
    const phrase=query.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const match=c=>{
      if(filter.value!=="all"&&((filter.value==="plan")!==(c.basis!=="none")))return false;
      const fields=[c.id,c.title,c.tags,c.when,c.guide,c.coverage,c.limit,c.plane,
                    ...c.refs.map(r=>data.sources[r.source].title)].join(" ").toLowerCase();
      return phrase.every(t=>fields.includes(t));
    };
    const items=data.protocols.filter(match),host=$("guide-items");
    host.replaceChildren();
    const n=data.protocols.filter(c=>c.basis!=="none").length;
    text("guide-version","版本 "+data.version+"　·　"+n+" 条可用于规划　·　"+(data.protocols.length-n)+" 条仅作参考");
    text("guide-count",items.length?"显示 "+items.length+" 条":"没有匹配的条目，请调整关键词或筛选条件。");
    for(const c of items){
      const note=c.basis==="none",row=node("details","guide-row"),header=node("summary");
      row.dataset.code=c.id;
      header.append(node("span","guide-name",c.title),node("small",note?"guide-tag is-note":"guide-tag",note?"仅参考":"可规划"));
      const body=node("div","guide-detail");
      for(const [name,field] of [["用途","when"],["定位","guide"],["覆盖","coverage"],["限制","limit"]]){
        const line=node("div");line.append(node("b","",name),node("span","",c[field]));body.append(line);
      }
      body.append(sources(c));
      row.append(header,body);host.append(row);
      row.open=items.length===1;
    }
    host.scrollTop=0;
  }
  async function open(value=""){
    try{
      await load();
      query.value=find(value)?.title||value;filter.value="all";render();
      if(!dialog.open)dialog.showModal();
      query.focus();query.select();
    }catch(e){toast(e.message)}
  }
  action("guide-open",()=>open());
  query.oninput=filter.onchange=render;
  function browse(value,label){
    const button=node("button","guide-browse",label);
    button.type="button";button.onclick=()=>open(value);return button;
  }
  function suggest(host,phrase){
    if(select.value==="base")return;
    let topic;
    if(/MRV|静脉造影|静脉血管|静脉窦|venography/i.test(phrase))topic=/TOF|飞跃|飞行时间/i.test(phrase)?"tof_mrv":/相位对比|\bPC\b/i.test(phrase)?"pc_mrv":"MRV";
    else if(/脑桥小脑角|桥小脑角|cerebellopontine/i.test(phrase))topic="cpa";
    else if(/垂体|鞍区|pituitary|sellar/i.test(phrase))topic="sella";
    else if(/MRA|脑动脉/i.test(phrase))topic="arterial_tof";
    if(topic)host.append(browse(topic,"查阅相关指南 · 仅参考"));
  }
  async function resolve(parsed){
    const d=ProtocolPlan.request(parsed,select.value);
    const db=await load();
    const result=await api("protocol/resolve",d);
    return ProtocolPlan.apply(parsed,result,db);
  }
  function trace(parsed,spec,plane){
    const p=ProtocolPlan.info(parsed,spec),old=ScanIntent.trace(parsed,spec,plane);
    if(!p?.applied||!p.changed)return old;
    return {source:"protocol",title:(p.lockedPlane?"指定切面":"协议推荐")+" · "+G.planeLabel[plane],
            detail:"定位基线由"+G.basisNames[p.initialBasis]+"调整为"+G.basisNames[p.basis]+"。"};
  }
  function extra(parsed,spec){
    const list=[];
    if(spec.basis==="acpc"||spec.basis==="callosal"){
      if(/联影|United Imaging|\bUIH\b/i.test(parsed.text))list.push("uih_axial");
    }
    if(spec.key==="hippocampus"&&spec.basis==="midline")list.push("hip_sag");
    return list;
  }

  function explain(host,parsed,spec){
    const p=ProtocolPlan.info(parsed,spec);
    if(!p)return;
    const c=find(p.id),box=node("details","guide-evidence");
    const status=p.applied?labels[p.via]:!c?"未采用候选协议":"手动调整";
    const title=node("summary","",status+" · "+(p.applied?p.title:c?"原规划依据":"沿用初始基线"));
    box.append(title);
    if(c&&p.target===p.actualTarget){
      if(!p.applied)box.append(node("p","guide-warning","目标或基线已手动更改。以下为原推荐依据。"));
      box.append(node("p","",c.guide),node("p","",c.limit),sources(c));
      box.append(browse(c.id,"查看适用条件与覆盖范围"));
    }else box.append(node("p","",p.target!==p.actualTarget?"目标已更改，原定位依据不再适用。":"没有采用新的定位基线。"));
    if(p.applied)for(const k of extra(parsed,spec)){
      const note=find(k);
      box.append(node("p","",note.guide+" "+note.limit),browse(k,"核对 "+note.title));
    }
    if(p.candidates.length&&p.target===p.actualTarget){
      const names=p.candidates.map(x=>find(x.id)?.title).filter(Boolean);
      box.append(node("p","guide-meta","候选　"+names.join("、")));
    }
    if(p.decision){
      const {model,latencyMs,usage}=p.decision;
      box.append(node("p","guide-meta",["协议选择",model,Number.isFinite(latencyMs)?(latencyMs/1000).toFixed(1)+" s":"",
        usage?.input_tokens?"输入 "+usage.input_tokens+" / 输出 "+usage.output_tokens+" tokens":""].filter(Boolean).join(" · ")));
    }
    host.append(box);
  }
  function review(host,parsed,spec){
    const p=ProtocolPlan.info(parsed,spec);
    if(p?.applied)host.append(browse(p.id,p.title+" · 查依据"));
  }
  function exportRecord(parsed,spec){
    const p=ProtocolPlan.info(parsed,spec);
    if(!p)return {mode:"base",actualBasis:spec.basis};
    const refs=p.refs.map(ref=>({...data.sources[ref.source],...ref}));
    const notes=p.applied?extra(parsed,spec).map(k=>({id:k,title:find(k).title,refs:find(k).refs})):[];
    return {...p,refs,notes,simulationOnly:true};
  }
  return {refresh,suggest,resolve,trace,explain,review,exportRecord,get mode(){return select.value}};
};
