"use strict";
globalThis.StackRender = (() => {
  const G=MRIPlanner;
  const {dot,add,scale,mid,rad,projected,bases} = G;
  const {min,max,abs,PI,ceil,cos,sin}=Math;
  const teal="#5aefd3",guide="#d4adff", muted="#8cb2b0",bg="#05080c";
  const mono='Consolas, "SFMono-Regular", monospace';

  function reference(p,name,pose=0) {
    const roi=p.roi,local=p.scope==="target",fit=projected(p.basis);
    const focus=roi?.focus||p.box;
    let org,r,up,marks=[],refName,midline=false;
    if (name==="sagittal") {
      const x=fit?roi.bestX:local?focus[0]:0;
      org=[x,-17,8];r=[0,-1,0];up=[0,0,1];
      if(fit){
        const axis=roi.axis,mean=axis.fits[0].center;
        const v=[0,-cos(axis.theta),sin(axis.theta)];
        const [lo,hi]=G.bounds({yz:roi.groups[0].yz},v);
        marks=[add(mean,v,lo-dot(v,mean)),add(mean,v,hi-dot(v,mean))];
        refName="目标长轴投影";
      }else {
        marks=bases[p.basis]||[];
        refName=p.basisName+(x!==0?"投影":"");
      }
    }else if (name==="coronal") {
      const a=rad(pose),c=cos(a),s=sin(a);
      const y=local?focus[1]:-20;
      org=[0,y,7];r=[c,0,-s];up=[s,0,c];midline=true;
      if(p.plane==="axial"){
        marks=[[-40,-20,-35.5],[40,-20,-35.5]];
        refName=local?"双颞底线投影":"双侧颞底";
      }else refName="大脑纵裂";
    }else{
      const a=rad(pose),c=cos(a),s=sin(a);
      org=[0,-17,local?focus[2]:0];r=[c,-s,0];up=[s,c,0];
      midline=true;refName="大脑纵裂";
    }
    return {name,org,r,up,marks,refName,midline};
  }
  function frame(p,name,idx,pose=0){
    if(p.plane===name)return {name,org:p.layerCenter(idx),r:p.u,up:p.v,main:true};
    return reference(p,name,pose);
  }
  // Clip the intersection of a slice and the reference image to the two
  // in-plane field-of-view limits. All distances are measured in RAS mm.
  function trace(p,view,t) {
    const a=dot(p.n,view.r),b=dot(p.n,view.up),q=a*a+b*b;
    if(q<1e-10)return null;
    const f=(t-dot(p.n,view.org))/q;
    const base=add(add(view.org,view.r,a*f),view.up,b*f);
    const d=add(scale(view.r,-b),view.up,a);
    const rel=add(base,p.box,-1);
    let lo=-Infinity,hi=Infinity;
    for(const [e,size] of [[p.u,p.width],[p.v,p.height]]){
      const center=dot(e,rel),slope=dot(e,d);
      if(abs(slope)<1e-9){if(abs(center)>size/2+1e-6)return null;continue}
      const i=(-size/2-center)/slope,j=(size/2-center)/slope;
      lo=max(lo,min(i,j));hi=min(hi,max(i,j));
    }
    return lo>=hi?null:[add(base,d,lo),add(base,d,hi)];
  }
  function corners(p,v){
    // The relevant orthogonal localizers share the left-right axis with
    // the stack (or are sagittal). In their native frame the box sections
    // are rectangles, including the case of an oblique, limited slab.
    const t=dot(p.n,p.box);
    let l=t-p.depth/2,h=t+p.depth/2;
    if(v.name!=="sagittal" && p.plane!=="sagittal") {
      const fix=v.name==="axial"?2:1;
      const w=v.org[fix]-p.box[fix], a=p.n[fix], b=p.v[fix]*p.height/2;
      if(abs(a)>1e-9){
        const i=t+(w-b)/a,j=t+(w+b)/a;
        l=max(l,min(i,j));h=min(h,max(i,j));
      }
    }
    if(h<=l)return [];
    const first=trace(p,v,l),last=trace(p,v,h);
    return first&&last?[first[0],first[1],last[1],last[0]]:[];
  }
  function project(view,xyz){
    const s=add(xyz,view.org,-1);
    return [dot(s,view.r),dot(s,view.up)];
  }
  function worldAt(transform,x,y){
    const {org,r,up,ox,oy,mm}=transform;
    return add(add(org,r,(x-ox)/mm),up,(oy-y)/mm);
  }
  function imageLayer(cache,volume,view,width,height,overlay) {
    const {org,r,up}=view;
    // Cap raster density independently of display DPR. Text and geometrical
    // overlays are always paths on the full-resolution display/export canvas.
    const w=ceil(width*2),h=ceil(height*2);
    const key=[org,r,up,w,h,overlay].join("|");
    if(cache.key===key && cache.target===volume.target)return cache;
    cache.key=key;cache.target=volume.target;
    const canvas=cache.canvas,ctx=canvas.getContext("2d");
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
    const data=ctx.createImageData(w,h),rgba=data.data;
    const {mask,volumes:{t1},shape:[nx,ny,nz]}=volume, nxy=nx*ny;
    const [x0,y0,z0]=add(add(add(org,volume.origin,-1),r,-width/2+width/(2*w)),up,height/2-height/(2*h));
    const [dx,dy,dz]=scale(r,width/w),[ax,ay,az]=scale(up,-height/h);
    let hit=0;
    for(let j=0,o=0;j<h;j++){
      let x=x0+j*ax,y=y0+j*ay,z=z0+j*az;
      for(let i=0;i<w;i++,x+=dx,y+=dy,z+=dz,o+=4){
        let c=0,m=0;
        if(x>=0&&y>=0&&z>=0&&x<nx-1&&y<ny-1&&z<nz-1){
          const ix=x|0,iy=y|0,iz=z|0,fx=x-ix,fy=y-iy,fz=z-iz;
          const k=ix+iy*nx+iz*nxy,q=k+nxy;
          const a=t1[k]*(1-fx)+t1[k+1]*fx,b=t1[k+nx]*(1-fx)+t1[k+nx+1]*fx;
          const d=t1[q]*(1-fx)+t1[q+1]*fx,e=t1[q+nx]*(1-fx)+t1[q+nx+1]*fx;
          c=((a*(1-fy)+b*fy)*(1-fz)+(d*(1-fy)+e*fy)*fz)*.955;
          m=mask[k+Number(fx>=.5)+nx*Number(fy>=.5)+nxy*Number(fz>=.5)];
          hit|=m;
        }
        const on=overlay&&m;
        rgba[o]=on?168+c*.35:c+5;
        rgba[o+1]=on?98+c*.39:c+8;
        rgba[o+2]=on?19+c*.35:c+12;
        rgba[o+3]=255;
      }
    }
    cache.hit=hit;ctx.putImageData(data,0,0);
    return cache;
  }

  function paint(ctx,panel,viewer,width,height,unit=1){
    const {stack:p,layer:i,pose,overlay,lines,landmarks,volume}=viewer;
    const view=frame(p,panel.name,i,pose);
    const {main,r,up,org}=view;
    const small=width/unit<260||height/unit<205,medium=width/unit<350||height/unit<315;
    const top=unit*(small?26:medium?34:43),bottom=unit*(small?11:medium?17:25);
    const side=unit*(small?10:medium?17:25);
    const ax=width/2,ay=(top+height-bottom)/2;
    const poly=main?[]:corners(p,view);
    const field=main?[p.width,p.height]:[222,view.name==="axial"?219:186];
    let wx=field[0]/2,wy=field[1]/2;
    if(!main){
      for(const c of poly){const [x,y]=project(view,c);wx=max(wx,abs(x)+3);wy=max(wy,abs(y)+3)}
    }
    let mm=min((width-2*side)/(wx*2),(height-top-bottom)/(wy*2));
    if(mm<=0)return null;
    let ox=ax,oy=ay;
    if(main&&viewer.zoom){
      const focus=viewer.manual||p.roi?.focus||org;
      const [x,y]=project(view,focus);
      mm*=1.85;
      const shift=(x,w)=>max(-w*.21,min(w*.21,x));
      ox-=shift(x,p.width)*mm;oy+=shift(y,p.height)*mm;
    }
    const imageW=main?p.width:ceil(2*wx),imageH=main?p.height:ceil(2*wy);
    const cached=panel.cache||(panel.cache={canvas:document.createElement("canvas")});
    imageLayer(cached,volume,view,imageW,imageH,overlay);
    const xy=pt=>{
      const [x,y]=project(view,pt);
      return [ox+mm*x,oy-mm*y];
    };
    function line(s,e,color,w=1,dash=[],edge=false){
      ctx.save();ctx.beginPath();ctx.moveTo(...xy(s));ctx.lineTo(...xy(e));
      ctx.lineCap="round";ctx.setLineDash(dash.map(k=>k*unit));
      if(edge){ctx.lineWidth=(w+1.6)*unit;ctx.strokeStyle="#04131aab";ctx.stroke()}
      ctx.lineWidth=w*unit;ctx.strokeStyle=color;ctx.stroke();ctx.restore();
    }
    function label(text,x,y,col,size=11,align="center"){
      ctx.save();ctx.font="600 "+size*unit+"px "+mono;ctx.fillStyle=col;ctx.textBaseline="middle";
      ctx.textAlign=align;ctx.lineWidth=2.5*unit;ctx.strokeStyle="#050912";
      ctx.strokeText(text,x,y);ctx.fillText(text,x,y);ctx.restore();
    }
    function mark(v,tag,dx){
      const [x,y]=xy(v);
      ctx.save();ctx.beginPath();ctx.arc(x,y,(small?2.2:3.2)*unit,0,2*PI);
      ctx.fillStyle=guide;ctx.fill();ctx.strokeStyle="#151626";ctx.lineWidth=unit;ctx.stroke();ctx.restore();
      if(tag&&!small)label(tag,x+dx*unit,y-12*unit,guide,10);
    }
    ctx.fillStyle=bg;ctx.fillRect(0,0,width,height);
    ctx.save();ctx.beginPath();ctx.rect(0,top-3*unit,width,height-top-bottom+7*unit);ctx.clip();
    ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality="high";
    const left=ox-imageW/2*mm,topImg=oy-imageH/2*mm;
    ctx.drawImage(cached.canvas,left,topImg,mm*imageW,mm*imageH);
    if(main){
      if(lines) {
        ctx.strokeStyle="#39706b";ctx.lineWidth=unit;
        ctx.strokeRect(left,topImg,p.width*mm,p.height*mm);
        const sz=unit*(small?6:10);
        ctx.strokeStyle="#66e3ce";ctx.lineWidth=unit*1.6;
        for(const sx of [-1,1])for(const sy of [-1,1]){
          const x=ox+sx*p.width*mm*.5,y=oy+sy*p.height*mm*.5;
          ctx.beginPath();ctx.moveTo(x-sx*sz,y);ctx.lineTo(x,y);ctx.lineTo(x,y-sy*sz);ctx.stroke();
        }
      }
      if(landmarks&&p.plane!=="sagittal" && abs(org[0])<=p.width/2){
        const middle=[0,org[1],org[2]];
        line(add(middle,up,-p.height*.465),add(middle,up,p.height*.465),"#cbb2ffb0",1,[4,5],true);
      }
      if(viewer.manual&&lines){
        const [x,y]=xy(viewer.manual);
        ctx.strokeStyle=teal;ctx.lineWidth=1.4*unit;ctx.beginPath();ctx.arc(x,y,5*unit,0,2*PI);ctx.stroke();
      }
    }else{
      if(lines){
        for(let j=0;j<poly.length;j++)line(poly[j],poly[(j+1)%4],teal,1,[5,4],true);
        if(viewer.eachSlice){
          const opacity=min(.46,max(.14,p.thickness*mm*.088));
          for(let j=0;j<p.count;j++)if(j!==i){
            const traceLine=trace(p,view,p.layerT(j));
            if(traceLine)line(...traceLine,"rgba(99,232,214,"+opacity+")",.78);
          }
        }
        const cut=trace(p,view,p.layerT(i));
        if(cut)line(...cut,teal,small?1.35:1.9,[],true);
      }
      if(landmarks){
        if(view.midline){
          const m=view.name==="coronal"?[0,0,1]:[0,1,0];
          line(add(org,m,-79),add(org,m,79),guide,1.1,[5,5],true);
        }
        if(view.marks.length){
          const [a,b]=view.marks;
          line(a,b,guide,small?1.2:1.65,projected(p.basis)?[5,3]:[],true);
          const names=p.basis==="acpc"&&view.name==="sagittal";
          mark(a,names?"AC":"",-9);mark(b,names?"PC":"",9);
        }
      }
    }
    ctx.restore();
    const letters=AtlasVolume.planes[panel.name].letters,font=small?9:medium?11:13;
    const inset=(small?7:13)*unit;
    for(const [s,x,y] of [[letters[0],inset,ay],[letters[1],width-inset,ay],
      [letters[2],ax,top-5*unit],[letters[3],ax,height-bottom*.51]])label(s,x,y,"#a3b4c2",font);
    if(main&&width>290*unit&&height>245*unit){
      const x=16*unit,y=height-16*unit,length=mm*20>width*.22?10:20;
      ctx.save();ctx.lineWidth=unit;ctx.strokeStyle="#afc1cf";
      ctx.beginPath();ctx.moveTo(x,y-4*unit);ctx.lineTo(x,y);ctx.lineTo(x+mm*length,y);ctx.lineTo(x+mm*length,y-4*unit);ctx.stroke();
      label(length+" mm",x,y-13*unit,"#9aabba",10,"left");ctx.restore();
    }
    return {...view,ox,oy,mm,hit:cached.hit};
  }
  return {reference,frame,project,worldAt,trace,corners,paint};
})();
if(typeof module!=="undefined")module.exports=globalThis.StackRender;
