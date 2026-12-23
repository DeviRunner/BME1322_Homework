"use strict";
globalThis.ScoutDisplay=(()=>{
  const G=ScoutGeometry;
  const $=id=>document.getElementById(id);
  const ink=["#6bf5d2","#ffbd72"],origin=[0,0,0],half=120.75;
  const frames=[
    [[1,0,0],[0,1,0]],[[1,0,0],[0,0,1]],[[0,-1,0],[0,0,1]]
  ];
  const planes=["横断","冠状","矢状"];
  const labels=a=>{
    const k=a.map(Math.abs).indexOf(Math.max(...a.map(Math.abs)));
    return a[k]>0?"RAS"[k]:"LPI"[k];
  };
  const opposite=a=>labels(G.mul(a,-1));
  function decode(s){
    if(Uint8Array.fromBase64)return Uint8Array.fromBase64(s);
    const len=s.length/4*3-(s.endsWith("==")?2:s.endsWith("=")?1:0);
    const bytes=new Uint8Array(len);
    for(let i=0,n=0;i<s.length;i+=131072){
      const str=atob(s.slice(i,i+131072));
      for(let j=0;j<str.length;j++)bytes[n++]=str.charCodeAt(j);
    }
    return bytes;
  }
  async function decompress(subject,checksum,b64){
    const info=LAB.cases[subject];
    if(!info||info.md5!==checksum)throw Error("源影像与配准记录不匹配。");
    if(!globalThis.DecompressionStream)throw Error("请使用支持本地 Gzip 解压的新版浏览器。");
    const input=new Blob([decode(b64)]).stream().pipeThrough(new DecompressionStream("gzip"));
    const buf=await new Response(input).arrayBuffer();
    const view=new DataView(buf);
    const offset=view.getFloat32(108,true),length=info.shape.reduce((a,b)=>a*b);
    if(view.getInt32(0,true)!==348||view.getInt16(70,true)!==4||view.getInt16(72,true)!==16||
      offset!==352||!info.shape.every((v,i)=>view.getInt16(42+2*i,true)===v)||buf.byteLength<offset+length*2)
      throw Error("NIfTI 体数据不完整。");
    return {id:subject,data:new Int16Array(buf,offset,length),shape:info.shape,window:info.window};
  }
  const loading=new Map();
  globalThis.receiveVolume=(id,checksum,b64)=>{
    const job=loading.get(id);
    if(job){
      job.started=true;
      decompress(id,checksum,b64).then(job.resolve,job.reject);
    }
  };
  function load(id){
    if(loading.has(id))return loading.get(id).promise;
    if(!LAB.subjects.includes(id))throw Error("未知样本");
    const job={started:false};
    const script=document.createElement("script");
    job.promise=new Promise((resolve,reject)=>{job.resolve=resolve;job.reject=reject})
      .finally(()=>{loading.delete(id);script.remove()});
    loading.set(id,job);
    script.src="assets/volumes/"+id+".js";
    script.onload=()=>{if(!job.started)job.reject(Error("影像文件标识不匹配。"))};
    script.onerror=()=>job.reject(Error("缺少 "+id+" 体数据。请保留 assets/volumes 目录或运行 build_viewer.py。"));
    document.head.append(script);
    return job.promise;
  }
  function raster(a,w,h,scale=1){
    const canvas=document.createElement("canvas");
    canvas.width=w;canvas.height=h;
    const c=canvas.getContext("2d"),pix=c.createImageData(w,h);
    for(let j=0,k=0;j<a.length;j++,k+=4){
      const gray=a[j]*scale;
      pix.data[k]=gray;pix.data[k+1]=gray;pix.data[k+2]=gray;pix.data[k+3]=255;
    }
    c.putImageData(pix,0,0);
    return canvas;
  }
  function map(canvas,xmm,ymm){
    const ratio=Math.min(2.5,window.devicePixelRatio||1),w=canvas.clientWidth,h=canvas.clientHeight;
    const scale=Math.min(w/xmm,h/ymm),mx=w/2,my=h/2;
    canvas.width=Math.max(1,Math.round(w*ratio));
    canvas.height=Math.max(1,Math.round(h*ratio));
    const c=canvas.getContext("2d");
    c.setTransform(ratio,0,0,ratio,0,0);
    c.fillStyle="#020305";c.fillRect(0,0,w,h);
    c.imageSmoothingEnabled=true;
    c.imageSmoothingQuality="high";
    const xy=a=>[mx+scale*a[0],my-scale*a[1]];
    const draw=image=>c.drawImage(image,mx-scale*xmm/2,my-scale*ymm/2,xmm*scale,ymm*scale);
    const axes=(right,up)=>{
      if(w<130||h<110)return;
      c.save();
      c.font="600 "+(h>210?12:10)+"px Consolas,monospace";
      c.fillStyle="#a1b4c8";c.textAlign="center";c.textBaseline="middle";
      c.shadowBlur=3;c.shadowColor="#000";
      c.fillText(opposite(right),11,my);c.fillText(labels(right),w-11,my);
      c.fillText(labels(up),mx,12);
      if(!canvas.id.startsWith("slice")||w>400)c.fillText(opposite(up),mx,h-12);
      c.restore();
    };
    return {c,xy,draw,axes,scale,mx,my};
  }
  function outline(m,poly,color,thickness,opacity,dashed=false,close=false){
    if(poly.length<2)return;
    const c=m.c;
    c.save();c.lineWidth=thickness;c.strokeStyle=color;c.globalAlpha=opacity;
    c.setLineDash(dashed?[6,4]:[]);
    c.beginPath();c.moveTo(...m.xy(poly[0]));
    for(let i=1;i<poly.length;i++)c.lineTo(...m.xy(poly[i]));
    if(close)c.closePath();c.stroke();c.restore();
  }
  let savedPose,scouts;
  function drawScouts(pose,plans,index,enabled,every){
    if(savedPose!==pose){
      scouts=pose.scouts.map(s=>raster(decode(s),161,161));
      savedPose=pose;
    }
    frames.forEach(([r,up],k)=>{
      const canvas=$("sc"+k),m=map(canvas,half*2,half*2);
      m.draw(scouts[k]);
      const seen=[];
      if(enabled){
        const polygons=plans.map(p=>G.footprint(p,origin,r,up,half));
        plans.forEach((p,i)=>{
          const poly=polygons[i];
          outline(m,poly,ink[i],1.1,.67,i===1,true);
          if(every){
            for(let j=0;j<p.count;j++){
              if(j!==index)outline(m,G.line(p,origin,r,up,poly,j),ink[i],.75,.29,i===1);
            }
          }
          const line=G.line(p,origin,r,up,poly,index);
          seen.push(line.length>=2);
          outline(m,line,"#020608",3.7,.62,i===1);
          outline(m,line,ink[i],1.9,1,i===1);
        });
      }
      canvas.parentNode.querySelector(".note").textContent=enabled&&!seen.some(Boolean)?"当前层无交线":"";
      canvas.title=planes[k]+"位零点定位像。单击跳到左侧方案中距离该点最近的层。";
      m.axes(r,up);
    });
  }
  function pick(canvas,k,event,p){
    const rect=canvas.getBoundingClientRect();
    const scale=Math.min(rect.width,rect.height)/(half*2);
    const x=(event.clientX-rect.left-rect.width/2)/scale;
    const y=(rect.top+rect.height/2-event.clientY)/scale;
    if(Math.max(Math.abs(x),Math.abs(y))>half)return null;
    const [r,up]=frames[k];
    const pt=G.add(G.mul(r,x),up,y);
    return Math.round((G.dot(pt,p.n)-p.layerT(0))/p.pitch);
  }
  function drawSlices(images,plans,level){
    plans.forEach((p,i)=>{
      const m=map($("slice"+i),p.width,p.height);
      if(!images)return;
      const a=images[i];m.draw(raster(a.data,a.w,a.h,255/level));m.axes(p.u,p.v);
    });
  }
  return {load,decode,decompress,drawSlices,drawScouts,pick};
})();

