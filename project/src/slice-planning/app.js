"use strict";
(async function(){
  const $=id=>document.getElementById(id);
  const say=(id,str)=>{$(id).textContent=str};
  const buttons=Array.from(document.querySelectorAll("[data-key]"));
  const canvases=["sag","check","preview"].map($);
  function error(e){say("hint1","模板未载入。请用新版 Chrome 或 Edge 打开完整的 HTML 文件。");say("hint2",String(e.message||e));document.body.dataset.status="error"}
  try{
    const G=SliceGeometry;
    async function unpack(b64){
      const compressed=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
      const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream("gzip"));
      const out=new Uint8Array(await new Response(stream).arrayBuffer());
      if(out.length!==182*218*182)throw Error("体素数量不符");
      return out;
    }
    const [t1,sub]=await Promise.all([unpack(SOURCE.t1),unpack(SOURCE.sub)]);
    const data=G.derive(sub,SOURCE.brain);
    const vols={t1,sub};
    const f=t=>G.deg(t).toFixed(1)+"°";
    const step=$("step");
    let plan,i,side=0,oblique=false,frame;
    const after=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(draw)};
    function draw(){
      const special=plan.hip,cor=plan.cor,cc=plan.key==="callosal";
      const s=side?"右":"左";
      $("side").hidden=!special;
      say("xnote",special?"X = "+data.sides[side].x:"X = 0");
      say("side","换看"+(side?"左":"右")+"侧");
      say("roll",oblique?"还原参考图":cor?"模拟转头 10°":"模拟侧倾 10°");
      $("roll").setAttribute("aria-pressed",String(oblique));
      say("name1",special?s+"旁矢状位":"正中矢状位");
      say("name2",cor?"横断位校正":"冠状位校正");
      say("name3",cor?"斜冠状位预览":special?"斜横断位预览":"横断位预览");
      say("hint1",special?
        "在显示海马的旁矢状层，切片线"+(cor?"垂直":"平行")+"于海马长轴。两侧共用一个拟合方向。":
        cc?"前后缘为模板目测示意点。切片平行于两点连线，端点定义会影响结果。":
        "前连合和后连合的中心确定方向。每一层都平行于这条线，不必穿过两点。");
      say("hint2",cor?"定位线与大脑纵裂垂直。沿长轴从前向后浏览，检查海马头、体和尾。":
        "切片线平行于双侧颞叶底部连线。检查层组纵轴是否顺着大脑纵裂。");
      const views=SliceDraw.render(canvases,vols,data,plan,i,{side,angle:oblique?10:0,mask:$("overlay").checked,nearby:$("slices").checked,landmarks:$("marks").checked});
      const hit=views[2].hit;
      say("hint3",!hit?"当前层未穿过海马标签。回到海马层或拖动滑块至粉色区段。":
        cor?"当前层穿过"+(["","左侧","右侧","双侧"][hit])+"海马。浏览相邻层，比较前、中、后部的短轴切面。":
        special?"沿海马长轴观察。下方粉色区段标出含海马标签体素中心的层。":
        "保持全脑方向，预览经过海马的层面。框内前后轴应与大脑纵裂同向。");
      say("idx",String(i+1).padStart(2,"0")+" / "+plan.count);
      say("pos","第 "+(i+1)+" / "+plan.count+" 层");
      say("policy",cc?"全脑覆盖 · 胼胝体前后缘示意":special?
        (cor?"专项覆盖 · 海马短轴":"专项覆盖 · 海马长轴"):"全脑覆盖 · AC–PC 中心连线");
      say("conclusion",cc?"此例与 AC–PC 相差 "+f(Math.abs(plan.theta-data.ac))+"。膝部与压部的下缘连线另有定义，做随访比较时应固定取点方式。":special?
        "本模板的海马长轴比 AC–PC 多倾斜 "+f(data.theta-data.ac)+"。"+(cor?"层组沿长轴展开，每一层都与长轴正交。":"层组沿短轴展开，平行长轴的层可以看见更长的海马。"):
        "海马决定先看哪一层，全脑协议决定整组切片的角度和范围。切换到海马斜横断位，比较同一结构的显示长度。");
      say("angleLabel",special?"海马长轴倾角":"基线倾角");
      say("angle",f(plan.theta));
      say("dims",plan.count+" × "+plan.thickness+" mm");
      say("depth",plan.depth+" mm");
      say("note","本例按模板水平线量角，层组取 220 × 220 mm 视野、零间隔和两端各至少 3 mm 留边。"+(special?"海马方向由分割估计。":"全脑范围按模板脑掩膜估计。")+
      (oblique?"第二幅图额外旋转 10°，仅展示相对方向。":"")+"这些数值仅用于演示。");
      step.value=i+1;step.setAttribute("aria-valuetext",$("pos").textContent);
      $("prev").disabled=i===0;$("next").disabled=i===plan.count-1;
      document.body.dataset.status="ready";
    }
    function choose(key){
      plan=G.make(data,key);i=plan.home;step.max=plan.count;
      for(const b of buttons)b.setAttribute("aria-pressed",String(b.dataset.key===key));
      const first=plan.histogram.findIndex(Boolean), last=plan.histogram.findLastIndex(Boolean);
      const lo=Math.max(0,(first-.5)/(plan.count-1)),hi=Math.min(1,(last+.5)/(plan.count-1));
      const band=$("roiBand");
      band.style.left="calc("+lo*100+"% + "+(8-16*lo)+"px)";
      band.style.width="calc("+((hi-lo)*100)+"% - "+((hi-lo)*16)+"px)";
      draw();
    }
    function jump(next){
      i=Math.max(0,Math.min(plan.count-1,next));
      step.value=i+1;after();
    }
    buttons.forEach(b=>b.addEventListener("click",()=>choose(b.dataset.key)));
    step.addEventListener("input",()=>jump(+step.value-1));
    $("prev").onclick=()=>jump(i-1);$("next").onclick=()=>jump(i+1);
    $("reset").onclick=()=>jump(plan.home);
    $("side").onclick=()=>{side=1-side;after()};
    $("roll").onclick=()=>{oblique=!oblique;after()};
    for(const id of ["marks","slices","overlay"])$(id).onchange=after;
    const key=location.hash.slice(1);
    choose(Object.hasOwn(G.items,key)?key:"acpc");
  } catch(e){error(e)}
})();
