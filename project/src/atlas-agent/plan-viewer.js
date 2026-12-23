"use strict";
globalThis.PlanningViewer = (() => {
  const G=MRIPlanner, {dot,add,fmt,projected,deg}=G;
  const {byKey,planeNames,planeAxes,describe}=Anatomy;
  const el=id=>document.getElementById(id);
  const axes="XYZ";
  const fmtVector=v=>v.map(fmt).join(", ");
  const text=(id,value)=>{el(id).textContent=value};
  const pressed=(id,val)=>el(id).setAttribute("aria-pressed",!!val);

  function barGradient(bands) {
    const stops=[];
    for(let i=0;i<bands.length;){
      let j=i;
      while(j+1<bands.length && bands[j+1]===bands[i])j++;
      const pct=x=>Math.max(0,Math.min(100,x/Math.max(1,bands.length-1)*100))+"%";
      stops.push((bands[i]?"#e8ac55":"transparent")+" "+pct(i-.5)+" "+pct(j+.5));
      i=j+1;
    }
    return "linear-gradient(90deg,"+stops.join(",")+")";
  }
  function settings(p){
    return {basis:p.basis,scope:p.scope,thickness:p.thickness,margin:p.margin};
  }
  function info(p) {
    if(p.basis==="acpc")return "在正中矢状图沿前后连合连线定向，在冠状图以中线和双侧颞底检查左右倾斜。";
    if(p.basis==="callosal")return "在正中矢状图平行胼胝体前后缘连线，在冠状图以中线和双侧颞底检查左右倾斜。";
    if(p.basis==="stem")return "在矢状图参考脑干走行，在横断图检查切片与纵裂的垂直关系。";
    if(p.basis==="midline")return "在横断图和冠状图对齐大脑纵裂，切片沿左右方向平移。";
    return "从分割的矢状投影估计长轴，层面"+(p.basis==="parallel"?"平行":"垂直")+"于该轴。拟合仅用于几何探索。";
  }

  class Viewer extends AtlasViewer {
    constructor(volume,changed,notify) {
      super(volume,(plane,zoom)=>{
        this.plan.plane=plane;this.plan.zoom=zoom;
        changed(this.plan);
      });
      this.planner=new G(volume);
      this.changed=changed;this.notify=notify;
      this.landmarks=true;this.pose=0;this.eachSlice=true;
      el("mode-select").addEventListener("click",e=>{
        const mode=e.target.closest("[data-mode]")?.dataset.mode;
        if(mode && mode!==this.plan.mode)this.change({mode});
      });
      el("scope-select").addEventListener("click",e=>{
        const scope=e.target.closest("[data-scope]")?.dataset.scope;
        if(scope&&scope!==this.plan.scope)this.change({scope});
      });
      el("baseline").addEventListener("change",e=>{
        const basis=e.target.value;
        this.change({basis,...(projected(basis)?{scope:"target"}:{})});
      });
      el("thickness").addEventListener("change",e=>this.change({thickness:Number(e.target.value)}));
      el("margin").addEventListener("change",e=>this.change({margin:Number(e.target.value)}));
      el("landmarks").addEventListener("click",()=>{this.landmarks=!this.landmarks;this.draw()});
      el("all-slices").addEventListener("change",e=>{this.eachSlice=e.target.checked;this.draw()});
      el("pose").addEventListener("change",e=>{this.pose=e.target.checked?10:0;this.draw()});
      el("plan-options").addEventListener("click",()=>el("plan-dialog").showModal());
      el("save-plan").addEventListener("click",()=>this.savePlan());
      // The portable atlas-only edition has no neighbouring subject data.
      if(typeof location!=="undefined" && /\/atlas-agent\/(?:index\.html)?$/i.test(location.pathname)){
        const open=document.createElement("button");
        open.className="outlined";open.id="open-scout";
        open.style.margin="8px 0 0 6px";
        open.append(makeIcon("scan-line"),"送入三片定位实验");
        open.addEventListener("click",()=>{
          const d=this.planner.toJSONPlan(this.stack,this.layer,this.plan);
          delete d.slices; // The other view regenerates the full grid from its physical frame.
          const url=new URL("../scout-lab/index.html",location.href);
          url.hash="plan="+encodeURIComponent(JSON.stringify(d));
          location.assign(url.href);
        });
        el("save-plan").after(open);
      }
    }
    reset(){
      this.landmarks=true;this.pose=0;this.eachSlice=true;this.overlay=true;this.lines=true;
      this.locate(PlanningAgent.standard());
    }
    change(edits) {
      let a={...this.plan,...edits,zoom:this.zoom,keepPoint:true,requestedPlane:null};
      if(edits.basis){
        a.origin=false;
        if(["acpc","callosal"].includes(a.basis))a.axialBasis=a.basis;
        if(a.basis!=="midline") {
          if(byKey.get(a.key)?.source==="reference")a.key=null;
          a.midline=false;
        }
      }
      if(edits.mode==="planning")a.origin=false;
      const warning=this.locate(a);
      this.changed(this.plan,true);
      if(warning)this.notify(warning);
    }
    locate(input) {
      for(const panel of Object.values(this.panels))clearTimeout(panel.click);
      const a={...input},old=this.stack,same=this.plan?.key===a.key && this.plan?.side===a.side;
      const toPlan=a.mode==="planning";
      const keep=same&&a.keepPoint;
      const wasMoved=this.plan&&this.isMoved();
      const anchor=keep&&wasMoved?(this.manual||(old?old.layerCenter(this.layer):this.volume.world(this.point))):null;
      const focus=this.volume.select(a);
      const roi=this.planner.update();
      let warning="";
      if(!roi)a.scope="whole";
      const ref=byKey.get(a.key)?.source==="reference";
      if(ref){a.basis="midline";a.plane="sagittal";a.midline=true}
      if(projected(a.basis)&&(!roi||roi.axis.reason)){
        warning=(roi?.axis.reason||"当前没有目标分割。")+"已改用常规解剖基线。";
        a.basis=a.plane==="axial"?a.axialBasis:G.defaults[a.plane];
      }
      if(projected(a.basis)&&a.requestedPlane && G.frameFor(a.basis,roi).plane!==a.requestedPlane){
        warning="目标轴向与指定切面不一致，已优先采用指定切面的常规基线。";
        a.basis=a.requestedPlane==="axial"?a.axialBasis:G.defaults[a.requestedPlane];
      }
      this.stack=toPlan?this.planner.make(settings(a)):null;
      this.manual=null;
      if(this.stack){
        const p=this.stack;
        a.plane=p.plane;a.origin=false;
        this.layer=p.home;
        if(anchor&&!a.midline){
          const z=dot(p.n,anchor);
          if(Math.abs(z-dot(p.n,p.box))<=p.depth/2)this.layer=p.indexAt(z);
        }
        this.point=this.volume.clamp(this.volume.voxel(p.layerCenter(this.layer)));
        this.bandGradient=barGradient(p.bands);
      }else{
        this.point=anchor?this.volume.clamp(this.volume.voxel(anchor)):focus;
      }
      this.plan={...a,requestedPlane:null};
      this.primary=a.plane;this.zoom=!!a.zoom;this.awaiting=false;this.expanded=false;
      if(!same){this.overlay=true;this.lines=true}
      el("plan-bar").hidden=!toPlan;
      el("landmarks").hidden=!toPlan;
      document.body.classList.toggle("planning",toPlan);
      for(const panel of Object.values(this.panels)){
        const main=panel.name===this.primary;
        panel.label.firstChild.nodeValue=toPlan?(main?this.stack.label:G.planeLabel[panel.name]):planeNames[panel.name];
        panel.label.title=main?"当前主图":"切换到"+G.planeLabel[panel.name];
        panel.label.setAttribute("aria-label",panel.label.title);
        panel.transform=null;
      }
      for(const button of document.querySelectorAll("#mode-select button"))
        button.setAttribute("aria-pressed",button.dataset.mode===a.mode);
      this.layout();
      return warning;
    }
    setPlane(name) {
      if(!AtlasVolume.planes[name])return;
      if(this.primary===name&&!projected(this.plan.basis))return;
      this.change({plane:name,basis:name==="axial"?this.plan.axialBasis:G.defaults[name]});
    }
    isMoved(){
      return this.stack ? this.layer!==this.stack.home || !!this.manual : super.isMoved();
    }
    home(){
      if(!this.stack)return super.home();
      this.zoom=false;this.lines=true;this.overlay=true;this.landmarks=true;
      this.jump(this.stack.home);this.onViewChange(this.primary,this.zoom);
    }
    jump(i,world=null) {
      if(!this.stack)return;
      const p=this.stack;
      this.awaiting=false;
      this.layer=Math.max(0,Math.min(p.count-1,Math.round(i)));
      this.manual=world;
      this.point=this.volume.clamp(this.volume.voxel(p.layerCenter(this.layer)));
      this.draw();
    }
    step(axis,delta) {
      if(this.stack)this.jump(this.layer+delta);
      else super.step(axis,delta);
    }
    stackClick(t,x,y){
      const p=this.stack;
      if(!p)return;
      const w=StackRender.worldAt(t,x,y);
      const d=add(w,p.box,-1);
      if(Math.abs(dot(p.u,d))>p.width/2||Math.abs(dot(p.v,d))>p.height/2||Math.abs(dot(p.n,d))>p.depth/2)return;
      if(t.main)this.jump(this.layer,w);
      else this.jump(p.indexAt(dot(p.n,w)));
    }
    browse(req){
      if(!this.stack)return super.browse(req);
      if(req.axis==null && !req.coordinates){
        const idx=req.layer??(this.layer+req.delta);
        if(idx<0||idx>=this.stack.count)return false;
        this.jump(idx);return true;
      }
      // An explicit MNI (X,Y,Z) move refers to the template axes. Keep it
      // exact in the orthogonal atlas rather than snapping to an oblique slab.
      const xyz=this.manual?this.volume.voxel(this.manual):this.isMoved()?this.point:[...this.volume.focus];
      const next=[...xyz];
      if(req.coordinates)for(const [i,x] of Object.entries(req.coordinates))next[i]=x-this.volume.origin[i];
      else next[req.axis]+=req.delta;
      if(this.volume.clamp(next).some((v,i)=>v!==next[i]))return false;
      this.change({mode:"atlas"});this.point=xyz;
      return super.browse(req);
    }
    paint(ctx,panel,w,h,scale){
      return this.stack?StackRender.paint(ctx,panel,this,w,h,scale):super.paint(ctx,panel,w,h,scale);
    }
    panelNote(t){
      if(!t)return "";
      const p=this.stack;
      if(t.main)return (p.plane==="sagittal"?"":fmt(Math.abs(deg(p.angle)))+"°  ·  ")+"第 "+(this.layer+1)+" / "+p.count+" 层";
      const i=planeAxes[t.name];
      return t.refName+"  ·  "+axes[i]+" "+fmt(t.org[i])+(this.pose && i!==0?"  ↻ "+this.pose+"°":"");
    }
    caption() {
      const p=this.stack;
      return p.label+" · "+p.basisName+" · "+p.scopeName+" · "+p.width+" × "+p.height+" mm · "+p.count+" 层 × "+p.thickness+" mm";
    }
    updateControls(world) {
      super.updateControls(world);
      const p=this.stack,track=el("roi-range");
      if(!p){track.style.backgroundImage="";return}
      const i=this.layer,roi=p.roi,ref=byKey.get(this.plan.key)?.source==="reference";
      let hit=this.panels[this.primary].transform?.hit;
      for(const panel of Object.values(this.panels)){
        if(!panel.transform)continue;
        const note=this.panelNote(panel.transform);
        panel.position.textContent=note;
        panel.position.title=note;
        panel.canvas.setAttribute("aria-label",panel.label.firstChild.nodeValue+"，"+note);
      }
      let flag="";
      if(this.awaiting)flag="等待选择";
      else if(ref)flag=this.isMoved()?"浏览中 · 无分割":"仅中线参考";
      else if(roi&&hit===0)flag=p.bands[i]?"层内含目标 · 中心面未见":"本层未见目标";
      else if(roi&&this.plan.side==="both"&&[1,2].includes(hit))flag=hit===1?"本层见左侧":"本层见右侧";
      else if(this.isMoved())flag=this.manual?"已标记位置":"手动浏览";
      el("view-flag").hidden=!flag;text("view-flag",flag);
      if(!roi&&!this.plan.key&&!this.plan.midline){
        text("target-name","全脑规划");text("target-english","Whole brain · MNI152");
      }
      for(const btn of document.querySelectorAll("#scope-select button")){
        btn.setAttribute("aria-pressed",btn.dataset.scope===p.scope);
        btn.disabled=btn.dataset.scope==="target"&&!roi;
        btn.title=btn.disabled?"先选择有分割的脑区":btn.dataset.scope==="target"?"按目标边界与留边自动计算视野":"固定全脑视野，切换脑区时保持层组";
      }
      const basis=el("baseline");
      for(const opt of basis.options)if(projected(opt.value)){
        opt.disabled=!roi||!!roi.axis.reason;
        opt.title=roi?.axis.reason||(!roi?"需先选择有分割的脑区":"基于目标分割的矢状投影");
      }
      basis.value=p.basis;
      el("thickness").value=p.thickness;
      text("field-size",p.width+" × "+p.height);
      text("layer-summary",p.count+" 层");
      pressed("landmarks",this.landmarks);
      const slide=el("slice");
      slide.max=p.count;slide.value=i+1;
      slide.setAttribute("aria-valuetext",p.label+"第 "+(i+1)+" 层，共 "+p.count+" 层");
      el("prev").disabled=i===0;el("next").disabled=i===p.count-1;
      el("slice-count").innerHTML=(i+1)+"<span> / "+p.count+"</span>";
      track.style.left="0";track.style.width="100%";track.style.backgroundImage=this.bandGradient;
      const xyz=this.manual||p.layerCenter(i);
      el("coords").innerHTML="<span>"+(this.manual?"标记":"层中心")+" MNI (mm)</span>"+xyz.map((v,k)=>
        "<span>"+axes[k]+" <b>"+fmt(v)+"</b></span>").join("");
      this.updateDetails();
    }
    updateDetails(){
      const p=this.stack;
      el("margin").value=p.margin;el("margin").disabled=p.scope!=="target";
      el("all-slices").checked=this.eachSlice;el("pose").checked=!!this.pose;
      text("plan-summary",this.caption());
      text("plan-how",info(p));
      text("plan-center","("+fmtVector(p.box)+") mm");
      text("plan-normal","("+p.n.map(v=>String(+v.toFixed(3))).join(", ")+")");
      text("plan-angle",p.plane==="sagittal"?"平行正中面":fmt(Math.abs(deg(p.angle)))+"° · 相对模板"+G.planeLabel[p.plane]);
      text("plan-depth",p.depth+" mm · "+p.count+" 层，层间隙 0 mm");
      text("plan-axis",p.roi?(p.roi.axis.reason||"可用 · 投影长短轴比 "+p.roi.axis.ratio.toFixed(2)):"先选择带分割的脑区");
      text("plan-focus",p.roi?describe(this.plan)+" · 第 "+(p.home+1)+" 层":"层组中心附近");
    }
    savePlan(){
      const data=this.planner.toJSONPlan(this.stack,this.layer,this.plan);
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
      const a=document.createElement("a");a.href=url;
      a.download="AtlasMRI-"+describe(this.plan)+"-"+this.stack.basis+"-"+this.stack.scope+".json";
      a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);
    }
  }
  return Viewer;
})();

