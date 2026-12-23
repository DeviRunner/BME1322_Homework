"use strict";
globalThis.ScoutDetails=(()=>{
  const G=ScoutGeometry,$=id=>document.getElementById(id);
  const name={A:"A · 三片 MNI",B:"B · 全脑 3D",C:"C · 三片校准",manual:"人工标志推导",identity:"不配准"};
  const fmt=(x,k=2)=>Number(x).toFixed(k);
  const fmt3=(a,k=2)=>a.map(v=>fmt(v,k)).join(", ");
  const useText=(tag,t)=>{const el=document.createElement(tag);el.textContent=t;return el};
  function button(label,click,cls=""){
    const b=useText("button",label);b.className=cls;b.onclick=click;return b;
  }
  function open(title){
    $("heading").textContent=title;
    const c=$("content");c.replaceChildren();
    const modal=$("modal");if(!modal.open)modal.showModal();modal.scrollTop=0;
    return c;
  }
  function table(headings,rows){
    const wrap=document.createElement("div"),tab=document.createElement("table");
    wrap.className="table-wrap";
    const head=tab.createTHead().insertRow();
    for(const h of headings)head.append(useText("th",h));
    const body=tab.createTBody();
    for(const row of rows){
      const tr=body.insertRow();
      for(const v of row){
        const td=tr.insertCell();
        if(v instanceof Node)td.append(v);else td.textContent=v;
      }
      if(typeof row.ok==="boolean")tr.lastElementChild.className=row.ok?"good":"bad";
    }
    wrap.append(tab);
    return wrap;
  }
  function cohort(state,choose){
    const r=LAB.scores,n=r.tested.length;
    const c=open("全脑横断位 · "+n+" 人配对结果");
    const report=useText("a","阅读完整实验报告与失败案例 →");report.href="report.html";report.target="_blank";report.rel="noopener";
    c.append(report,useText("p","主分析固定使用 AC–PC、220 × 220 mm、33 层、5 mm 层厚和扰动 1。下表给出 20 人配对差异的中位数。切换目标、层号或生成新摆位不会改变统计。"));
    const keys=["A_vs_B","A_vs_manual","B_vs_manual","C_vs_B","C_vs_manual","identity_vs_manual"];
    const row=(label,v)=>[label,fmt(v.angle_deg.median)+"°",fmt(v.normal_offset_mm.median),
      fmt(v.center_mm.median),fmt(v.corner_rms_mm.median),v.joint_pass+" / "+v.n];
    const cols=["方案","夹角","法向偏移","中心距离","角点 RMS","两项达标"];
    c.append(table(cols,keys.map(k=>row(k.split("_vs_").map(v=>name[v]).join(" ↔ "),r.primary[k]))));
    c.append(useText("p","距离单位为 mm。两项达标指夹角 ≤ 5° 且法向偏移 ≤ 3 mm。人工参照由独立 AC、PC 和中线标志推导，不含人工处方的视野框。B 是算法对照，B 与 C 共用开发集平均模板。"));
    c.append(useText("h3","相同个体再次摆位"));
    c.append(useText("p","将原位规划按已知扰动一起移动，再与重新配准的结果比。先平均同一人的两次扰动，再计算各人的中位数。"));
    c.append(table(cols,["A","B","C","identity"].map(k=>row(name[k],r.stability[k]))));
    if(LAB.translation){
      c.append(useText("h3","补充实验 · 仅平移"));
      c.append(useText("p","与扰动 1 复用相同平移向量、定位像噪声种子和规划，取消额外旋转。仍为同一批受试者。"));
      c.append(table(cols,keys.slice(0,5).map(k=>row(k.split("_vs_").map(v=>name[v]).join(" ↔ "),LAB.translation.primary[k]))));
    }
    c.append(useText("h3","其他全脑基线 · A 与 B"));
    c.append(table(cols,Object.entries(r.secondary).map(([key,v])=>row(
      LAB.plans[key.slice(6)].basisName,v))));
    const prefix=state.pair.map(m=>name[m]).join(" ↔ ");
    c.append(useText("h3","逐例查看 · "+prefix));
    c.append(useText("p","以下按固定的主分析条件计算。选择受试者即可在对照页查看其 AC–PC 复扫。"+(LAB.subjects.length<n?"精简包仅附 "+LAB.subjects.length+" 例可交互体数据，统计仍包含所有测试者。":"")));
    const data=LAB.subjects.map(id=>{
      const pose=LAB.cases[id].poses[1],t=pose.scanner_from_atlas;
      const pair=state.pair.map(k=>G.plan(LAB.plans.acpc,t[k]));
      const m=G.metrics(...pair),ok=m.angle<=5&&m.offset<=3;
      const line=[button(id,()=>{$("modal").close();choose(id)},"link"),fmt(m.angle)+"°",fmt(m.offset),fmt(m.dist),fmt(m.corner),ok?"均满足":"超出"];
      line.ok=ok;return line;
    });
    c.append(table(["受试者",...cols.slice(1)],data));
  }
  function matrix(state){
    const {pose,plans,pair,index}=state,c=open("虚拟扫描空间 · "+state.subject);
    c.append(useText("p","以下为右、前、上为正的 RAS+ 物理坐标，长度单位为 mm。点应用旋转和平移，方向仅应用旋转。两种方案都在同一摆位下采样。"));
    const info=plans.map(p=>G.exportPlan(p,index));
    const rows=[["层组中心",...plans.map(p=>fmt3(p.box))],
      ["第 "+(index+1)+" 层中心",...plans.map(p=>fmt3(p.layerCenter(index)))],
      ["层序法向",...plans.map(p=>fmt3(p.n,5))],
      ["画面向右",...plans.map(p=>fmt3(p.u,5))],
      ["画面向上",...plans.map(p=>fmt3(p.v,5))],
      ["首像素中心 LPS",...info.map(p=>fmt3(p.slices[index].firstPixelCenterLPS))]];
    c.append(table(["参数",...pair.map(m=>name[m])],rows));
    const v=G.metrics(...plans);
    c.append(useText("p","八个对应视野角点的三维均方根距离为 "+fmt(v.corner)+" mm。两套方案使用同一模板视野，角点距离仍会随姿态和中心位置变化。"));
    for(const key of pair){
      c.append(useText("h3",name[key]+" · 图谱 → 扫描空间"));
      c.append(useText("pre",pose.scanner_from_atlas[key].map(r=>r.map(v=>fmt(v,6).padStart(11)).join(" ")).join("\n")));
      const q=pose.quality[key];
      if(q)c.append(useText("p",(key==="B"?"Mattes 互信息":"三片加权相关")+" "+fmt(q.score,3)+"，多起点角度差 "+fmt(q.multistart_deg)+"°。"+(q.review?"建议检查配准。":"")));
    }
    c.append(useText("h3","仅用于评估的人工标志"));
    c.append(useText("p","AC ("+fmt3(pose.landmarks.AC)+")  ·  PC ("+fmt3(pose.landmarks.PC)+")。这两个点和中线标志未提供给测试者的配准模型。"));
  }
  function guide(){
    const c=open("如何读这组实验");
    const blocks=[
      ["1 · 三片输入","真实个体 T1w 体数据经六自由度扰动后，在虚拟扫描空间原点同时取横断、冠状、矢状三片。每片 161 × 161、面内 1.5 mm、厚度 5 mm。加入部分容积、模糊和噪声。这里只模拟 GRE 定位几何，图像来自 MP2RAGE，没有真实 GRE 信号或运动伪影。"],
      ["2 · 三片定位与全脑对照","A 联合拟合三片到 MNI，估计扫描空间 → 图谱的刚体变换，再用逆变换映射层组。B 只使用同一摆位的 1.5 mm 三维体数据，基于 12 位开发受试者的均值模板做全脑互信息配准。C 使用同样三片和开发集校准的模板及权重。"],
      ["3 · 图谱规划","可以输入“全脑横断位，参考胼胝体前后缘”或“左侧丘脑冠状位，目标区覆盖”，也可以从原有图谱界面导入规划。涉及脑区的规划沿用标准脑分割，个体图像未经过独立脑区分割。"],
      ["4 · 看切片","青色实线和橙色虚线表示当前层与定位像的实际交线。外框是层组和定位平面的交界。无交线可能意味着切面平行或在视野外。在定位像上单击选左侧最近层，滚轮或方向键同步翻层。复扫从各自坐标直接采样同一份个体体数据。"],
      ["5 · 评估边界","法向偏移取层组中心之差在右侧方案法向上的绝对投影。5° 和 3 mm 是课程实验的部分指标。达标不代表视野覆盖或临床可用。人工标志用于构造 AC–PC 参照系，未对其他切面或具体脑区进行独立人工处方。"],
      ["数据与复现","OpenNeuro ds004470 v1.0.1 · SNSX · Lau 等（2020）与 Taha 等（2023）。离线界面读取预计算的配准矩阵，实时生成复扫图像。运行同目录的 start-live.cmd 后可使用“生成新摆位”，由本机 Python 现场模拟三片并重新配准。"]
    ];
    for(const [title,desc] of blocks)c.append(useText("h3",title),useText("p",desc));
  }
  function download(filename,blob){
    const url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
  }
  function exportDialog(state){
    const {subject,plans,index,pair,vol,pose}=state,trial=pose.trial;
    const c=open("导出虚拟复扫");
    c.append(useText("p","坐标文件包含逆变换、每层中心、方向、第一像素中心和 RAS / LPS 坐标。NIfTI 文件逐层重采样同一份位移后的个体 T1w，保留浮点强度与扫描空间仿射。"));
    c.append(useText("p","只用于教学与研究，不能发送到扫描设备。"));
    const progress=useText("p","");
    const all=[];
    pair.forEach((key,k)=>{
      const p=plans[k],stem=subject+"_pose-"+trial+"_"+key+"_"+String(p.basis).replace(/[^A-Za-z0-9-]/g,"");
      c.append(useText("h3",name[key]+" · "+p.count+" 层"));
      const group=document.createElement("div");group.className="actions";
      const save=button("坐标 JSON",()=>{
        const result={...G.exportPlan(p,index),subject,trial,method:key,diagnostics:pose.quality[key]||null};
        download(stem+".json",new Blob([JSON.stringify(result,null,2)],{type:"application/json"}));
        progress.textContent="已生成 "+stem+".json";
      });
      const scan=button("完整复扫 NIfTI",async()=>{
        if(!vol)return;
        all.forEach(b=>b.disabled=true);
        try{
          const stack=G.nifti(p);
          for(let j=0;j<p.count;j++){
            if(!$("modal").open||!progress.isConnected)return;
            if(j%3===0){
              progress.textContent="正在重采样第 "+(j+1)+" / "+p.count+" 层…";
              await new Promise(r=>setTimeout(r,0));
            }
            stack.data.set(G.slice(vol,pose.voxelFromScanner,p,j).data,j*stack.w*stack.h);
          }
          const blob=new Blob([stack.bytes],{type:"application/octet-stream"});
          const zip=typeof CompressionStream!=="undefined";
          const out=zip?await new Response(blob.stream().pipeThrough(new CompressionStream("gzip"))).blob():blob;
          if(!$("modal").open||!progress.isConnected)return;
          const filename=stem+(zip?".nii.gz":".nii");download(filename,out);
          progress.textContent="已生成 "+filename+"，共 "+p.count+" 层。";
        }catch(e){progress.textContent=e.message}
        finally{all.forEach(b=>b.disabled=false)}
      },"main");
      scan.disabled=!vol;all.push(scan,save);group.append(save,scan);c.append(group);
    });
    if(!vol)progress.textContent="个体体数据尚未加载。加载完成后请重新打开导出窗口。";
    c.append(progress);
  }
  return {name,fmt3,fmt,guide,cohort,matrix,exportDialog,open};
})();

