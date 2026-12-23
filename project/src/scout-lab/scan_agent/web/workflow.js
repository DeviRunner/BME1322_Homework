"use strict";
// Current desktop workflow. ui.js is the immutable pre-guides source used by old experiment seals.
(()=>{
  const {$,text,message,action,status,icon,toast,params,steps,layerControl,feedback,dialogs,editor}=ScanControls;
  const {node,atlasViewer,scoutViewer,filmViewer}=ScanScenes;
  const A=Anatomy,G=MRIPlanner,L=ScanIntent,I=IndirectPlanning;
  const key=document.querySelector('meta[name="atlas-local-key"]').content;
  const S={page:"home",step:1,gen:0,id:null,packet:null,final:null,parsed:null,plan:null,pixels:null,spec:null,p:null};
  let atlasPromise=null,volume=null,planner=null,timer=0,frameID=0;
  const board=document.querySelector(".result-board");
  const navA=layerControl("a",schedule),navS=layerControl("s",schedule),navR=layerControl("r",schedule,pause);
  const drawAtlas=atlasViewer(["a-main","a-ref1","a-ref2"].map($),i=>navA.move(i));
  const drawScouts=scoutViewer($("s-tiles"),i=>navS.move(i));
  const drawFilm=filmViewer($("output-view"),$("main-image"),$("film"),i=>navR.move(i));
  const edit=editor(submit,preview);
  dialogs();
  const semantic=SemanticMode(api,()=>{
    edit.stopPreview();
    guides.refresh();
    if(!$("request").readOnly){feedback("");preview(null)}
  });
  const guides=GuidePanel(api,semantic);
  $("guide-mode").addEventListener("change",()=>{
    edit.stopPreview();feedback("");preview(null);
  });
  function schedule(){
    if(frameID)return;
    frameID=requestAnimationFrame(()=>{
      frameID=0;
      if(S.page==="atlas"&&S.p)drawAtlas(S.p,volume,navA.index,$("roi").checked,$("tracks").checked,$("marks").checked);
      if(S.page==="individual")drawScouts(S.packet,S.final,navS.index,$("show-plan").checked);
      if(S.page==="results"&&S.pixels)drawFilm(S.pixels,S.final.stack,navR.index,+$("brightness").value,+$("contrast").value);
    });
  }
  const observer=new ResizeObserver(schedule);
  for(const id of ["atlas-tiles","s-tiles","output-view","film"])observer.observe($(id));
  window.addEventListener("resize",schedule);
  function page(id,step){
    const changed=S.page!==id;
    S.page=id;S.step=step;
    for(const el of document.querySelectorAll(".page"))el.hidden=el.id!==id;
    if(id!=="results"){pause();expand(false)}
    steps(step);
    if(changed){
      window.scrollTo(0,0);
      const heading=$(id).querySelector("h1");
      heading.tabIndex=-1;heading.focus({preventScroll:true});
    }
    schedule();
  }
  const later=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  function progress(title,detail,percent,step){
    text("work-title",title);text("work-desc",detail);$("work-progress").style.width=percent+"%";page("working",step);
  }
  function loadAtlas(){
    if(!atlasPromise)atlasPromise=(async()=>{
      if(!globalThis.ATLAS_DATA)await new Promise((resolve,reject)=>{
        const script=document.createElement("script");script.src="/atlas/atlas-data.js";script.async=true;
        script.onload=resolve;script.onerror=()=>{script.remove();reject(Error("无法载入本地图谱，请检查项目文件。"))};
        document.head.append(script);
      });
      if(!window.DecompressionStream)throw Error("请使用支持本地图谱解压的新版 Chrome 或 Edge 浏览器。");
      const data=await AtlasVolume.load(globalThis.ATLAS_DATA);
      planner=new G(data);volume=data;
    })().catch(e=>{atlasPromise=null;throw e});
    return atlasPromise;
  }
  async function api(name,data={},binary=false){
    let response;
    try{
      response=await fetch("/api/"+name,{method:"POST",headers:{"Content-Type":"application/json","X-Atlas-App":key},
        body:JSON.stringify(data),cache:"no-store",keepalive:name==="end"});
    }catch{throw Error("本地连接已断开。请重新运行“启动MRI助手”并打开新页面。")}
    if(!response.ok){
      const error=Error((await response.json().catch(()=>({}))).error||"操作未完成，请重试。");
      error.code=response.status;throw error;
    }
    return binary?response.arrayBuffer():response.json();
  }
  const drop=id=>{if(id)api("end",{id}).catch(()=>{})};
  const pulse=setInterval(()=>api("pulse").catch(()=>{}),60000);
  window.addEventListener("pagehide",e=>{
    edit.release();pause();
    if(!e.persisted){S.gen++;drop(S.id);clearInterval(pulse)}
  });
  function reset(){
    S.gen++;drop(S.id);
    Object.assign(S,{id:null,packet:null,final:null,parsed:null,plan:null,pixels:null,spec:null,p:null});
    $("reset-dialog").close();page("home",1);edit.fill("");edit.prefer(null);
    for(const id of ["roi","tracks","marks","show-plan"])$(id).checked=true;
    message("toast","");resetWindow();drawScouts(null,null,0,false);
    $("main-image").width=0;$("film").replaceChildren();
  }
  action("new",()=>{
    if(!S.parsed&&!S.id&&S.page==="home"&&!$("request").value.trim())reset();
    else $("reset-dialog").showModal();
  });
  action("reset-yes",reset);
  function goHome(){
    S.gen++;page("home",1);feedback("");$("request").focus();
  }
  action("edit",goHome);
  function clearVisit(){
    drop(S.id);S.id=S.packet=S.final=S.pixels=null;
  }
  function needsInput(err,voice=false){
    const prompt=err.message||"操作未完成，请重试。";
    feedback(voice&&!err.choices?"请核对语音转写。"+prompt:prompt);
    guides.suggest($("feedback"),$("request").value);
    if(!err.choices?.length)return;
    const options=node("div","reference-options");
    options.setAttribute("role","group");options.setAttribute("aria-label","选择待确认的结构规划");
    for(const choice of err.choices){
      const btn=node("button","",choice.label);
      btn.append(icon("right"));btn.title="预览"+choice.command;
      btn.onclick=()=>submit(false,choice);options.append(btn);
    }
    $("feedback").append(options);
  }
  // Local text readback only. Never allocate a visit or submit a scan on input.
  function preview(heard){
    if(S.page!=="home"||$("request").readOnly||!$("request").value.trim())return;
    let intent;
    try{intent=L.interpret($("request").value,null,edit.preferred)}
    catch(err){
      if(semantic.enabled){
        try{
          L.prepareOnline($("request").value);
          feedback("提交后由 "+semantic.model+" 识别目标并推荐切面。",true);
          return;
        }catch{}
      }
      if(heard||err.choices||edit.preferred)needsInput(err,!!heard);
      return;
    }
    const {spec:s,study}=intent;
    if(!G.projected(s.basis))edit.showPlane(G.family(s.basis));
    const ref=A.byKey.get(s.key)?.source==="reference";
    const label=study?.title||L.regionName(s.key,s.side)+(ref?"参考":"");
    const direction=ref?"正中矢状位":G.projected(s.basis)?G.basisNames[s.basis]:G.planeLabel[G.family(s.basis)];
    const scope=s.scope==="target"?"局部":s.key?"全脑覆盖":"";
    const pending=semantic.enabled&&!intent.pinned&&!ref;
    const details=[pending?"待模型选面":direction,scope,s.thickness+" mm"].filter(Boolean).join(" · ");
    feedback("",true);
    const bar=node("div","intent-preview");
    if(semantic.enabled||guides.mode!=="base")bar.append(node("span","","本地预览"));
    bar.append(icon("focus"),node("strong","",label),node("span","",details));
    const mount=$("feedback");mount.hidden=false;mount.append(bar);
    if(guides.mode!=="base"&&!ref&&!G.projected(s.basis)&&!intent.pinned)
      mount.append(node("div","preview-note","提交后根据观察目的确定定位基线。"));
    if(edit.preferred&&!intent.view.selected&&G.family(s.basis)!==edit.preferred)
      mount.append(node("div","preview-note","优先使用指令中的"+direction+"。"));
    if(heard?.needsReview)mount.append(node("div","attention","转写可能不完整，请核对脑区和侧别。"));
    if(I.get(s.key))mount.append(node("div","preview-note","间接定位 · 参照"+I.get(s.key).anchorNames.join("和")+"估计观察窗，无目标分割。"));
    else if(study?.kind==="reference")mount.append(node("div","preview-note","仅作解剖参考，静态 T1 无法测量引流。"));
    else if(intent.topic)mount.append(node("div","preview-note","根据“"+intent.topic+"”建议，可在图谱页修改。"));
  }
  function failure(err,g,restore){
    if(g!==S.gen)return;
    if(err.code===410)clearVisit();
    const msg=err.message||"操作未完成，请重试。";
    if(restore==="home"){goHome();needsInput(err)}
    else if(restore==="atlas"||err.code===410){atlasPage();toast(msg)}
    else if(restore==="review"&&S.final){review();toast(msg)}
    else{localizerPage("retry");toast(msg)}
  }
  action("cancel",()=>{
    S.gen++;
    if(S.returnTo==="review"&&S.final)review();else goHome();
  });

  // Template creation, refinement and export are shared by the two paths.
  function choose(spec){
    if(!S.spec||spec.key!==S.spec.key||spec.side!==S.spec.side)I.select(volume,spec);
    let p,plan;
    try{
      ({p,plan}=ProtocolPlan.make(planner,spec,S.parsed));
    }catch(e){
      if(S.spec)I.select(volume,S.spec);
      throw e;
    }
    S.p=p;S.plan=plan;S.spec={...spec};S.final=S.pixels=null;
    document.querySelector(".scan-animation img").src="/"+p.plane+".webp";
    navA.set(p.count,p.home);schedule();
  }
  const activeStudy=()=>S.parsed?.spec.key===S.spec?.key?S.parsed?.study:null;
  const subject=()=>S.spec.key==="sss"&&activeStudy()?.title?activeStudy().title:S.plan.target?.name||"全脑";
  const summary=p=>[["视野 (mm)",p.fov.join(" × ")],["层厚",p.thickness+" mm"],["层数",p.count+" 层"]];
  function hint(){
    const {topic,candidates,spec,hint:initial}=S.parsed;
    if(S.p.indirect)return S.p.indirect.relation;
    if(activeStudy()?.hint)return activeStudy().hint;
    if(candidates.includes(S.spec.key)&&candidates.length>1){
      if(!topic)return `以${subject()}为主目标规划一组切片。可在解剖目标中切换。`;
      if(spec.key!==S.spec.key)return `已选择“${topic}”的备选脑区${subject()}。本次只模拟结构成像。`;
    }
    if(spec.key===S.spec.key)return initial;
    return A.byKey.get(S.spec.key)?.source==="reference"?"此结构按解剖中线定位，图谱中没有独立分割。":"";
  }
  function explain(id,description){
    message(id,description);
    const study=activeStudy();
    if(S.p.indirect){
      const title=node("strong","study-label","间接定位 · "+S.p.indirect.name);
      title.prepend(icon("focus"));$(id).prepend(title);
      const note=node("div","estimate-key",id==="rationale"?"色块是参照结构，蓝色虚线是估计窗。":"估计位置仅供观察，未分割目标。");
      $(id).append(note);$(id).hidden=false;
    }
    const trace=guides.trace(S.parsed,S.spec,S.p.plane);
    const plan=id==="rationale"?S.plan:S.final.stack;
    const ras=plan.slices[plan.preview-1].centerRAS;
    const layer=(id==="rationale"?"图谱推荐层 ":"扫描推荐层 ")+plan.preview+"/"+plan.count;
    const position=node("div","view-coordinate",layer+" · RAS ("+ras.map(v=>v.toFixed(1)).join(", ")+") mm");
    position.title="推荐层中心坐标，依次为右、前、上方向。";
    $(id).append(position);
    if(trace.detail)$(id).prepend(node("span","view-info",trace.detail));
    $(id).prepend(node("span","view-choice",trace.title));
    guides.explain($(id),S.parsed,S.spec);
    $(id).hidden=false;
    if(S.parsed.model){
      const view=S.parsed.view,ms=view.latencyMs;
      const disclosure=node("details","api-trace");
      const source=node("summary","study-label","OpenAI · "+S.parsed.model+(ms!=null?" · "+(ms/1000).toFixed(1)+" s":""));
      source.title="展开查看本次模型返回的目标、切面和用量";
      source.prepend(icon("spark"));
      const targets=view.targets.map(k=>A.byKey.get(k)?.name).filter(Boolean).join("、");
      const modelTarget=targets||(view.decision==="whole"?"全脑":"未指定");
      const modelSide={left:"左侧",right:"右侧",both:"双侧"}[view.proposedSide];
      const decision=[modelTarget,modelSide,G.planeLabel[view.proposed]||"未指定切面"].filter(Boolean);
      disclosure.append(source,node("div","","模型返回　"+decision.join(" · ")));
      const usage=view.usage;
      if(Number.isInteger(usage.input_tokens)&&Number.isInteger(usage.output_tokens)){
        disclosure.append(node("div","","用量　输入 "+usage.input_tokens+" / 输出 "+usage.output_tokens+" tokens"));
      }
      disclosure.append(node("div","","切片坐标由本机计算，未上传影像。"));
      $(id).prepend(disclosure);
    }
    if(study?.kind==="reference"&&description){
      const title=node("strong","study-label",study.label);
      title.prepend(icon("focus"));$(id).prepend(title);
    }
  }
  function listTargets({topic,candidates}){
    const select=$("structure"),first=candidates.length>1?candidates:[];
    select.replaceChildren();
    function group(title,regions){
      if(!regions.length)return;
      const section=node("optgroup");section.label=title;
      for(const r of regions)section.append(new Option(r.name,r.key));
      select.append(section);
    }
    group(topic?topic+" · 建议脑区":"当前提到的脑区",first.map(k=>A.byKey.get(k)).filter(Boolean));
    select.append(new Option("全脑",""));
    for(const [src,title] of Object.entries(A.sources))
      group(title,A.regions.filter(r=>r.source===src&&!first.includes(r.key)));
  }
  for(let mm=1;mm<=10;mm++)$("thickness").add(new Option(mm+" mm",mm));
  for(const mm of [0,4,8,12,16,20,24,28,32,36,40])$("margin").add(new Option(mm+" mm",mm));
  function syncAtlas(){
    const p=S.p,s=S.spec,r=A.byKey.get(s.key),isRef=r?.source==="reference";
    $("atlas").classList.toggle("reference-plan",isRef);
    $("atlas").classList.toggle("indirect-plan",!!p.indirect);
    $("structure").value=s.key||"";$("side").value=s.side;$("side").disabled=!r?.paired;
    for(const opt of $("side").options)opt.hidden=!!r?.paired===(opt.value==="none");
    $("side").selectedOptions[0].textContent=r?.paired?A.sideNames?.[s.side]||({both:"双侧",left:"左侧",right:"右侧"})[s.side]:isRef||p.indirect?"中线":"整体";
    for(const b of $("directions").children){
      b.setAttribute("aria-pressed",String(b.dataset.dir===p.plane));b.disabled=isRef&&b.dataset.dir!=="sagittal";
    }
    const options=Object.entries(G.basisNames).filter(([k])=>{
      if(!G.projected(k))return G.family(k)===p.plane;
      return p.roi?.axis?.theta!=null&&G.frameFor(k,p.roi).plane===p.plane;
    });
    $("basis").replaceChildren(...options.map(([k,t])=>new Option(t,k)));
    $("basis").value=s.basis;$("basis").disabled=options.length===1;
    for(const b of $("scope").children){
      b.setAttribute("aria-pressed",String(b.dataset.scope===s.scope));
      b.disabled=b.dataset.scope==="target"&&!p.roi&&!p.indirect;
      if(b.dataset.scope==="target")b.textContent=p.indirect?"估计窗":"目标区";
    }
    $("thickness").value=s.thickness;$("margin").value=s.margin;$("margin").disabled=p.scope==="whole";
    $("target-toggle").hidden=!p.roi&&!p.indirect;
    text("roi-label",p.indirect?"参照与估计窗":"目标区");
    params("atlas-summary",summary(S.plan));
    explain("rationale",hint());text("request-copy",S.parsed.text);
    schedule();
  }
  function atlasPage(){
    page("atlas",2);syncAtlas();
  }
  function change(patch){
    try{choose({...S.spec,...patch})}catch(e){toast(e.message)}
    syncAtlas();
  }
  $("structure").onchange=()=>{
    const key=$("structure").value||null,r=A.byKey.get(key);
    const side=r?.paired?S.parsed.partsSide[key]||(S.spec.side!=="none"?S.spec.side:"both"):"none";
    const mask=r&&r.source!=="reference";
    const scope=mask&&(!(S.p.roi||S.p.indirect)||S.p.scope==="target")?"target":"whole";
    const basis=mask&&(S.parsed.pinned||S.p.plane!==G.family(S.parsed.spec.basis))&&!G.projected(S.spec.basis)?
      S.spec.basis:key===S.parsed.spec.key?S.parsed.spec.basis:L.basisFor(r,S.parsed.direction);
    change({key,side,basis,scope});
  };
  for(const id of ["side","basis","thickness","margin"])$(id).onchange=()=>{
    change({[id]:id==="thickness"||id==="margin"?+$(id).value:$(id).value});
  };
  for(const b of $("directions").children)b.onclick=()=>{
    if(b.dataset.dir!==S.p.plane)change({basis:G.defaults[b.dataset.dir]});
  };
  for(const b of $("scope").children)b.onclick=()=>change({scope:b.dataset.scope});
  action("restore",()=>change(S.parsed.spec));
  for(const id of ["roi","tracks","marks","show-plan"])$(id).onchange=()=>{
    $("tracks-key").hidden=!$("show-plan").checked||!S.final;schedule();
  };
  async function submit(auto,choice=null){
    if(S.page!=="home")return;
    edit.stopPreview();
    const g=++S.gen;
    feedback("");
    S.returnTo="home";
    try{
      const input=$("request").value.trim()||G.planeLabel[edit.preferred]||"";
      let parsed;
      if(choice)parsed=L.chooseReference(input,choice);
      else if(semantic.enabled){
        const question=L.prepareOnline(input);
        progress("正在理解扫描需求",semantic.model+" 正在匹配脑区和选择切面。取消后不会继续扫描。",6,1);
        const ai=await api("ai/interpret",{question,model:semantic.model});
        if(g!==S.gen)return;
        parsed=L.interpret(input,ai,edit.preferred);
      }else parsed=L.interpret(input,null,edit.preferred);
      if(!choice&&guides.mode!=="base"){
        if(semantic.enabled&&guides.mode==="retrieve")
          progress("正在匹配定位协议","只从本机检索的候选中选取。切片几何由本机计算。",10,1);
        parsed=await guides.resolve(parsed);
        if(g!==S.gen)return;
      }
      S.parsed=parsed;S.returnTo="home";listTargets(parsed);
      if(!volume||auto)progress("正在生成图谱规划",parsed.text,12,2);
      await loadAtlas();
      if(g!==S.gen)return;
      choose(parsed.spec);
      if(!auto){atlasPage();return}
      progress("正在采集三平面定位像",subject()+" · "+S.p.label,32,3);
      if(!await prepare(g))return;
      await locate(g,true);
    }catch(e){failure(e,g,"home")}
  }

  // The simulator binds a native image and a pose on entry. Neither is sent to the interface.
  async function prepare(g){
    if(S.id)return g===S.gen;
    const {id}=await api("visit");
    if(g!==S.gen){drop(id);return false}
    S.id=id;return true;
  }
  function signal(label,state=""){
    text("signal-state",label);$("signal-state").className="status "+state;
  }
  function localizerPage(mode){
    page("individual",3);
    const has=!!S.packet,retry=mode==="retry",busy=mode==="busy";
    text("individual-title",has?"规划切片位置":"采集定位像");
    text("individual-desc",has?"正在使用同一次扫描的三张定位像。":"采集以扫描中心为原点的横断位、冠状位与矢状位各一张。");
    $("localize").hidden=false;$("acquire").hidden=true;
    for(const id of ["s-nav","tracks-key","scout-labels","more-info"])$(id).hidden=true;
    $("localize").disabled=mode==="enter"||busy;
    signal(busy?(has?"配准与规划中":"采集中"):retry?"可重试":mode==="enter"?"准备中":"等待采集",busy||mode==="enter"?"busy":"");
    status("localize",busy?(has?"正在规划":"采集中"):has?"重新规划":"采集定位像",has?"layers":"scan");
    params("scout-summary",summary(S.plan));
    text("ind-target",subject()+" · "+S.p.label);
    text("ind-blurb",has?"使用三张定位像完成配准，并将规划转换到当前扫描空间。":"采集后，助手会自动配准并生成个体切片规划。");
    schedule();
  }
  action("confirm",async()=>{
    if(S.page!=="atlas")return;
    const g=++S.gen;
    S.final=S.pixels=null;
    localizerPage("enter");
    try{
      if(!await prepare(g))return;
      if(S.packet)await locate(g,false);else localizerPage("ready");
    }catch(e){failure(e,g,S.packet?"locate":"atlas")}
  });
  action("back-atlas",()=>{S.gen++;atlasPage()});
  const searchText={
    refined:"已在原定位像中搜索目标，并微调层组中心。",
    transferred:"定位像中缺少可靠的局部匹配，保留配准后的图谱位置。",
    reference:"使用配准后的中线参考面，采用全脑覆盖。",
    whole:"已按个体头位对齐全脑视野。"
  };
  function reviewNotice(stack){
    const labels={
      optimizer_stopped:"优化器未报告收敛",large_refinement:"位姿修正较大",
      low_similarity:"定位像相似度偏低",initialization_disagreement:"不同初始位置的结果不一致",
      ambiguous_contrast:"对比度类型不确定"
    };
    const causes=(stack.reviewFlags||[]).map(k=>labels[k]).filter(Boolean);
    return (causes.length?causes.join("、")+"。":"")+"请复核配准方向和覆盖范围。";
  }
  function review(){
    const f=S.final.stack;
    page("individual",4);
    text("individual-title","确认个体规划");
    text("individual-desc",subject()+" · "+S.p.label+" · "+S.p.basisName);
    $("localize").hidden=true;$("acquire").hidden=false;
    for(const id of ["s-nav","scout-labels","more-info"])$(id).hidden=false;
    $("tracks-key").hidden=!$("show-plan").checked;
    signal("规划完成","ok");
    text("ind-target",subject()+" · "+(S.p.scopeName==="估计窗"?"估计窗":S.p.scopeName+"覆盖"));
    text("ind-blurb",f.indirect?"间接定位 · "+I.summary(f.indirect):f.search==="reference"&&S.spec.key==="sss"?
      "上矢状窦没有独立分割，层组按配准后的中线定位。":searchText[f.search]);
    params("scout-summary",summary(f));
    const detail=node("span","","配准用三张定位像完成");
    const loc=node("span","","层组中心 RAS  "+f.centerRAS.map(v=>v.toFixed(1)).join(" / ")+" mm");
    $("more-info").replaceChildren(detail,loc);
    guides.review($("more-info"),S.parsed,S.spec);
    if(f.indirect){
      const e=f.indirect;
      const coords=e.estimatedPointRAS.map(x=>x.toFixed(1)).join(" / ");
      const names=e.anchors.map(a=>(a.side==="left"?"左":a.side==="right"?"右":"")+A.byKey.get(a.anchor).name+(a.flags.length?"未通过":"通过"));
      if(f.scope==="target")loc.remove();
      $("more-info").append(node("span","","参照核对　"+names.join("、")),node("span","","估计点 RAS  "+coords+" mm"));
    }
    if(f.review){
      detail.classList.add("attention");detail.textContent=reviewNotice(f);
    }
    schedule();
  }
  async function locate(g,auto){
    if(!auto)localizerPage("busy");
    if(!S.packet){
      const raw=await api("scout",{id:S.id});
      if(g!==S.gen)return;
      const imageNodes=await Promise.all(raw.images.map(async src=>{
        const image=new Image();image.src=src;await image.decode();return image;
      }));
      if(g!==S.gen)return;
      S.packet={...raw,imageNodes};
    }
    if(auto)progress("正在配准并规划个体切片",subject()+" · "+S.p.basisName,59,4);
    else localizerPage("busy");
    await later();
    if(g!==S.gen)return;
    const f=await api("prescribe",{id:S.id,plan:S.plan});
    if(g!==S.gen)return;
    S.final=f;$("show-plan").checked=true;navS.set(f.stack.count,f.stack.preview-1);
    if(auto)await acquire(g,true);else review();
  }
  action("localize",async()=>{
    if($("localize").disabled||!S.id)return;
    const g=++S.gen;
    try{await locate(g,false)}catch(e){failure(e,g,"locate")}
  });
  action("acquire",async()=>{
    if(!S.final||S.page!=="individual")return;
    const g=++S.gen;
    try{await acquire(g,false)}catch(e){failure(e,g,"review")}
  });
  async function acquire(g,auto){
    S.returnTo=auto?"home":"review";
    const {stack:f,ticket}=S.final;
    progress("正在模拟正式扫描",subject()+" · "+S.p.label+" · "+f.count+" 层",82,5);
    const bytes=await api("scan",{id:S.id,ticket},true);
    if(g!==S.gen)return;
    if(f.matrixColumnsRowsSlices.reduce((a,b)=>a*b)!==bytes.byteLength)throw Error("层组不完整，请再次扫描。");
    S.pixels=new Uint8Array(bytes);
    $("estimate-toggle").hidden=!f.indirect;$("show-estimate").checked=!!f.indirect;
    $("result-point").hidden=true;
    navR.set(f.count,f.preview-1);resetWindow();
    text("result-text",S.parsed.text);
    text("image-label",S.p.label+" · "+f.count+" 层");text("final-target",subject());
    const [nx,ny]=f.matrixColumnsRowsSlices;
    params("result-summary",[["切片方向",S.p.label],["定位基线",f.basisName],["覆盖范围",S.p.scopeName],
      ["视野",f.fov.join(" × ")+" mm"],["层厚 / 层数",f.thickness+" mm / "+f.count+" 层"],
      ["图像矩阵",nx+" × "+ny],["推荐层","第 "+f.preview+" 层"]],true);
    const note=[hint().replace("可在解剖目标中切换。","")];
    if(f.indirect)note.push(I.summary(f.indirect));
    if(f.review)note.push(reviewNotice(f));
    else if(auto&&f.search==="transferred")note.push(searchText[f.search]);
    explain("auto-info",note.filter(Boolean).join(" "));
    text("work-title","扫描完成");$("work-progress").style.width="100%";
    page("results",5);
  }
  action("view-plan",()=>{navS.move(navR.index);review()});
  $("show-estimate").onchange=()=>{
    if($("show-estimate").checked){pause();navR.move(S.final.stack.preview-1)}
    schedule();
  };
  function pause(){
    clearInterval(timer);timer=0;status("cine","播放","play");
    $("cine").setAttribute("aria-pressed","false");
  }
  action("cine",()=>{
    if(timer){pause();return}
    status("cine","暂停","pause");$("cine").setAttribute("aria-pressed","true");
    timer=setInterval(()=>navR.move((navR.index+1)%navR.count,true),190);
  });
  function expand(on){
    board.classList.toggle("expanded",on);
    status("zoom",on?"还原":"放大",on?"minimize":"maximize");
    $("zoom").setAttribute("aria-pressed",String(on));
    document.querySelector(".result-panel").inert=on;
    schedule();
  }
  const toggleZoom=()=>expand(!board.classList.contains("expanded"));
  action("zoom",toggleZoom);action("output-view",toggleZoom);
  function resetWindow(){
    $("brightness").value=0;$("contrast").value=100;schedule();
  }
  action("window-reset",resetWindow);
  $("brightness").oninput=$("contrast").oninput=schedule;
  document.addEventListener("keydown",e=>{
    if(e.defaultPrevented||e.isComposing||e.ctrlKey||e.metaKey||e.altKey||document.querySelector("dialog[open]"))return;
    if(e.key==="Escape"&&board.classList.contains("expanded")){expand(false);return}
    if(e.target.matches("input,textarea,select,[contenteditable]"))return;
    const nav=({2:navA,4:navS,5:navR})[S.step];
    if(!nav||S.page==="working")return;
    const offset=({ArrowLeft:-1,ArrowDown:-1,ArrowRight:1,ArrowUp:1})[e.key];
    if(offset){e.preventDefault();nav.move(nav.index+offset)}
  });
  function baseName(){
    return ["AtlasMRI",S.spec.key||"whole",S.spec.side==="none"?"":S.spec.side,S.p.plane,S.p.thickness+"mm"].filter(Boolean).join("_");
  }
  function download(blob,name){
    const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=name;
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),25000);
  }
  action("png",()=>{
    pause();
    drawFilm(S.pixels,S.final.stack,navR.index,+$("brightness").value,+$("contrast").value);
    const filename=baseName()+"_"+String(navR.index+1).padStart(3,"0")+".png";
    const current=$("main-image");
    current.toBlob(blob=>{if(blob)download(blob,filename);else toast("保存图像失败，请重试。")});
  });
  action("save-plan",()=>{
    const data={...S.final.stack,template:S.plan};
    const trace=guides.trace(S.parsed,S.spec,S.p.plane),v=S.parsed.view;
    data.protocol=guides.exportRecord(S.parsed,S.spec);
    data.semantics={
      provider:S.parsed.model?"OpenAI":"local",model:S.parsed.model,
      planeSource:trace.source,plane:S.p.plane,primary:S.spec.key,side:S.spec.side,
      candidates:v?.targets||[],geometry:"local",
      atlasRecommendedRAS:S.plan.slices[S.plan.preview-1].centerRAS,
      scannerRecommendedRAS:data.slices[data.preview-1].centerRAS
    };
    if(S.parsed.model)Object.assign(data.semantics,{
      servedModel:v.servedModel,elapsedMs:v.latencyMs,usage:v.usage,decision:v.decision,
      suggestedPlane:v.proposed,suggestedSide:v.proposedSide,reason:v.reason,
      targetMatched:v.matched,localRescue:v.localRescue
    });
    if(activeStudy()?.kind==="reference")data.interpretation={
      topic:activeStudy().label,anatomicalReferenceOnly:true,segmented:false,
      measurements:[],description:activeStudy().hint
    };
    if(S.final.stack.indirect)data.interpretation={
      anatomicalReferenceOnly:true,segmented:false,measurements:[],
      observationWindowRASmm:S.p.indirect.spanRAS,
      description:S.p.indirect.relation+" 观察窗只估计目标附近的位置。"
    };
    download(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}),baseName()+".json");
  });
  action("nii",async()=>{
    const g=S.gen,btn=$("nii"),prior=[...btn.childNodes];
    btn.disabled=true;status("nii","正在导出层组…","download");
    try{
      const bytes=await api("nifti",{id:S.id,ticket:S.final.ticket},true);
      if(g===S.gen)download(new Blob([bytes],{type:"application/gzip"}),baseName()+".nii.gz");
    }catch(e){if(g===S.gen)toast(e.message)}
    finally{btn.disabled=false;btn.replaceChildren(...prior)}
  });
  if(window.requestIdleCallback)requestIdleCallback(()=>loadAtlas().catch(()=>{}),{timeout:1800});
  else setTimeout(()=>loadAtlas().catch(()=>{}),400);
})();
