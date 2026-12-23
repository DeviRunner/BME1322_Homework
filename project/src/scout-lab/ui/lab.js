"use strict";
(()=>{
  const $=id=>document.getElementById(id);
  if(!globalThis.LAB||!LAB.subjects.length){
    $("progress").textContent="找不到配准数据。请解压完整目录，或运行 build_viewer.py。";
    return;
  }
  const S=ScoutDisplay,G=ScoutGeometry,D=ScoutDetails;
  const {fmt,fmt3}=D;
  const set=(id,text)=>$(id).textContent=text;
  const state={subject:LAB.subjects[0],trial:1,pair:["A","B"],pose:null,
    template:LAB.plans.acpc,plans:[],index:LAB.plans.acpc.preview-1,vol:null,images:null};
  const agent=new PlanningAgent();
  const liveResults=new Map();
  let atlasReady=null,nextFrame=0,toastTimer=0,epoch=0,dirty=true;
  function notify(text){
    clearTimeout(toastTimer);
    set("toast",text);$("toast").hidden=false;
    toastTimer=setTimeout(()=>$("toast").hidden=true,3600);
  }
  function message(text="",options=[]){
    const box=$("reply");box.hidden=!text;box.replaceChildren(document.createTextNode(text));
    if(options.length)box.append(document.createElement("br"));
    options.forEach(q=>{
      if(typeof q!=="string")return;
      const b=document.createElement("button");
      b.textContent=q;b.className="link";b.onclick=()=>request(q);box.append(b);
    });
  }
  const layer=()=>state.plans[0];
  function requestDraw(reslice=false){
    dirty=dirty||reslice;
    if(!nextFrame)nextFrame=requestAnimationFrame(()=>{
      nextFrame=0;
      try{
        const {pose,plans,index,vol}=state;
        S.drawScouts(pose,plans,index,$("lines").checked,$("every").checked);
        if(dirty)state.images=vol?plans.map(p=>G.slice(vol,pose.voxelFromScanner,p,index)):null;
        dirty=false;
        S.drawSlices(state.images,plans,(vol?.window||1)*Number($("window").value)/100);
        plans.forEach((p,k)=>set("pos"+k,"RAS  "+fmt3(p.layerCenter(index),1)+" mm"));
        if(vol)$("progress").hidden=true;
      }catch(e){set("progress",e.message);$("progress").hidden=false;console.error(e)}
    });
  }
  function move(to){
    const count=layer().count;
    state.index=Math.max(0,Math.min(count-1,Math.round(to)));
    const j=state.index;
    $("layer").max=count;$("layer").value=j+1;
    $("prev").disabled=j===0;$("next").disabled=j===count-1;
    set("counter",(j+1)+" / "+count);
    requestDraw(true);
  }
  function measure(id,x,unit){
    const el=document.createElement("small");el.textContent=unit;
    $(id).replaceChildren(document.createTextNode(fmt(x)),el);
  }
  function update(){
    const {subject,trial,pair,template:d}=state;
    const pose=state.pose=trial===4?liveResults.get(subject):LAB.cases[subject].poses[trial];
    const fresh=document.querySelector('[data-pose="4"]');
    fresh.hidden=!liveResults.has(subject);
    if(!fresh.hidden)fresh.title="现场拟合 · 种子 "+liveResults.get(subject).seed;
    set("method",trial===4?"本机现场配准 · 种子 "+pose.seed:"配准已预计算 · 复扫按需重采样");
    state.plans=pair.map(k=>G.plan(d,pose.scanner_from_atlas[k]));
    const p=layer();
    $("subject").value=subject;$("pair").value=pair.join(",");
    for(const b of document.querySelectorAll("[data-pose]"))b.setAttribute("aria-pressed",Number(b.dataset.pose)===trial);
    for(const b of document.querySelectorAll("[data-plan]"))b.setAttribute("aria-pressed",LAB.plans[b.dataset.plan]===d);
    set("motion","附加平移 "+fmt(pose.shift)+" mm  ·  旋转 "+fmt(pose.motion)+"°");
    const region=d.target?.name||"全脑";
    const scope=d.target&&d.scope!=="target"?" · 全脑覆盖":"";
    set("target",region+" · "+(d.basisName||d.basis)+scope);
    set("params",p.width+" × "+p.height+" mm · "+p.count+" 层 · 厚 "+p.thickness+" mm"+(p.gap?" · 间隙 "+p.gap+" mm":""));
    pair.forEach((m,k)=>set("name"+k,D.name[m]));
    const v=G.metrics(...state.plans);
    measure("angle",v.angle,"°");measure("offset",v.offset,"mm");measure("dist",v.dist,"mm");
    const ok=v.angle<=5&&v.offset<=3;
    $("verdict").classList.toggle("ok",ok);
    set("verdict",ok?"满足夹角 ≤ 5°、法向偏移 ≤ 3 mm":"超出 5° 或 3 mm 参考阈值");
    const review=pair.filter(k=>pose.quality[k]?.review);
    const hint=pair.includes("manual")?"人工标志推导坐标系，未标注视野。":
      pair[0]==="C"?"C 和 B 共用开发集模板。":"B 是全脑算法对照，未标注视野。";
    set("quality",(review.length?review.join("、")+" 需复核。":"")+hint);
    set("scan-meta",(MRIPlanner.planeLabel?.[d.plane]||"规划层")+" · 同一摆位与层号");
    move(state.index);
  }
  async function subject(id){
    if(!LAB.subjects.includes(id))return;
    if(state.trial===4&&!liveResults.has(id))state.trial=1;
    state.subject=id;
    const seq=++epoch;
    if(state.vol?.id!==id){
      state.vol=null;state.images=null;
      set("progress","正在解压 "+id+" 个体 T1w…");$("progress").hidden=false;
    }
    update();
    if(state.vol)return;
    try{
      const vol=await S.load(id);
      if(seq!==epoch)return;
      state.vol=vol;requestDraw(true);
    }catch(e){if(seq===epoch){set("progress",e.message);$("progress").hidden=false}}
  }
  function switchTo(k){
    const ids=LAB.subjects;subject(ids[(ids.indexOf(state.subject)+k+ids.length)%ids.length]);
  }
  function use(template,plan=null,clear=true){
    G.plan(template,state.pose?.scanner_from_atlas.identity||LAB.cases[state.subject].poses[1].scanner_from_atlas.identity);
    const target=template.target;
    const standard={...PlanningAgent.standard(),basis:template.basis,plane:template.plane,
      axialBasis:template.basis==="callosal"?"callosal":"acpc",
      key:target?.key||null,side:target?.side||"none",scope:template.scope,
      margin:template.inPlaneMargin??12,thickness:template.thickness};
    agent.sync(plan||standard,clear);
    state.template=template;state.index=template.preview-1;
    message();update();
  }
  async function request(cmd){
    if(!cmd.trim())return;
    const input=$("command"),submit=$("request").querySelector("button");
    if(submit.disabled)return;
    submit.disabled=true;
    try{
      if(!atlasReady)atlasReady=AtlasVolume.load(ATLAS_DATA).then(v=>[v,new MRIPlanner(v)]);
      const [vol,planner]=await atlasReady;
      const old={...agent.current};
      try{
        const r=agent.process(cmd.trim());
        if(Number.isInteger(r.layer)){
          if(r.layer<0||r.layer>=layer().count)throw Error("超出层号范围。");
          move(r.layer);message();input.value="";return;
        }
        if(!r.plan){
          message(r.message||"请说明脑区或切面。",r.options||[]);
          return;
        }
        if(r.plan.mode!=="planning")throw Error("请使用图谱规划页浏览分割标签。");
        vol.select(r.plan);
        const p=planner.make(r.plan);
        if(r.plan.requestedPlane&&r.plan.requestedPlane!==p.plane)
          throw Error("指定的切面与目标长轴冲突，请保留其中一个条件。");
        const d=planner.toJSONPlan(p,p.home,r.plan);
        use(d,{...r.plan,plane:p.plane});
        input.value="";
      }catch(e){agent.sync(old,true);throw e}
    }catch(e){message(e.message)}
    finally{submit.disabled=false}
  }
  for(const [k,id] of LAB.subjects.entries()){
    const opt=document.createElement("option");opt.value=id;
    opt.textContent=id+" · "+(k+1)+" / "+LAB.subjects.length;
    $("subject").append(opt);
  }
  $("subject").onchange=e=>subject(e.target.value);
  $("prev-id").onclick=()=>switchTo(-1);$("next-id").onclick=()=>switchTo(1);
  $("prev-id").disabled=$("next-id").disabled=LAB.subjects.length===1;
  document.querySelector('[data-pose="3"]').hidden=!LAB.translation;
  for(const b of document.querySelectorAll("[data-pose]"))b.onclick=()=>{
    state.trial=Number(b.dataset.pose);update();
  };
  for(const b of document.querySelectorAll("[data-plan]"))b.onclick=()=>{
    $("command").value="";use(LAB.plans[b.dataset.plan]);
  };
  $("request").onsubmit=e=>{e.preventDefault();request($("command").value)};
  $("pair").onchange=e=>{state.pair=e.target.value.split(",");update()};
  $("prev").onclick=()=>move(state.index-1);
  $("next").onclick=()=>move(state.index+1);
  $("home").onclick=()=>move(state.template.preview-1);
  $("layer").oninput=e=>move(Number(e.target.value)-1);
  $("window").oninput=()=>requestDraw();
  $("reset-window").onclick=()=>{$("window").value=100;requestDraw()};
  $("lines").onchange=()=>{$("every").disabled=!$("lines").checked;requestDraw()};
  $("every").onchange=()=>requestDraw();
  $("import").onclick=()=>$("file").click();
  $("file").onchange=async e=>{
    const file=e.target.files[0];if(!file)return;
    try{
      if(file.size>2000000)throw Error("规划文件过大。请使用图谱导出的 JSON。");
      use(JSON.parse((await file.text()).replace(/^\uFEFF/,"")));
      notify("已按当前受试者重新定位。");
    }catch(e){message("导入失败。"+e.message)}
    finally{$("file").value=""}
  };
  $("cohort").onclick=()=>D.cohort(state,id=>{
    state.trial=1;use(LAB.plans.acpc);subject(id);
  });
  $("how").onclick=D.guide;$("matrix-btn").onclick=()=>D.matrix(state);
  ScoutLive.enable(()=>state.subject,pose=>{
    liveResults.set(pose.subject,pose);
    if(pose.subject===state.subject){
      state.trial=4;update();
      notify("现场配准完成 · 种子 "+pose.seed+" · "+pose.seconds+" 秒");
    }
  });
  $("export").onclick=()=>D.exportDialog(state);
  $("close").onclick=()=>$("modal").close();
  $("modal").addEventListener("close",()=>$("content").replaceChildren());
  $("modal").onclick=e=>{
    const r=$("modal").getBoundingClientRect();
    if(e.target===$("modal")&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom))$("modal").close();
  };
  for(let k=0;k<3;k++){
    const canvas=$("sc"+k);
    canvas.onclick=e=>{
      const j=S.pick(canvas,k,e,layer());
      if(j!==null)move(j);
    };
  }
  let lastWheel=0;
  for(const box of document.querySelectorAll(".panes"))box.addEventListener("wheel",e=>{
    if(e.ctrlKey||e.metaKey||Math.abs(e.deltaY)<1||innerWidth<=900)return;
    e.preventDefault();
    if(performance.now()-lastWheel<65)return;
    lastWheel=performance.now();move(state.index+Math.sign(e.deltaY));
  },{passive:false});
  window.addEventListener("keydown",e=>{
    if($("modal").open||e.altKey||e.ctrlKey||e.metaKey||/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName))return;
    const diff={ArrowLeft:-1,ArrowRight:1,ArrowUp:1,ArrowDown:-1}[e.key];
    if(diff){e.preventDefault();move(state.index+diff)}
  });
  new ResizeObserver(()=>requestDraw()).observe(document.querySelector("article"));
  const params=new URLSearchParams(location.hash.slice(1));
  if(params.get("subject")&&LAB.subjects.includes(params.get("subject")))state.subject=params.get("subject");
  if(["0","1","2"].includes(params.get("trial")))state.trial=Number(params.get("trial"));
  if(LAB.translation&&params.get("trial")==="translation-only")state.trial=3;
  if([...$("pair").options].some(opt=>opt.value===params.get("pair")))state.pair=params.get("pair").split(",");
  try{
    if(params.has("plan")){
      use(JSON.parse(params.get("plan")));notify("已接收图谱规划。");
    }else use(LAB.plans[params.get("basis")]||LAB.plans.acpc);
  }catch(e){use(LAB.plans.acpc);message("未能导入原计划。"+e.message)}
  subject(state.subject);
})();

