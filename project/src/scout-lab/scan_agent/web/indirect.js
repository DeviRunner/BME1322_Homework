"use strict";
// Register observation windows only in this simulator. The shared atlas remains unchanged.
globalThis.IndirectPlanning=(()=>{
  const G=MRIPlanner,A=Anatomy,registry=new Map(Object.entries(IndirectData));
  A.sources.indirect="间接定位 · 估计观察窗";
  for(const [key,r] of registry){
    if(A.byKey.has(key)||r.anchors.some(k=>!A.byKey.has(k)))throw Error("间接定位目录不一致。");
    A.regions.push(r);A.byKey.set(key,r);
  }
  const get=k=>registry.get(k);
  const span=(r,a)=>G.dot(r.spanRAS,a.map(Math.abs));
  function select(volume,spec){
    return volume.select(get(spec.key)?{key:null}:spec);
  }
  // Keep the two overlays separate from the true target and from the planner's
  // distribution of occupied voxels. Never count a reference voxel as a target.
  let cached=null;
  function referenceVolume(vol,r){
    const id=r.anchors.join("+");
    if(cached?.id===id&&cached.vol===vol)return cached.view;
    const view=Object.create(vol),mask=new Uint8Array(vol.mask.length);
    for(const [i,key] of r.anchors.entries()){
      const region=A.byKey.get(key),raw=vol.volumes[region.source];
      const lut=new Uint8Array(256);
      for(const label of A.idsFor(region,region.paired?"both":"none"))lut[label]=i+1;
      for(let j=0;j<raw.length;j++)if(lut[raw[j]])mask[j]=lut[raw[j]];
    }
    view.target={signature:id};view.mask=mask;
    cached={id,vol,view};
    return view;
  }
  function make(planner,spec){
    const r=get(spec.key);
    const p=planner.make(r?{...spec,scope:"whole"}:spec);
    if(!r)return {p,plan:planner.toJSONPlan(p,p.home,spec)};
    if(G.projected(spec.basis)||spec.side!=="none")throw Error("间接定位不提供侧别或目标长轴。");
    const {n,u,v,thickness,margin}=p;
    const point=r.pointRAS;
    if(spec.scope==="target"){
      const field=a=>Math.max(64,Math.ceil((span(r,a)+margin*2-1e-4)/4)*4);
      const count=Math.ceil((span(r,n)-1e-4)/thickness)|1;
      const mid=(count-1)/2,cn=G.dot(n,point);
      Object.assign(p,{box:point.slice(),count,depth:count*thickness,scope:"target",scopeName:"估计窗",
        width:field(u),height:field(v),layerT:i=>cn+(i-mid)*thickness,
        layerCenter:i=>G.add(point,n,(i-mid)*thickness),
        indexAt:t=>Math.max(0,Math.min(count-1,Math.round((t-cn)/thickness+mid)))});
    }
    p.home=p.indexAt(G.dot(n,point));p.bands=new Uint8Array(p.count);p.area=null;
    p.indirect=r;p.referenceVolume=referenceVolume(planner.vol,r);
    const plan=planner.toJSONPlan(p,p.home,spec);
    plan.relationVersion=r.version;plan.anchorKeys=r.anchors;plan.estimatedPointRAS=point.slice();
    return {p,plan};
  }
  // Intersect the estimated RAS box with the actual displayed plane. Drawing
  // the outlines of a projection on every slice would suggest false coverage.
  function draw(ctx,view,r,d){
    if(!view)return;
    const {ox,oy,mm,org,r:right,up}=view;
    const center=r.pointRAS,half=r.spanRAS.map(x=>x/2),verts=[];
    const normal=right.map((_,i)=>right[(i+1)%3]*up[(i+2)%3]-right[(i+2)%3]*up[(i+1)%3]);
    const distance=q=>G.dot(normal,G.add(q,org,-1));
    const xy=q=>{const [x,y]=StackRender.project(view,q);return [ox+x*mm,oy-y*mm]};
    for(let i=0;i<8;i++){
      const a=center.map((x,j)=>x+((i>>j)&1?1:-1)*half[j]);
      for(let j=0;j<3;j++){
        if((i>>j)&1)continue;
        const b=a.slice();b[j]+=2*half[j];
        const da=distance(a),db=distance(b);
        if(Math.abs(da-db)<1e-8)continue;
        const t=da/(da-db);
        if(t>=-1e-6&&t<=1+1e-6)verts.push(xy(G.add(a,G.add(b,a,-1),t)));
      }
    }
    if(verts.length<3)return;
    const [mx,my]=[0,1].map(k=>verts.reduce((s,q)=>s+q[k],0)/verts.length);
    verts.sort(([a,b],[c,e])=>Math.atan2(b-my,a-mx)-Math.atan2(e-my,c-mx));
    ctx.save();ctx.beginPath();ctx.moveTo(...verts[0]);for(const v of verts.slice(1))ctx.lineTo(...v);
    ctx.closePath();ctx.setLineDash([5*d,3*d]);
    ctx.lineWidth=3*d;ctx.strokeStyle="#041426bb";ctx.stroke();
    ctx.lineWidth=1.6*d;ctx.strokeStyle="#75d9ff";ctx.stroke();
    if(Math.abs(distance(center))<.55){
      const [x,y]=xy(center);
      ctx.setLineDash([]);ctx.beginPath();ctx.arc(x,y,4*d,0,Math.PI*2);
      ctx.strokeStyle="#051d30";ctx.lineWidth=3.5*d;ctx.stroke();
      ctx.strokeStyle="#97eaff";ctx.lineWidth=1.8*d;ctx.stroke();
    }
    ctx.restore();
  }
  function summary(e){
    const acceptable=e.anchors.filter(a=>!a.flags.length).length;
    const count=acceptable+"/"+e.anchors.length+" 处参照匹配通过";
    if(e.applied)return count+"，"+(e.status==="partial"?"保守修正":"修正")+" "+e.shiftMM.toFixed(1)+" mm。";
    const reason={insufficient:"参照信息不足",disagreement:"参照位移不一致",displacement_limit:"修正幅度过大"};
    return (reason[e.status]||"未通过局部核对")+"，保留配准后的估计位置。";
  }
  return {get,select,make,draw,summary};
})();
