"use strict";
globalThis.ScoutLive=(()=>{
  const $=id=>document.getElementById(id);
  const mk=(tag,t)=>{const e=document.createElement(tag);e.textContent=t;return e};
  const random=()=>1+crypto.getRandomValues(new Uint32Array(1))[0]%999999999;
  function enable(selected,receive){
    const token=document.querySelector('meta[name="scout-live"]')?.content;
    if(!token||location.hostname!=="127.0.0.1")return;
    $("sample-origin").hidden=true;
    const launch=$("new-pose");launch.hidden=false;
    launch.onclick=()=>{
      const subject=selected(),box=ScoutDetails.open("生成新摆位 · "+subject);
      box.append(mk("p","用新的随机种子为同一受试者生成一次摆位。附加平移小于 0.95 mm，绕虚拟等中心旋转 1° 至 5°。输入 1332 可复现扰动 1。"));
      box.append(mk("p","本机从头模拟三个零点厚层，分别运行 A、C 的三片配准与 B 的全脑配准。当前图谱规划随新姿态更新，固定测试统计不变。"));
      const label=mk("label","随机种子");label.htmlFor="seed";
      const input=document.createElement("input");input.id="seed";input.type="number";input.min=1;
      input.max=999999999;input.step=1;input.required=true;input.value=random();
      const pick=mk("button","换一个");pick.onclick=()=>input.value=random();
      const run=mk("button","运行定位");run.className="main";
      const controls=document.createElement("div");controls.className="actions";
      controls.append(label,input,pick,run);
      const progress=mk("p","仅在本机运行，完成后可同步翻层和导出。");progress.id="live-state";progress.setAttribute("role","status");
      box.append(controls,progress);
      input.onkeydown=e=>{if(e.key==="Enter")run.click()};
      run.onclick=async()=>{
        if(!input.reportValidity())return;
        const seed=Number(input.value);
        const start=performance.now();
        run.disabled=pick.disabled=launch.disabled=input.disabled=true;
        const update=()=>{progress.textContent="本机正在模拟定位像并拟合三种方案，已用 "+Math.round((performance.now()-start)/1000)+" 秒…"};
        update();const clock=setInterval(update,1000);
        try{
          const reply=await fetch("estimate",{method:"POST",headers:{"Content-Type":"application/json","X-Scout-Lab":token},
            body:JSON.stringify({subject,seed}),credentials:"omit"});
          if(!reply.ok)throw Error((await reply.json().catch(()=>({}))).error||"计算失败。请检查本机运行窗口。");
          const pose=await reply.json();
          if(pose.seed!==seed||pose.subject!==subject||pose.scouts?.length!==3)throw Error("返回结果与请求不匹配。");
          if(progress.isConnected&&$("modal").open)$("modal").close();
          receive(pose);
        }catch(e){
          progress.textContent=e.message?"未能更新摆位。"+e.message:"未能更新摆位。请确认本机服务仍在运行。";
        }finally{
          clearInterval(clock);run.disabled=pick.disabled=launch.disabled=input.disabled=false;
        }
      };
    };
  }
  return {enable};
})();

