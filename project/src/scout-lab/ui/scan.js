"use strict";
// No inference code here. The simulator receives poses only after registration.
// Data in this module are physical RAS+ millimetres unless explicitly marked LPS.
globalThis.ScoutGeometry=(()=>{
  const {abs,min,max,sqrt,ceil,round}=Math;
  const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const add=(a,b,k=1)=>[a[0]+b[0]*k,a[1]+b[1]*k,a[2]+b[2]*k];
  const mul=(v,k)=>v.map(x=>x*k);
  const norm=v=>Math.sqrt(dot(v,v));
  const unit=v=>mul(v,1/norm(v));
  const lps=v=>[-v[0],-v[1],v[2]];
  const vector=(m,a)=>[dot(m[0],a),dot(m[1],a),dot(m[2],a)];
  const point=(m,a)=>vector(m,a).map((x,j)=>x+m[j][3]);
  const inverseRigid=m=>{
    const r=[0,1,2].map(i=>m.slice(0,3).map(row=>row[i]));
    const t=m.slice(0,3).map(row=>-row[3]);
    return [...r.map(a=>[...a,dot(a,t)]),[0,0,0,1]];
  };
  const angle=(a,b)=>Math.acos(min(1,abs(dot(unit(a),unit(b)))))*180/Math.PI;
  function plan(d,m){
    if(d.space!=="MNI152NLin6Asym"||d.units!=="mm"||!d.simulationOnly)
      throw Error("请导入图谱界面导出的标准脑规划 JSON。");
    const {count,thickness,gap=0,preview,fov,basis}=d;
    if(!Array.isArray(fov)||fov.length!==2||!fov.every(n=>Number.isFinite(n)&&n>=4&&n<=384)||
       !Number.isInteger(count)||count<1||count>384||!Number.isInteger(preview)||preview<1||preview>count||
       !Number.isFinite(thickness)||thickness<=0||thickness>10||!Number.isFinite(gap)||gap<0||gap>20)
      throw Error("请检查视野、层数、层厚和层间隙。");
    const input=[d.screenRight,d.screenUp,d.sliceDirection,d.centerRAS];
    if(!input.every(a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite)))
      throw Error("缺少有效的切片坐标。");
    const [u,v,n]=input.slice(0,3).map(a=>unit(vector(m,a)));
    if(![u,v,n].every(a=>a.every(Number.isFinite))||max(abs(dot(u,v)),abs(dot(u,n)),abs(dot(v,n)))>1.e-4)
      throw Error("切片方向不正交。");
    const box=point(m,d.centerRAS);
    const pitch=thickness+gap;
    const layerT=j=>dot(n,box)+(j-(count-1)/2)*pitch;
    const layerCenter=j=>add(box,n,(j-(count-1)/2)*pitch);
    if(d.slices!==undefined&&(!Array.isArray(d.slices)||d.slices.length!==count||
      d.slices.some((s,j)=>!Array.isArray(s?.centerRAS)||s.centerRAS.length!==3||
      !s.centerRAS.every(Number.isFinite)||norm(add(point(m,s.centerRAS),layerCenter(j),-1))>.0005)))
      throw Error("层坐标与切片方向或层厚不一致。");
    const centerPixel=(j)=>add(add(layerCenter(j),u,-(fov[0]-fov[0]/ceil(fov[0]))/2),v,(fov[1]-fov[1]/ceil(fov[1]))/2);
    return {u,v,n,box,count,preview,thickness,pitch,gap,basis,layerT,layerCenter,centerPixel,
      width:fov[0],height:fov[1],depth:count*pitch-gap,source:d,pose:m};
  }
  function metrics(p,q){
    const d=add(p.box,q.box,-1);
    const corners=["u","v","n"].map((k,i)=>mul(add(p[k],q[k],-1),[p.width,p.height,p.depth][i]/2));
    return {angle:angle(p.n,q.n),dist:norm(d),offset:abs(dot(d,q.n)),
      corner:Math.sqrt(dot(d,d)+corners.reduce((a,c)=>a+dot(c,c),0))};
  }
  function exportPlan(p,i){
    const {u,v,n,source:d,box,pose:m,count,thickness,gap,pitch}=p;
    const [w,h]=[ceil(p.width),ceil(p.height)];
    const a=mul(u,p.width/w),b=mul(v,-p.height/h),c=mul(n,pitch),corner=p.centerPixel(0);
    return {format:"AtlasMRI/virtual-scanner-plan-v1",simulationOnly:true,space:"virtual-scanner",
      units:"mm",coordinates:"RAS+ mm. Homogeneous column vectors. Slice numbers start at 1.",
      basis:d.basis,target:d.target,count,preview:i+1,centerRAS:box,screenRight:u,screenUp:v,sliceDirection:n,
      centerLPS:lps(box),sliceDirectionLPS:lps(n),fov:d.fov,thickness,gap,matrixColumnsRowsSlices:[w,h,count],
      pixelSpacingRowColumnMM:[p.height/h,p.width/w],imageOrientationPatientLPS:[...lps(u),...lps(mul(v,-1))],
      voxelColumnRowLayerToScannerRAS:[...[0,1,2].map(k=>[a[k],b[k],c[k],corner[k]]),[0,0,0,1]],
      scanner_from_atlas:m,atlas_from_scanner:inverseRigid(m),
      slices:Array.from({length:count},(_,j)=>({number:j+1,centerRAS:p.layerCenter(j),
        centerLPS:lps(p.layerCenter(j)),firstPixelCenterLPS:lps(p.centerPixel(j))}))};
  }
  // Clip a scout polygon with the six half-spaces of a finite scan box.
  function footprint(p,o,r,up,half){
    const diff=add(o,p.box,-1);
    let poly=[[-half,-half],[half,-half],[half,half],[-half,half]];
    for(const [axis,size] of [[p.u,p.width],[p.v,p.height],[p.n,p.depth]]){
      for(const sign of [1,-1]){
        const test=([x,y])=>sign*(dot(diff,axis)+x*dot(r,axis)+y*dot(up,axis))-size/2;
        const old=poly;poly=[];
        for(let j=0;j<old.length;j++){
          const a=old[j],b=old[(j+1)%old.length];
          const s=test(a),t=test(b);
          if(s<=0)poly.push(a);
          if((s<=0)!==(t<=0))poly.push(a.map((v,k)=>v+(b[k]-v)*s/(s-t)));
        }
      }
    }
    return poly;
  }
  function line(p,o,r,up,poly,j){
    const a=dot(p.n,r),b=dot(p.n,up),d=p.layerT(j)-dot(p.n,o);
    if(a*a+b*b<1.e-9)return [];
    const out=[];
    for(let k=0;k<poly.length;k++){
      const s=poly[k],t=poly[(k+1)%poly.length];
      const f=s[0]*a+s[1]*b-d,g=t[0]*a+t[1]*b-d;
      if((f>0)!==(g>0))out.push(s.map((v,i)=>v+(t[i]-v)*f/(f-g)));
    }
    return out;
  }
  // Trilinear native T1 sampling and a rectangular slice profile. This is an
  // independent implementation of simulate.Scanner.scan for the offline viewer.
  function slice(vol,voxelFromScanner,p,i){
    const [nx,ny,nz]=vol.shape,raw=vol.data,xy=nx*ny;
    const w=ceil(p.width),h=ceil(p.height),samps=max(3,ceil(p.thickness/.7));
    const x=vector(voxelFromScanner,mul(p.u,p.width/w));
    const y=vector(voxelFromScanner,mul(p.v,-p.height/h));
    const z=vector(voxelFromScanner,mul(p.n,p.thickness/samps));
    const org=add(point(voxelFromScanner,p.centerPixel(i)),z,(1-samps)/2);
    const data=new Float32Array(w*h);
    for(let s=0;s<samps;s++){
      for(let j=0,k=0;j<h;j++){
        let a=org[0]+j*y[0]+s*z[0],b=org[1]+j*y[1]+s*z[1],c=org[2]+j*y[2]+s*z[2];
        for(let l=0;l<w;l++,k++,a+=x[0],b+=x[1],c+=x[2]){
          if(a<0||a>nx-1||b<0||b>ny-1||c<0||c>nz-1)continue;
          const ia=min(a|0,nx-2),ib=min(b|0,ny-2),ic=min(c|0,nz-2);
          const u=a-ia,v=b-ib,t=c-ic,idx=ia+nx*ib+xy*ic,q=idx+xy;
          const m0=raw[idx]*(1-u)+raw[idx+1]*u,m1=raw[idx+nx]*(1-u)+raw[idx+nx+1]*u;
          const m2=raw[q]*(1-u)+raw[q+1]*u,m3=raw[q+nx]*(1-u)+raw[q+nx+1]*u;
          data[k]+=((m0*(1-v)+m1*v)*(1-t)+(m2*(1-v)+m3*v)*t);
        }
      }
    }
    for(let k=0;k<data.length;k++)data[k]/=samps;
    return {w,h,data};
  }
  // NIfTI-1, float32, sform in virtual scanner RAS. No device DICOM instructions.
  function nifti(p){
    const info=exportPlan(p,p.preview-1);
    const [w,h,d]=info.matrixColumnsRowsSlices;
    const bytes=new ArrayBuffer(352+4*w*h*d),hdr=new DataView(bytes);
    const putI=(i,v)=>hdr.setInt16(i,v,true),putF=(i,v)=>hdr.setFloat32(i,v,true);
    hdr.setInt32(0,348,true);
    [3,w,h,d,1,1,1,1].forEach((a,k)=>putI(40+2*k,a));
    putI(70,16);putI(72,32);
    [1,p.width/w,p.height/h,p.pitch,1,1,1,1].forEach((a,k)=>putF(76+4*k,a));
    putF(108,352);putF(112,1);hdr.setUint8(123,2);putI(254,1);
    info.voxelColumnRowLayerToScannerRAS.slice(0,3).flat().forEach((x,j)=>putF(280+4*j,x));
    new Uint8Array(bytes,148,80).set(new TextEncoder().encode("Atlas MRI - virtual rescan only - no scanner connection"));
    new Uint8Array(bytes,344,4).set([110,43,49,0]);
    return {bytes,w,h,data:new Float32Array(bytes,352)};
  }
  return {add,dot,norm,mul,unit,angle,point,vector,metrics,plan,exportPlan,footprint,line,slice,nifti};
})();
if(typeof module!=="undefined")module.exports=globalThis.ScoutGeometry;

