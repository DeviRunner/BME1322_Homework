"use strict";

// Finite parallel slices in the template's physical RAS+ space, in mm.
// Screen-right and screen-up are u and v. n points in increasing slice order.
globalThis.MRIPlanner = (() => {
  const { abs, min, max, round, ceil, sqrt, sin, cos, atan2, PI } = Math;
  const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
  const add = (a, b, k = 1) => [a[0]+k*b[0], a[1]+k*b[1], a[2]+k*b[2]];
  const scale = (a, k) => [a[0]*k, a[1]*k, a[2]*k];
  const rad = a => a * PI/180, deg = a => a * 180/PI;
  const mid = v => (v[0]+v[1])/2;
  const fmt = v => String(Number(v.toFixed(1))).replace("-", "−");
  const centerOf = (u,v,n,x,y,z) => add(add(scale(u,x),v,y),n,z);
  const defaults = {axial:"acpc", coronal:"stem", sagittal:"midline"};
  const basisNames = {
    acpc:"AC–PC", callosal:"胼胝体前后缘", stem:"脑干走行",
    midline:"大脑纵裂", parallel:"沿目标长轴", perpendicular:"垂直目标长轴"
  };
  const bases = {
    // AFIDs 1 & 2 for the same 1 mm MNI152NLin6Asym, projected onto the YZ plane.
    acpc: [[0,2.5665,-5.31275],[0,-25.46675,-2.261]],
    // Teaching landmarks read from this template. No anatomical point detection is implied.
    callosal: [[0,32.5,3],[0,-43.5,13]],
    stem: [[0,-22,-13],[0,-36,-49]]
  };
  const projected = basis => basis==="parallel" || basis==="perpendicular";
  const family = b => b==="stem" ? "coronal" : b==="midline" ? "sagittal" : "axial";
  const planeLabel = {axial:"横断位",coronal:"冠状位",sagittal:"矢状位"};
  const shapeOK = v => String(v.shape)==="182,218,182" && String(v.origin)==="-91,-126,-72" &&
    v.space==="MNI152NLin6Asym";

  // For these frames every basis vector is either exactly LR or contained
  // in YZ. These extrema describe the full 3-D support without lossy sampling.
  function wholeSupport(vol, envelope) {
    if (!shapeOK(vol) || envelope.yz.length!==154) throw Error("请检查模板空间与脑掩膜版本。");
    const [nx,ny,nz]=vol.shape, [ox,oy,oz]=vol.origin;
    const {sub,ctx,cerebellum}=vol.volumes;
    const x=envelope.x.slice(), yz=[];
    const rows=new Map(envelope.yz.map(([z,b,f])=>[z,[b,f]]));
    // Include all supported atlas labels in addition to the standard brain mask.
    for (let z=0; z<nz; z++) {
      let [left,right]=rows.get(z+oz)||[Infinity,-Infinity];
      for (let y=0;y<ny;y++) {
        let k=nx*(y+z*ny);
        for(let i=0;i<nx;i++,k++){
          if(!sub[k]&&!ctx[k]&&!cerebellum[k]) continue;
          left=min(left,y+oy);right=max(right,y+oy);
          x[0]=min(x[0],i+ox);x[1]=max(x[1],i+ox);
        }
      }
      if(left<=right) yz.push([0,left,z+oz],[0,right,z+oz]);
    }
    return {x,yz};
  }

  // A sagittal projection removes mediolateral separation. Fit each side
  // independently so a pair of compact regions cannot create a fictitious axis.
  function fit(group) {
    const {yz}=group;
    let n=0,y=0,z=0,yy=0,zz=0,st=0;
    for (const [,a,b,w] of yz) {
      n+=w;y+=a*w;z+=b*w;yy+=a*a*w;zz+=b*b*w;st-=a*b*w;
    }
    if(!n) return null;
    yy-=y*y/n;zz-=z*z/n;st+=y*z/n;
    const diff=Math.hypot(yy-zz,2*st);
    return {theta:.5*atan2(2*st,yy-zz),center:[0,y/n,z/n],
      ratio:sqrt((yy+zz+diff)/max(1e-6,yy+zz-diff)),count:n};
  }
  function longAxis(groups) {
    const fits=groups.map(fit).filter(Boolean);
    if(!fits.length) return {reason:"请先选择有分割的脑区。"};
    if(fits.some(f=>f.count<50 || f.ratio<1.2))
      return {reason:"目标的矢状投影过小或过于接近圆形，长轴方向不稳定。"};
    const theta=.5*atan2(fits.reduce((s,f)=>s+sin(2*f.theta),0),fits.reduce((s,f)=>s+cos(2*f.theta),0));
    if(fits.length>1 && abs(cos(fits[0].theta-fits[1].theta))<cos(rad(25)))
      return {reason:"左右长轴方向差异较大，请先指定一侧。"};
    return {theta,fits,ratio:min(...fits.map(f=>f.ratio))};
  }
  function summarize(vol) {
    const t=vol.target;
    if(!t) return null;
    const [nx,ny]=vol.shape, [ox,oy,oz]=vol.origin;
    const groups=[0,1].map(()=>({yz:[],xCounts:new Uint32Array(nx)}));
    const yz=[];
    let bestX=0,best=0;
    for(let z=t.min[2];z<=t.max[2];z++) for(let y=t.min[1];y<=t.max[1];y++){
      const count=[0,0];
      let k=nx*(y+z*ny)+t.min[0];
      for(let x=t.min[0];x<=t.max[0];x++,k++){
        const m=vol.mask[k];
        if(!m)continue;
        count[m-1]++;
        const area=++groups[m-1].xCounts[x];
        if(m===1 && area>best){bestX=x+ox;best=area}
      }
      if(count[0]||count[1]){
        const p=[0,y+oy,z+oz,count[0],count[1]];
        yz.push(p);
        for(let i=0;i<2;i++) if(count[i])groups[i].yz.push([0,y+oy,z+oz,count[i]]);
      }
    }
    const parts=groups.filter(g=>g.yz.length);
    return {t,x:[t.min[0]+ox,t.max[0]+ox], yz,groups:parts,axis:longAxis(parts),bestX,
      focus:vol.world(vol.focus),counts:t.counts[0],ox};
  }
  function bounds(s,e){
    if(abs(e[0])>.999999)return [s.x[0]-.5,s.x[1]+.5];
    let lo=Infinity,hi=-Infinity;
    for(const pt of s.yz){const d=dot(pt,e);lo=min(lo,d);hi=max(hi,d)}
    const edge=(abs(e[1])+abs(e[2]))*.5;
    return [lo-edge,hi+edge];
  }
  function frameFor(basis,roi){
    if(basis==="midline")return {plane:"sagittal",u:[0,-1,0],v:[0,0,1],n:[1,0,0],angle:0};
    let angle,cor=basis==="stem";
    if(projected(basis)){
      if(roi?.axis.theta==null) throw Error(roi?.axis.reason||"需要目标分割。");
      // Display the closest anatomical view. A steep long axis may call
      // for a coronal view, rather than an axial one with reversed labels.
      let t=roi.axis.theta+(basis==="perpendicular"?PI/2:0);
      while(t>PI/2)t-=PI;while(t< -PI/2)t+=PI;
      cor=abs(t)>PI/4;
      angle=cor ? t-Math.sign(t)*PI/2 : t;
    }else{
      const [a,b]=bases[basis];
      angle=cor?atan2(a[1]-b[1],a[2]-b[2]):atan2(b[2]-a[2],a[1]-b[1]);
    }
    const along=[0,cos(angle),-sin(angle)],up=[0,sin(angle),cos(angle)];
    return {plane:cor?"coronal":"axial",u:[1,0,0],v:cor?up:along,n:cor?scale(along,-1):up,angle};
  }
  function sliceDistribution(p,roi) {
    const area=[new Float64Array(p.count),new Float64Array(p.count)];
    const bands=new Uint8Array(p.count);
    if(roi) {
      // Only occupied bins are highlighted. This leaves a gap between a
      // left and a right ROI when stepping through a sagittal prescription.
      const bin=(t,w1,w2)=>{
        const i=p.indexAt(t),d=abs(t-p.layerT(i));
        if(d<=p.thickness/2+1e-8)bands[i]=1;
        const weight=max(0,.5*(abs(p.n[0])+abs(p.n[1])+abs(p.n[2]))-d+1e-6);
        area[0][i]+=weight*w1;area[1][i]+=weight*w2;
      };
      if(p.plane==="sagittal") {
        roi.counts.forEach((w,x)=>{if(w)bin(x+roi.ox,roi.groups[0].xCounts[x],roi.groups[1]?.xCounts[x]||0)});
      } else {
        for(const pt of roi.yz)bin(dot(pt,p.n),pt[3],pt[4]);
      }
    }
    const ideal=p.indexAt(roi?dot(roi.focus,p.n):dot(p.box,p.n));
    let score=-Infinity,home=ideal;
    if(roi)for(let i=0;i<p.count;i++){
      const a=area[0][i],b=area[1][i];
      if(!a&&!b)continue;
      const priority=(a&&b?1e10:a?1e9:0)+((a&&b?min(a,b):a+b)+.01)/(1+.28*(i-ideal)**2);
      if(priority>score){score=priority;home=i}
    }
    if(roi && p.plane==="sagittal" && roi.focus[0]===0 && area[0][ideal])home=ideal;
    return {home,bands,area};
  }

  class Planner {
    constructor(volume,outline=globalThis.BRAIN_ENVELOPE){
      this.vol=volume;
      this.whole=wholeSupport(volume,outline);
      this.roi=null;
    }
    update(){
      if(this.roi?.t!==this.vol.target)this.roi=summarize(this.vol);
      return this.roi;
    }
    toJSONPlan(p,i,plan) {
      if(!p||!Number.isInteger(i)||i<0||i>=p.count)throw Error("无效的规划层号。");
      const point=v=>v.map(x=>Number(x.toFixed(6)));
      return {
        format:"AtlasMRI/template-plan-v1",simulationOnly:true,space:this.vol.space,units:"mm",
        coordinates:"RAS+ (X right, Y anterior, Z superior), one-based slice numbers",
        target:plan.key?{key:plan.key,name:Anatomy.describe(plan),side:plan.side,
          source:Anatomy.byKey.get(plan.key).source,labels:p.roi?.t.ids||[],hasMask:!!p.roi}:null,
        scope:p.scope,basis:p.basis,basisName:p.basisName,plane:p.plane,
        referencePointsRAS:bases[p.basis]||null,tiltMagnitudeDegrees:+abs(deg(p.angle)).toFixed(4),
        centerRAS:point(p.box),screenRight:point(p.u),screenUp:point(p.v),sliceDirection:point(p.n),
        fov:[p.width,p.height],inPlaneMargin:p.scope==="target"?p.margin:null,
        depth:p.depth,thickness:p.thickness,gap:0,count:p.count,preview:i+1,recommended:p.home+1,
        slices:Array.from({length:p.count},(_,j)=>({
          number:j+1,centerRAS:point(p.layerCenter(j)),hasTargetVoxelCenter:p.roi?!!p.bands[j]:null
        }))
      };
    }
    make({basis="acpc",scope="whole",thickness=5,margin=12}={}){
      const roi=this.update(),targeted=scope==="target";
      if(!basisNames[basis])throw Error("不支持的基线。");
      if(targeted&&!roi) throw Error("目标区规划需要有效分割。");
      if(!Number.isFinite(thickness)||thickness<1||thickness>10)throw Error("层厚须在 1–10 mm 之间。");
      if(!Number.isFinite(margin)||margin<0||margin>40)throw Error("留边超出模拟范围。");
      const frame=frameFor(basis,roi);
      const {u,v,n,plane}=frame;
      const support=targeted?roi:this.whole;
      const ranges=[u,v,n].map(e=>bounds(support,e));
      const [xx,yy,zz]=ranges;
      // A fixed whole-brain box is invariant to the selected label.
      const centeredX=plane!=="sagittal" && (!targeted || roi.groups.length>1);
      const cu=centeredX?0:mid(xx),cv=mid(yy);
      const span=(range,c)=>2*max(range[1]-c,c-range[0]);
      const field=(range,c)=>targeted?max(64,ceil((span(range,c)+2*margin)/4)*4):max(220,ceil((span(range,c)+10)/4)*4);
      const width=field(xx,cu),height=field(yy,cv);
      const pin=plane==="sagittal" && (!targeted || roi.groups.length>1 || roi.focus[0]===0);
      let cn=pin?0:mid(zz);
      // The first and final boundaries include a 3 mm simulation margin.
      // Snap an odd sagittal stack to the anatomical midline when appropriate.
      let count=ceil((span(zz,cn)+6)/thickness);
      if(pin&&count%2===0)count++;
      const depth=count*thickness;
      const box=centerOf(u,v,n,cu,cv,cn);
      const layerT=i=>cn+(i-(count-1)/2)*thickness;
      const layerCenter=i=>add(box,n,layerT(i)-cn);
      const indexAt=t=>max(0,min(count-1,round((t-cn)/thickness+(count-1)/2)));
      const p={...frame,basis,scope,thickness,margin,width,height,ranges,count,depth,box,layerT,layerCenter,indexAt,
        label:(projected(basis)?"斜":"")+planeLabel[plane],basisName:basisNames[basis],
        scopeName:targeted?"目标区":"全脑",roi};
      Object.assign(p,sliceDistribution(p,roi));
      return p;
    }
  }
  Object.assign(Planner,{defaults,basisNames,planeLabel,bases,deg,rad,fmt,projected,family,frameFor,
    add,dot,scale,mid,centerOf,longAxis,bounds});
  return Planner;
})();
if (typeof module!=="undefined")module.exports=globalThis.MRIPlanner;
