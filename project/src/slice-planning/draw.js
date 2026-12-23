"use strict";
globalThis.SliceDraw=(()=>{
  const G=globalThis.SliceGeometry, {dot,add,scale}=G;
  const cyan="#58f0dd", amber="#ffc167", lilac="#d3b8ff";
  const W=744,H=706,span=252,unit=W/span;
  function init(canvas,view) {
    canvas.width=W;canvas.height=H;
    const ctx=canvas.getContext("2d");
    const at=(p)=>{
      const diff=add(p,view.org,-1);
      return [W/2+unit*dot(diff,view.r),H/2-unit*dot(diff,view.up)];
    };
    function line(p,q,color,width=2,dash=[],edge=false) {
      ctx.save();ctx.beginPath();ctx.moveTo(...at(p));ctx.lineTo(...at(q));
      ctx.setLineDash(dash);ctx.lineCap="round";
      if(edge){ctx.strokeStyle="rgba(0,9,18,.75)";ctx.lineWidth=width+3;ctx.stroke()}
      ctx.lineWidth=width;ctx.strokeStyle=color;ctx.stroke();ctx.restore();
    }
    function text(s,x,y,color,size=24,align="center"){
      ctx.save();ctx.font="bold "+size+"px Arial, 'Microsoft YaHei', sans-serif";
      ctx.textAlign=align;ctx.textBaseline="middle";ctx.lineJoin="round";
      ctx.lineWidth=6;ctx.strokeStyle="rgba(0,7,14,.90)";ctx.strokeText(s,x,y);
      ctx.fillStyle=color;ctx.fillText(s,x,y);ctx.restore();
    }
    function mark(p,name,dx,dy){
      const [x,y]=at(p);
      ctx.beginPath();ctx.arc(x,y,7,0,Math.PI*2);ctx.fillStyle=amber;ctx.fill();
      ctx.strokeStyle="#201913";ctx.lineWidth=2;ctx.stroke();
      if(name)text(name,x+dx,y+dy,amber,23);
    }
    return {ctx,at,line,text,mark,view};
  }
  // T1 is trilinearly sampled. Categorical labels use nearest neighbours.
  function anatomy(panel,vols,overlay=true) {
    const {ctx,view:{org,r,up}}=panel;
    const {t1,sub}=vols, pic=ctx.createImageData(W,H),rgba=pic.data;
    const nx=182,nxy=182*218;
    panel.hit=0;
    const [x0,y0,z0]=add(add(add(org,[91,126,72]),r,(-W/2+.5)/unit),up,(H/2-.5)/unit);
    const [dx,dy,dz]=scale(r,1/unit),[ax,ay,az]=scale(up,-1/unit);
    for(let j=0,o=0;j<H;j++){
      let x=x0+j*ax,y=y0+j*ay,z=z0+j*az;
      for(let i=0;i<W;i++,x+=dx,y+=dy,z+=dz,o+=4){
        let c=0,roi=false;
        if(x>=0 && y>=0 && z>=0 && x<181 && y<217 && z<181){
          const ix=x|0,iy=y|0,iz=z|0,fx=x-ix,fy=y-iy,fz=z-iz;
          const k=ix+iy*nx+iz*nxy,h=k+nxy;
          const a=(1-fx)*t1[k]+fx*t1[k+1],b=(1-fx)*t1[k+nx]+fx*t1[k+nx+1];
          const c0=(1-fx)*t1[h]+fx*t1[h+1],d=(1-fx)*t1[h+nx]+fx*t1[h+nx+1];
          c=((1-fz)*(a*(1-fy)+b*fy)+fz*(c0*(1-fy)+d*fy))*.937;
          if(overlay||panel.view.kind==="preview"){
            const label=sub[k+Number(fx>=.5)+nx*(fy>=.5)+nxy*(fz>=.5)];
            if(label===9)panel.hit|=1;
            if(label===19)panel.hit|=2;
            roi=overlay&&(label===9||label===19);
          }
        }
        rgba[o]=roi?165+c*.36:4+c;
        rgba[o+1]=roi?43+c*.36:10+c;
        rgba[o+2]=roi?87+c*.36:16+c;
        rgba[o+3]=255;
      }
    }
    ctx.putImageData(pic,0,0);
  }
  function letters(panel,l,r,t,b) {
    const {text,ctx}=panel;
    for(const [s,x,y] of [[l,28,H/2],[r,W-28,H/2],[t,W/2,29],[b,W/2,H-25]])
      text(s,x,y,"#c3cfd6",21);
    ctx.fillStyle="#b6cdd4";ctx.fillRect(29,H-25,20*unit,2.5);
    ctx.fillRect(29,H-29,2,7);ctx.fillRect(29+20*unit,H-29,2,7);
    text("20 mm",30,H-43,"#b6cdd4",18,"left");
  }
  function segments(p,view) {
    const t=dot(p.n,p.box);
    return [G.trace(p,view,t-p.depth/2),G.trace(p,view,t+p.depth/2)];
  }
  function drawStack(panel,p,index,nearby){
    const {view,line}=panel;
    const [a,b]=segments(p,view);
    if(a&&b){
      for(const ends of [a,b,[a[0],b[0]],[a[1],b[1]]])
        line(...ends,"#53cfc9",2.4,[9,7],true);
    }
    if(nearby){
      for(let i=0;i<p.count;i++){
        if(i===index)continue;
        const pts=G.trace(p,view,p.layerT(i));
        if(pts)line(...pts,"rgba(87,235,225,.41)",1.4);
      }
    }
    const pts=G.trace(p,view,p.layerT(index));
    if(pts)line(...pts,cyan,4.5,[],true);
  }
  function drawRef(panel,p,data,side) {
    const {view,line,mark}=panel;
    if(view.kind==="sag"){
      if(p.hip) {
        const center=data.target, e=[0,-Math.cos(p.theta),Math.sin(p.theta)];
        const [lo,hi]=G.support(data.all,e);
        const left=add(center,e,lo-dot(center,e)),right=add(center,e,hi-dot(center,e));
        line(left,right,amber,4,[10,6],true);
        mark(left,"",0,0);mark(right,"",0,0);
      }else{
        const [left,right]=p.pair;
        line(left,right,amber,4,[],true);
        mark(left,p.labels[0],-21,-31);
        mark(right,p.labels[1],21,-31);
      }
    }else if(view.kind==="cor"){
      line([0,-20,-56],[0,-20,83],lilac,3,[10,7],true);
      const left=[-40,-20,-35.5],right=[40,-20,-35.5];
      line(left,right,amber,3.7,[],true);mark(left);mark(right);
    }else {
      line([0,70,-14],[0,-105,-14],lilac,3,[10,7],true);
    }
  }
  function guides(panel,p) {
    const {line}=panel;
    const corners=[[-1,-1],[-1,1],[1,1],[1,-1]].map(([a,b])=>
      add(add(panel.view.org,p.u,a*p.width/2),p.v,b*p.height/2));
    for(let i=0;i<4;i++)line(corners[i],corners[(i+1)%4],"#46978f",2.2);
    line(add(panel.view.org,p.v,-100),add(panel.view.org,p.v,100),lilac,2.5,[9,9],true);
  }
  function render(canvases,vols,data,p,index,{side=0,angle=0,mask=true,nearby=true,landmarks=true}={}){
    const [sag,check]=G.reference(p,data,side,angle);
    const result={org:p.layerCenter(index),r:p.u,up:p.v,kind:"preview"};
    const display=[sag,check,result].map((v,i)=>init(canvases[i],v));
    for(const panel of display){
      anatomy(panel,vols,mask);
      if(panel.view.kind!=="preview"){
        drawStack(panel,p,index,nearby);
        if(landmarks)drawRef(panel,p,data,side);
      }else if(landmarks)guides(panel,p);
    }
    letters(display[0],"A","P","S","I");
    if(check.kind==="ax")letters(display[1],"L","R","A","P");
    else letters(display[1],"L","R","S","I");
    letters(display[2],"L","R",p.cor?"S":"A",p.cor?"I":"P");
    return display;
  }
  return {render,W,H};
})();
if(typeof module!=="undefined")module.exports=globalThis.SliceDraw;
