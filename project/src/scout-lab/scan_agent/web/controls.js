"use strict";
globalThis.ScanControls=(()=>{
  const {node,clamp}=ScanScenes;
  const $=id=>document.getElementById(id);
  const paths={
    local:"M3 4h18v13H3zM8 21h8m-4-4v4",
    settings:"M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    help:"M9 9a3 3 0 1 1 4.5 2.6Q12 12.4 12 14M12 17h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
    plus:"M5 12h14M12 5v14",x:"M5 5l14 14M5 19 19 5",check:"M4 12l5 5L20 6",
    mic:"M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6",
    book:"M12 6C10 4 6 3 2 4v15c4-1 8 0 10 2 2-2 6-3 10-2V4c-4-1-8 0-10 2v15",
    spark:"m10 4 1.8 5.2L17 11l-5.2 1.8L10 19l-1.8-6.2L2 11l6.2-1.8L10 4ZM19 2v5m-2.5-2.5h5M19 16v5m-2.5-2.5h5",
    right:"M4 12h16m-7-7 7 7-7 7",back:"M20 12H4m7-7-7 7 7 7",enter:"M6 18 18 6M6 6h12v12",
    up:"M15 5l-7 7 7 7",down:"M9 5l7 7-7 7",
    rotate:"M3 10a9 9 0 0 1 15-5l3 3m0-5v5h-5M21 14A9 9 0 0 1 6 19l-3-3m0 5v-5h5",
    pulse:"M1 12h5L10 3l4 18 4-12 2 3h3",
    focus:"M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3m0 8v3a2 2 0 0 1-2 2h-3m-8 0H5a2 2 0 0 1-2-2v-3M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
    layers:"m2 7 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5",
    undo:"M4 10a8.3 8.3 0 1 1 1 7m-1-7V4m0 6h6",
    scan:"M3 8V4h5m8 0h5v4m0 8v4h-5m-8 0H3v-4M2 12h20M7 8h10M7 16h10",
    play:"M6 4v16l14-8Z",pause:"M7 4h2v16H7zM15 4h2v16h-2z",stop:"M5 5h14v14H5z",
    maximize:"M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6",minimize:"M9 3v6H3m12-6v6h6m0 6h-6v6M3 15h6v6",
    image:"M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2M3 17l5-5 4 4 4-6 5 6M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0",
    download:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    file:"M5 2h9l5 5v15H5zM14 2v6h5m-10 5h6m-6 4h6",
    search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
    message:"M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H9l-6 4V7a3 3 0 0 1 3-3M8 9h8m-8 4h5",
    target:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0M12 12h.1"
  };
  function icon(name){
    const el=node("i");el.dataset.i=name;el.setAttribute("aria-hidden","true");
    el.innerHTML=`<svg viewBox="0 0 24 24"><path d="${paths[name]}"></path></svg>`;
    return el;
  }
  document.querySelectorAll("i[data-i]").forEach(el=>el.replaceWith(icon(el.dataset.i)));
  const text=(id,value)=>{$(id).textContent=value};
  const message=(id,value)=>{text(id,value||"");$(id).hidden=!value};
  const action=(id,fn)=>$(id).addEventListener("click",fn);
  const status=(id,label,img)=>$(id).replaceChildren(icon(img),label);
  let toastID;
  function toast(msg){
    clearTimeout(toastID);message("toast",msg);toastID=setTimeout(()=>message("toast",""),5000);
  }
  function steps(step){
    for(const el of document.querySelectorAll("#steps span")){
      const i=Number(el.dataset.step);
      el.classList.toggle("done",i<step);
      if(i===step)el.setAttribute("aria-current","step");else el.removeAttribute("aria-current");
      el.firstElementChild.replaceChildren(i<step?icon("check"):String(i));
    }
  }
  function params(id,rows,vertical=false){
    $(id).replaceChildren(...rows.map(([k,v])=>{
      const cell=node(vertical?"div":"span",vertical?"param":"",k);cell.append(node("strong","",v));return cell;
    }));
  }
  function layerControl(id,render,halt){
    const el=$(id+"-nav");
    const button=(name,title,action)=>{
      const b=node("button","icon-btn");b.title=title;b.setAttribute("aria-label",title);
      b.append(icon(name));b.onclick=action;return b;
    };
    let layer=0,home=0,count=1;
    const prev=button("up","上一层",()=>move(layer-1));
    const next=button("down","下一层",()=>move(layer+1));
    const number=node("output");
    const range=node("input");range.type="range";range.min=1;range.step=1;range.id=id+"-range";
    range.setAttribute("aria-label","浏览切片");number.setAttribute("for",range.id);
    range.oninput=()=>move(Number(range.value)-1);
    const reset=node("button","plain","推荐层");reset.prepend(icon("target"));reset.onclick=()=>move(home);
    el.append(prev,number,next,range,reset);
    function update(){
      prev.disabled=layer===0;next.disabled=layer===count-1;
      range.max=count;range.value=layer+1;range.disabled=count<=1;
      number.replaceChildren(node("b","",layer+1)," / "+count);
      range.setAttribute("aria-valuetext",`第 ${layer+1} 层，共 ${count} 层`);
      reset.title="回到第 "+(home+1)+" 层";
    }
    function move(index,automatic=false){
      if(!automatic)halt?.();
      layer=clamp(index,0,count-1);update();render();
    }
    function set(num,recommended){
      count=num;home=layer=clamp(recommended,0,count-1);update();
    }
    let wheelTime=-Infinity;
    const area=$({a:"atlas-tiles",s:"s-tiles",r:"output-view"}[id]);
    area.addEventListener("wheel",e=>{
      if(el.hidden||count<2||e.ctrlKey||!e.deltaY||e.shiftKey)return;
      const step=Math.sign(e.deltaY);
      if(layer+step<0||layer+step>=count)return;
      e.preventDefault();
      if(e.timeStamp-wheelTime<65)return;
      wheelTime=e.timeStamp;move(layer+step);
    },{passive:false});
    return {move,set,get index(){return layer},get count(){return count}};
  }
  function dialogs(){
    for(const d of document.querySelectorAll("dialog")){
      d.querySelectorAll("[data-close]").forEach(b=>b.onclick=()=>d.close());
      d.addEventListener("click",e=>{
        if(e.target!==d)return;
        const r=d.getBoundingClientRect();
        if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close();
      });
    }
    action("help-open",()=>$("help").showModal());
  }
  function feedback(msg,live=false){
    $("feedback").classList.toggle("live",live);message("feedback",msg);
  }
  const examples=[
    ["我想看海马","我需要左侧丘脑的冠状位信息，层厚两毫米","只看脑干"],
    ["我想研究脑脊液与静脉窦的引流关系","观察松果体，矢状位，层厚 1 mm","采集全脑矢状位，层厚 3 mm"],
    ["我想研究褪黑素分泌，应该看哪里？","利用双侧丘脑定位第三脑室","观察第四脑室，矢状位"],
    ["我想研究空间记忆，应该观察哪里？","扫描双侧侧脑室，层厚 2 mm","观察上矢状窦附近的结构"],
    ["恐惧情绪与哪些脑区有关？","观察左侧海马，冠状位，层厚 2 mm","全脑横断位，平行于胼胝体前后缘"],
    ["听觉加工涉及哪个脑区？","观察双侧尾状核，横断位","沿中线查看胼胝体"],
    ["我想研究手指运动的神经基础","扫描右侧杏仁核，冠状位","观察小脑蚓部，矢状位，层厚 2 mm"]
  ];
  function editor(submit,preview){
    const input=$("request");
    let mic=null,group=0,listening=false,previewTimer=0;
    const stopPreview=()=>clearTimeout(previewTimer);
    function release(){
      stopPreview();
      mic?.abort();mic=null;listening=false;
      $("mic").classList.remove("active");$("mic").setAttribute("aria-pressed","false");
      $("mic").replaceChildren(icon("mic"),node("span","","语音"));
      $("mic").title="普通话语音输入";$("mic").setAttribute("aria-label",$("mic").title);
      input.readOnly=false;
    }
    function fill(q,heard=null){
      release();input.value=q;feedback("");input.focus();input.setSelectionRange(q.length,q.length);
      if(q)preview(heard);
    }
    function soon(e){
      stopPreview();feedback("");
      if(!e.isComposing&&input.value.trim())previewTimer=setTimeout(()=>preview(null),380);
    }
    input.addEventListener("input",soon);
    input.addEventListener("compositionstart",stopPreview);
    input.addEventListener("compositionend",soon);
    input.addEventListener("keydown",e=>{
      if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){
        e.preventDefault();if(!mic)submit(false);
      }
    });
    action("mic",()=>{
      stopPreview();
      if(mic){
        if(listening)mic.stop();else{release();feedback("")}
        return;
      }
      $("mic").classList.add("active");$("mic").setAttribute("aria-pressed","true");
      $("mic").replaceChildren(icon("stop"),node("span","","结束"));
      $("mic").title="结束语音输入";$("mic").setAttribute("aria-label",$("mic").title);
      input.readOnly=true;
      const speech=new AtlasSpeech.Utterance((msg,state)=>{
        if(mic!==speech)return;
        listening=state==="listening";
        feedback(listening?"正在聆听，请说出研究问题或脑区。说完后会自动转写。":msg,true);
      },result=>{
        if(mic!==speech)return;
        fill(result.text,result);
      },err=>{if(mic===speech){release();feedback(err)}});
      mic=speech;speech.start();
    });
    function list(){
      $("examples").replaceChildren(...examples[group].map((q,i)=>{
        const b=node("button");b.append(icon(["message","focus","layers"][i]),q,icon("enter"));
        b.onclick=()=>fill(q);return b;
      }));
    }
    action("shuffle",()=>{group=(group+1)%examples.length;list()});list();
    function catalog(){
      const q=$("query").value.toLowerCase().replace(/\s/g,"");
      const all=[{name:"全脑",english:"Whole brain",aliases:["全脑","whole brain","全颅"]},...Anatomy.regions];
      const matches=all.filter(r=>r.aliases.some(s=>s.toLowerCase().replace(/\s/g,"").includes(q)));
      const mount=$("regions");
      mount.replaceChildren(...matches.map(r=>{
        const btn=node("button"),title=node("span","",r.name);
        title.append(node("small","",r.english+(r.source==="reference"?" · 中线参考":r.source==="indirect"?" · 间接定位":"")));
        btn.append(title,icon("right"));btn.onclick=()=>{$("catalog").close();fill("观察"+r.name)};
        return btn;
      }));
      if(!matches.length)mount.append(node("p","search-empty","没有对应的结构，请尝试其他名称。"));
      mount.scrollTop=0;
    }
    $("query").oninput=catalog;
    action("catalog-open",()=>{release();feedback("");$("query").value="";catalog();$("catalog").showModal();$("query").focus()});
    let preferred=null;
    function showPlane(plane){
      if(!MRIPlanner.planeLabel[plane])return;
      const img=$("anatomy-demo");
      if(img.dataset.cut!==plane){
        img.dataset.cut=plane;img.src="/"+plane+".webp";
        img.alt="标准图谱三维"+MRIPlanner.planeLabel[plane]+"示意图";
        text("hero-caption",plane.toUpperCase());
      }
    }
    function prefer(plane){
      preferred=MRIPlanner.planeLabel[plane]?plane:null;
      for(const x of $("sample-planes").children)x.setAttribute("aria-pressed",String(x.dataset.sample===(preferred||"auto")));
      showPlane(preferred||"axial");
      if(!mic){stopPreview();feedback("");preview(null)}
    }
    for(const b of $("sample-planes").children)b.onclick=()=>prefer(b.dataset.sample);
    for(const id of ["start","auto"])action(id,()=>{
      if(mic){feedback("请先结束语音输入，确认转写内容。");return}
      submit(id==="auto");
    });
    return {release,fill,stopPreview,showPlane,prefer,get preferred(){return preferred}};
  }
  return {$,text,message,action,status,icon,toast,params,steps,layerControl,feedback,dialogs,editor};
})();
