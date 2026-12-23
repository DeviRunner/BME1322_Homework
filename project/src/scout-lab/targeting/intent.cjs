"use strict";
// Title or question -> explicit target -> the existing bilingual planner.
// Study titles never identify a participant or a scanner pose.
const fs=require("node:fs"),make=require("../template_plan.cjs");
const extra={
  hippocampus:["hippocampal","海马亚区","海马体"],cerebellum:["cerebellar"],
  amygdala:["amygdalar","amygdaloid"],thalamus:["thalamic"],pallidum:["pallidal"],
  ventricle:["lateral ventricular"],medialFrontal:["medial prefrontal cortex","内侧前额叶"],
  callosum:["callosal"],brainstem:["brainstem"]
};
const escapeRE=s=>s.replace(/[.*+?^{}$()|[\]\\]/g,"\\$&");
function interpret(title){
  const text=String(title).trim().normalize("NFKC");
  const found=[],hints=[];
  for(const region of Anatomy.regions){
    for(const token of new Set([...region.aliases,...(extra[region.key]||[])])){
      if(!token||token.length<2)continue;
      const pat=/[a-z]/i.test(token)?"\\b"+escapeRE(token)+"\\b":escapeRE(token);
      for(const m of text.matchAll(new RegExp(pat,"gi")))
        found.push({region,start:m.index,end:m.index+m[0].length,token:m[0]});
    }
  }
  const seen=new Set();
  const matches=found.filter(a=>!found.some(b=>b.start<=a.start&&b.end>=a.end&&b.end-b.start>a.end-a.start))
    .sort((a,b)=>a.start-b.start).filter(a=>!seen.has(a.region.key)&&seen.add(a.region.key));
  if (/task|functional|connectivity|fmri|activation|behavior|memory|stress|depression|cogniti|任务|功能|激活|连接|行为|认知|记忆|压力|抑郁/i.test(text))
    hints.push("结构像可以核对目标位置。回答功能、行为或组间差异问题还需要相应的实验和统计资料。");
  if (/not |avoid |except |without |不要|排除|不看|不扫|以外|无需/i.test(text))
    return {title:text,actions:[],hints:[...hints,"标题含否定或排除条件，请改用直接指令明确指定要观察的结构。"]};
  let left=/\bleft\b|左/i.test(text),right=/\bright\b|右/i.test(text);
  if(left&&right&&matches.length>1)
    return {title:text,actions:[],hints:[...hints,"多个结构和两种侧别同时出现，请分开确认每个目标。"]};
  const actions=[];
  for(const {region:r,token} of matches){
    if(r.source==="reference"){
      hints.push(r.name+"仅有参考线，不能按完整分割体积评分。");
      continue;
    }
    const side=r.paired?(left&&!right?"左侧":right&&!left?"右侧":"双侧"):"";
    const subfield=r.key==="hippocampus" && /subfields?|亚区|子区/i.test(text);
    const plane=subfield?"垂直目标长轴":{axial:"横断位",sagittal:"矢状位",coronal:"冠状位"}[r.plane];
    const name=r.key==="ventricle"&&side==="双侧"?"双侧脑室":side+r.name;
    const prompt="观察"+name+"，"+plane+"，只覆盖目标区，层厚1毫米";
    if(subfield)hints.push("图谱能定位整侧海马。亚区精细分界需要另行验证。");
    if(r.key==="medialFrontal"&&/prefrontal|前额/.test(token))
      hints.push("内侧额叶皮层只是内侧前额叶的近似映射，需要确认研究采用的分区定义。");
    actions.push({key:r.key,token,prompt,plane,side,assumedSide:r.paired&&!left&&!right&&!/bilateral|双侧/i.test(text)});
  }
  if(!actions.length)hints.push("题目没有给出可唯一定位的脑区。请补充目标名称，或单独记录从摘要得到的目标。");
  if(actions.length)hints.push("层厚、切面和覆盖范围采用本实验预设，未指定侧别的成对结构按双侧处理。");
  return {title:text,actions,hints};
}
async function compile(text,mode="title",choice=""){
  const reply=mode==="title"?interpret(text):{actions:[{prompt:text}],hints:[]};
  if(!reply.actions.length)return reply;
  const action=choice?reply.actions.find(t=>t.key===choice):reply.actions[0];
  if(!action)throw Error("指定结构没有出现在标题中。");
  const plan=await make([action.prompt]);
  if(action.key&&action.key!==plan.target?.key)throw Error("语义识别与规划目标不一致，已停止。");
  if(plan.target?.hasMask&&mode==="title"&&plan.scope!=="target")throw Error("目标视野没有正确解析。");
  return {...reply,selection:action,plan};
}
module.exports={compile,interpret};
if(require.main===module){
 const input=JSON.parse(fs.readFileSync(0,"utf8"));
 compile(input.text,input.mode,input.choice).then(r=>process.stdout.write(JSON.stringify(r)))
 .catch(e=>{process.stderr.write(e.message);process.exitCode=1});
}
