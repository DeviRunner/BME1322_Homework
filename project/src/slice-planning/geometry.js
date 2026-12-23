"use strict";
// Coordinates are in mm, RAS+. The two reference views show intersections
// with a finite box. The preview samples the template in the prescribed frame.
globalThis.SliceGeometry=(()=>{
  const {sin,cos,atan2,abs,min,max,round,ceil,PI}=Math;
  const items={
    acpc:{name:"常规横断位",ref:"AC–PC",pair:[[0.402,2.5665,-5.31275],[0.52625,-25.46675,-2.261]],labels:["AC","PC"]},
    callosal:{name:"胼胝体前后缘",ref:"前缘至后缘",pair:[[0,32.5,3],[0,-43.5,13]],labels:["前缘","后缘"]},
    long:{name:"海马斜横断位",ref:"平行海马长轴",hip:true},
    short:{name:"海马斜冠状位",ref:"垂直海马长轴",hip:true,cor:true}
  };
  const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const add=(a,b,k=1)=>a.map((q,i)=>q+b[i]*k);
  const scale=(v,t)=>v.map(x=>x*t);
  const mean=ps=>[0,1,2].map(j=>ps.reduce((s,p)=>s+p[j],0)/ps.length);
  const rad=deg=>deg*PI/180;
  const deg=t=>t*180/PI;
  const lineTheta=([a,b])=>atan2(b[2]-a[2],a[1]-b[1]);
  const support=(pts,v)=>{
    let lo=Infinity,hi=-Infinity;
    for (const p of pts){const t=dot(v,p);lo=min(lo,t);hi=max(hi,t)}
    // Include full extents of 1 mm voxels, not just their centres.
    const edge=(abs(v[0])+abs(v[1])+abs(v[2]))/2;
    return [lo-edge,hi+edge];
  };
  function fitSide(pts){
    if(!pts.length)throw Error("缺失海马分割");
    const center=mean(pts),counts=new Map();
    let ss=0,tt=0,st=0;
    for (const [x,y,z] of pts){
      const s=center[1]-y,t=z-center[2];ss+=s*s;tt+=t*t;st+=s*t;
      counts.set(x,(counts.get(x)||0)+1);
    }
    const theta=.5*atan2(2*st,ss-tt);
    const x=Array.from(counts).sort((a,b)=>b[1]-a[1] || a[0]-b[0])[0][0];
    return {center,theta,x,pts};
  }
  function derive(sub,brain){
    if(sub.length!==182*218*182)throw Error("图谱网格错误");
    const pts=[[],[]];
    for(let k=0;k<sub.length;k++){
      const label=sub[k];
      if(label===9||label===19)
        pts[+(label===19)].push([k%182-91,Math.floor(k/182)%218-126,Math.floor(k/(182*218))-72]);
    }
    const sides=pts.map(fitSide),all=pts.flat();
    const target=mean(sides.map(s=>s.center));
    // Axes are unoriented lines: an equal-weight mean uses doubled angles.
    const [a,b]=sides.map(x=>2*x.theta);
    const theta=.5*atan2(sin(a)+sin(b),cos(a)+cos(b));
    const supportPts=brain.yz.flatMap(([z,l,h])=>[[0,l,z],[0,h,z]]);
    return {sides,theta,all,target,supportPts,brainX:brain.x,ac:lineTheta(items.acpc.pair)};
  }
  function make(data,key){
    const p=items[key];
    if(!p)throw Error("未知切片组");
    const theta=p.hip?data.theta:lineTheta(p.pair);
    const axialUp=[0,cos(theta),-sin(theta)], axialN=[0,sin(theta),cos(theta)];
    const n=p.cor?scale(axialUp,-1):axialN;
    const u=[1,0,0],v=p.cor?axialN:axialUp;
    const support3d=p.hip?data.all:data.supportPts;
    const width=220, height=220, thickness=p.hip?2:5, margin=3;
    const xrange=p.hip?support(data.all,u):[data.brainX[0]-.5,data.brainX[1]+.5];
    const yrange=support(support3d,v), zrange=support(support3d,n);
    const mid=([a,b])=>(a+b)/2;
    const count=ceil((zrange[1]-zrange[0]+2*margin)/thickness), depth=count*thickness;
    const box=add(scale(v,mid(yrange)),n,mid(zrange)); // midline x=0 for bilateral stacks
    if (max(...xrange.map(abs))>width/2 || yrange[1]-yrange[0]>height)
      throw Error("面内范围不足，请复核。");
    const layerT=i=>mid(zrange)+(i-(count-1)*.5)*thickness;
    const layerCenter=i=>add(box,n,layerT(i)-mid(zrange));
    const indexAt=t=>max(0,min(count-1,round((t-mid(zrange))/thickness+(count-1)*.5)));
    const home=indexAt(dot(data.target,n));
    const histogram=Array(count).fill(0);
    for(const pt of data.all)histogram[indexAt(dot(n,pt))]++;
    return {key,...p,theta,n,u,v,width,height,thickness,margin,count,depth,box,
      xrange,yrange,zrange,home,layerT,layerCenter,indexAt,histogram};
  }
  // For a plane in world coordinates n.x=t, intersect the reference plane
  // x = view.org + view.r*s + view.up*h, then clip against each box extent.
  function trace(plan,view,t) {
    const a=dot(plan.n,view.r),b=dot(plan.n,view.up),q=a*a+b*b;
    if(q<1e-10)return null;
    const f=(t-dot(plan.n,view.org))/q;
    const px=a*f,py=b*f;
    const p=add(add(view.org,view.r,px),view.up,py);
    const d=add(scale(view.r,-b),view.up,a);
    const rel=add(p,plan.box,-1);
    let lo=-Infinity,hi=Infinity;
    for(const [e,size] of [[plan.u,plan.width],[plan.v,plan.height]]){
      const base=dot(e,rel), slope=dot(e,d);
      if(abs(slope)<1e-9){if(abs(base)>size/2+1e-6)return null;continue}
      const k=(-size/2-base)/slope,j=(size/2-base)/slope;
      lo=max(lo,min(k,j));hi=min(hi,max(k,j));
    }
    if(lo>=hi)return null;
    return [add(p,d,lo),add(p,d,hi)];
  }
  function reference(plan,data,side,rotation) {
    const a=rad(rotation),s=sin(a),c=cos(a);
    const x=plan.hip?data.sides[side].x:0;
    const sag={org:[x,-17,plan.cor?-9:4],r:[0,-1,0],up:[0,0,1],kind:"sag"};
    const check=plan.cor
      ? {org:[0,-16,-14],r:[c,-s,0],up:[s,c,0],kind:"ax"}
      : {org:[0,-20,8],r:[c,0,-s],up:[s,0,c],kind:"cor"};
    return [sag,check];
  }
  return {items,add,dot,scale,mean,deg,rad,derive,make,trace,reference,support,lineTheta,fitSide};
})();
if(typeof module!=="undefined")module.exports=globalThis.SliceGeometry;
