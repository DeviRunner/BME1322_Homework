"use strict";
// The screen convention follows the source frame, including the sagittal A->P column.
globalThis.ScanScenes=(()=>{
  const G=MRIPlanner,{dot,add,scale}=G;
  const names=["axial","coronal","sagittal"];
  const node=(tag,cls="",value="")=>{
    const el=document.createElement(tag);el.className=cls;el.textContent=value;return el;
  };
  const clamp=(x,l,h)=>Math.min(h,Math.max(l,x));
  const unit=v=>scale(v,1/Math.hypot(...v));
  const column=(m,j)=>m.slice(0,3).map(row=>row[j]);
  function size(canvas){
    const d=Math.min(2.5,window.devicePixelRatio||1);
    const w=Math.round(canvas.clientWidth*d),h=Math.round(canvas.clientHeight*d);
    if(!w||!h)return null;
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
    return {w,h,d,ctx:canvas.getContext("2d")};
  }
  function label(tile,name,oblique=false){
    const title=tile.querySelector(".tile-name"),plane=AtlasVolume.planes[name];
    const text=(oblique?"斜":"")+G.planeLabel[name];
    if(title.firstChild?.textContent===text)return;
    title.replaceChildren(text,node("small","",plane.code));
  }
  function atlasViewer(canvases,move){
    const panels=canvases.map((canvas,i)=>{
      const panel={canvas};
      if(i){
        canvas.title="单击定位到对应层面";
        canvas.addEventListener("click",e=>{
          if(!panel.transform)return;
          const r=canvas.getBoundingClientRect();
          const xyz=StackRender.worldAt(panel.transform,(e.clientX-r.left)*canvas.width/r.width,(e.clientY-r.top)*canvas.height/r.height);
          const p=panel.stack;
          move(p.indexAt(dot(p.n,xyz)));
        });
      }
      return panel;
    });
    return (p,volume,layer,overlay,lines,landmarks)=>{
      const order=[p.plane,...names.filter(n=>n!==p.plane)];
      const view={stack:p,volume:p.referenceVolume||volume,layer,pose:0,overlay,lines,landmarks,eachSlice:true,zoom:false};
      for(const [i,panel] of panels.entries()){
        const s=size(panel.canvas);if(!s)continue;
        panel.name=order[i];panel.stack=p;
        label(panel.canvas.parentElement,panel.name,!i&&G.projected(p.basis));
        panel.transform=StackRender.paint(s.ctx,panel,view,s.w,s.h,s.d);
        if(p.indirect&&overlay)IndirectPlanning.draw(s.ctx,panel.transform,p.indirect,s.d);
      }
    };
  }
  // Project the actual eight corners of the finite, oblique slice package.
  function hull(points){
    const ordered=points.slice().sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
    const chain=list=>{
      const h=[];
      for(const p of list){
        while(h.length>1&&cross(h.at(-2),h.at(-1),p)<=0)h.pop();
        h.push(p);
      }
      h.pop();return h;
    };
    return chain(ordered).concat(chain(ordered.reverse()));
  }
  function scoutGeometry(frame,count,stack){
    const col=column(frame,0),row=column(frame,1),topLeft=column(frame,3);
    const org=add(add(topLeft,col,(count-1)/2),row,(count-1)/2);
    const r=unit(col),up=scale(unit(row),-1);
    const ref={org,r,up};
    const project=xyz=>StackRender.project(ref,xyz);
    const width=count*Math.hypot(...col),height=count*Math.hypot(...row);
    if(!stack)return {width,height};
    const {screenRight:u,screenUp:v,sliceDirection:n,fov,centerRAS:box}=stack;
    const p={u,v,n,box,width:fov[0],height:fov[1]};
    const corners=[];
    for(const sx of [-1,1])for(const sy of [-1,1])for(const sz of [-1,1]){
      const pt=add(add(add(box,u,sx*fov[0]/2),v,sy*fov[1]/2),n,sz*stack.count*stack.thickness/2);
      corners.push(project(pt));
    }
    const lines=stack.slices.map(s=>{
      const ends=StackRender.trace(p,ref,dot(n,s.centerRAS));
      return ends?ends.map(project):null;
    });
    const center=project(stack.slices[stack.preview-1].centerRAS);
    return {width,height,boundary:hull(corners),center,lines};
  }
  function waitingPlane(i){
    const polygons=["M9 60 62 34 115 60 62 86Z","M9 34 62 8 62 69 9 95Z","M62 8 115 34 115 95 62 69Z"];
    return `<svg viewBox="0 0 124 130" fill="none" stroke-linejoin="round" aria-hidden="true">
      <path d="M9 34 62 8 115 34 115 95 62 121 9 95ZM9 34 62 60 115 34M62 60V121" stroke="#416178"/>
      <path d="M9 95 62 69 115 95M62 69V8" stroke="#456176" stroke-dasharray="3 4"/>
      <path d="${polygons[i]}" transform="${["translate(0,4.5)","translate(26.5,13)","translate(-26.5,13)"][i]}" fill="#56dacb" fill-opacity=".23" stroke="#59dbc7" stroke-width="1.35"/>
    </svg>`;
  }
  function scoutViewer(mount,move){
    const panels=names.map((name,i)=>{
      const tile=node("div","tile"),canvas=node("canvas"),wait=node("div","waiting");
      wait.innerHTML=waitingPlane(i);wait.append(node("span","","等待采集"));
      canvas.setAttribute("aria-label",G.planeLabel[name]+"定位像");
      tile.append(node("div","tile-name"),canvas,wait);mount.append(tile);label(tile,name);
      const panel={canvas,wait,name};
      canvas.onclick=e=>{
        if(!panel.pick)return;
        const {ox,oy,mm,lines}=panel.pick;
        const x=(e.offsetX-ox)/mm,y=(oy-e.offsetY)/mm;
        let selected=-1,nearest=10/mm;
        lines.forEach((seg,i)=>{
          if(!seg)return;
          const [[x0,y0],[x1,y1]]=seg,dx=x1-x0,dy=y1-y0;
          const t=clamp(((x-x0)*dx+(y-y0)*dy)/(dx*dx+dy*dy),0,1);
          const distance=Math.hypot(x-x0-dx*t,y-y0-dy*t);
          if(distance<nearest){nearest=distance;selected=i}
        });
        if(selected!==-1)move(selected);
      };
      return panel;
    });
    return (packet,plan,layer,visible)=>{
      panels.forEach((panel,i)=>{
        const {canvas,wait,name}=panel;
        wait.hidden=!!packet;canvas.hidden=!packet;
        panel.pick=null;
        if(!packet){panel.frame=panel.stack=panel.geom=null;return}
        const dims=size(canvas);if(!dims)return;
        const {w,h,d,ctx}=dims,W=w/d,H=h/d;
        const frame=packet.frames[i],stack=plan?.stack;
        if(panel.frame!==frame||panel.stack!==stack){
          panel.geom=scoutGeometry(frame,packet.size,stack);
          panel.frame=frame;panel.stack=stack;
        }
        const {width,height,boundary=[],center,lines}=panel.geom;
        const X=Math.max(width/2,...boundary.map(p=>Math.abs(p[0])+2));
        const Y=Math.max(height/2,...boundary.map(p=>Math.abs(p[1])+2));
        const small=W<270||H<270,top=small?24:36,bot=small?15:24,pad=small?13:21;
        const ox=W*.5,oy=(H+top-bot)*.5,mm=Math.min((W-2*pad)/(2*X),(H-top-bot)/(2*Y));
        if(mm<=0)return;
        ctx.setTransform(d,0,0,d,0,0);
        ctx.fillStyle="#05080c";ctx.fillRect(0,0,W,H);
        const pos=([x,y])=>[ox+x*mm,oy-y*mm];
        const left=ox-width*mm/2,y0=oy-height*mm/2;
        if(visible&&lines?.some(Boolean))panel.pick={ox,oy,mm,lines};
        canvas.style.cursor=panel.pick?"crosshair":"default";
        canvas.title=panel.pick?"单击交线查看对应层面":"";
        ctx.imageSmoothingQuality="high";
        ctx.drawImage(packet.imageNodes[i],left,y0,width*mm,height*mm);
        if(stack&&visible){
          ctx.save();
          ctx.lineJoin="round";
          ctx.beginPath();boundary.forEach((p,j)=>j?ctx.lineTo(...pos(p)):ctx.moveTo(...pos(p)));ctx.closePath();
          ctx.setLineDash([5,4]);ctx.strokeStyle="#a4d1ff";ctx.lineWidth=1.35;ctx.stroke();
          ctx.setLineDash([]);
          // An intersection can only be shown inside the measured localizer FOV.
          ctx.beginPath();ctx.rect(left,y0,width*mm,height*mm);ctx.clip();
          function stroke(ends,color,weight){
            ctx.beginPath();ctx.moveTo(...pos(ends[0]));ctx.lineTo(...pos(ends[1]));
            ctx.lineWidth=weight;ctx.strokeStyle=color;ctx.stroke();
          }
          const alpha=clamp(mm*stack.thickness*.102,.16,.47);
          for(const [j,ends] of lines.entries()){
            if(j!==layer&&ends)stroke(ends,`rgba(100,239,217,${alpha})`,.86);
          }
          if(lines[layer]){
            stroke(lines[layer],"#001b20bb",3.6);stroke(lines[layer],"#58ffe1",1.8);
          }
          ctx.restore();
          const [cx,cy]=pos(center);
          ctx.beginPath();ctx.arc(cx,cy,small?3.2:4.2,0,2*Math.PI);ctx.fillStyle="#feca6c";ctx.fill();
          ctx.strokeStyle="#301c08";ctx.lineWidth=1.3;ctx.stroke();
        }
        const letters=AtlasVolume.planes[name].letters;
        const positions=[[pad*.53,oy],[W-pad*.53,oy],[ox,top-9],[ox,H-bot*.51]];
        ctx.fillStyle="#aec1d2";ctx.font=`600 ${small?10:12}px Consolas,monospace`;ctx.textAlign="center";ctx.textBaseline="middle";
        letters.forEach((s,j)=>ctx.fillText(s,...positions[j]));
      });
    };
  }
  // Pixels arrive as [slice, row, column], already aligned with the planner's screen axes.
  function put(canvas,pixels,stack,i,lut){
    const [w,h]=stack.matrixColumnsRowsSlices;
    if(canvas.width!==w)canvas.width=w;
    if(canvas.height!==h)canvas.height=h;
    const ctx=canvas.getContext("2d"),imageData=ctx.createImageData(w,h),rgba=imageData.data;
    for(let j=0,o=i*w*h;j<rgba.length;j+=4){
      const val=lut[pixels[o++]];
      rgba[j]=rgba[j+1]=rgba[j+2]=val;rgba[j+3]=255;
    }
    ctx.putImageData(imageData,0,0);
  }
  function orientation(vec){
    const axis=vec.map(Math.abs).indexOf(Math.max(...vec.map(Math.abs)));
    return (vec[axis]>0?"RAS":"LPI")[axis];
  }
  function filmViewer(view,canvas,film,move){
    const el=id=>document.getElementById(id);
    const indexLabel=el("current-layer"),bar=el("scale"),labels=el("orientation");
    return (pixels,stack,layer,brightness,contrast)=>{
      const lut=Uint8ClampedArray.from({length:256},(_,i)=>(i-127.5)*contrast/100+127.5+brightness);
      const [fw,fh]=stack.fov;
      const mm=Math.max(.2,Math.min((view.clientWidth-54)/fw,(view.clientHeight-50)/fh));
      canvas.style.width=fw*mm+"px";canvas.style.height=fh*mm+"px";
      put(canvas,pixels,stack,layer,lut);
      const length=mm*20>view.clientWidth*.23?10:20;
      bar.textContent=length+" mm";bar.style.width=length*mm+"px";
      indexLabel.textContent=String(layer+1).padStart(2,"0")+" / "+String(stack.count).padStart(2,"0");
      const {screenRight:r,screenUp:u}=stack;
      const estimate=el("result-point");
      estimate.hidden=!stack.indirect||layer+1!==stack.preview||!el("show-estimate").checked;
      if(!estimate.hidden){
        const d=add(stack.indirect.estimatedPointRAS,stack.slices[layer].centerRAS,-1);
        estimate.style.left=view.clientWidth/2+mm*dot(d,r)+"px";
        estimate.style.top=view.clientHeight/2-mm*dot(d,u)+"px";
      }
      labels.replaceChildren(...[scale(r,-1),r,u,scale(u,-1)].map(x=>node("span","",orientation(x))));
      const num=Math.min(stack.count,film.clientWidth>850?9:film.clientWidth>540?7:5);
      const first=clamp(layer-Math.floor(num*.5),0,stack.count-num);
      if(film.childElementCount!==num){
        film.replaceChildren();
        for(let j=0;j<num;j++){
          const btn=node("button");btn.append(node("canvas"),node("span"));
          btn.onclick=()=>move(Number(btn.value));film.append(btn);
        }
      }
      for(let j=0;j<num;j++){
        const button=film.children[j],i=first+j;
        button.value=i;button.setAttribute("aria-pressed",String(i===layer));
        button.setAttribute("aria-label",`第 ${i+1} 层`);
        button.lastChild.textContent=i+1;
        put(button.firstChild,pixels,stack,i,lut);
      }
    };
  }
  return {node,clamp,atlasViewer,scoutViewer,filmViewer,scoutGeometry,orientation};
})();
