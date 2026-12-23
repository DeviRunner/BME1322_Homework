"use strict";
// Same preflight, recommendation, protocol guard and native atlas geometry as the GUI.
const fs=require("node:fs"),path=require("node:path");
for(const k of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../atlas-agent",k+".js"));
for(const k of ["indirect-data","indirect","language","recommend","protocol-plan"])
  require(path.join(__dirname,"../scan_agent/web",k+".js"));
const catalog=require("../scan_agent/protocols.json");
const geo=new RegExp(fs.readFileSync(path.join(__dirname,"../proposal_eval/language.cjs"),"utf8").match(/^const geo=\/(.+)\/;/m)[1]);
const input=JSON.parse(fs.readFileSync(0,"utf8"));
function stop(e,stage){
  if(e.constructor!==Error)throw e;
  return {stage,detail:e.message,action:geo.test(e.message)?"manual":"clarify"};
}
function first(r){
  let q;
  try{q=ScanIntent.prepareOnline(r.question)}catch(e){return {failure:stop(e,"preflight")}}
  if(!r.answer)throw Error("missing reply: "+r.id);
  if(r.answer.invalid)return {failure:{stage:"adapter",action:"other"}};
  try{return {parsed:ScanIntent.interpret(r.question,r.answer,null)}}catch(e){return {failure:stop(e,"interpret")}}
}
(async()=>{
  const out=[];
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol);
  for(const r of input){
    const {parsed,failure}=first(r);
    const {id}=r;
    if(!r.variants){
      out.push({id,context:parsed?ProtocolPlan.request(parsed,"retrieve"):null});
      continue;
    }
    const result={id};
    for(const [arm,reply] of Object.entries(r.variants)){
      if(failure){result[arm]=failure;continue}
      if(reply?.invalid){result[arm]={stage:"selector",action:"other"};continue}
      try{
        const selected=ProtocolPlan.apply(parsed,reply,catalog),spec=selected.spec;
        IndirectPlanning.select(vol,spec);
        const {p,plan}=ProtocolPlan.make(planner,spec,selected);
        const info=ProtocolPlan.info(selected,spec);
        const action=["axial","sagittal"].includes(p.plane)?p.plane:"other";
        result[arm]={stage:"planned",action,plane:p.plane,spec,protocol:info,normal:plan.sliceDirection,
          count:plan.count,preview:plan.preview,center:plan.slices[plan.preview-1].centerRAS,plan:r.savePlan?plan:undefined};
      }catch(e){result[arm]=stop(e,"planning")}
    }
    out.push(result);
  }
  process.stdout.write(JSON.stringify(out));
})().catch(e=>{console.error(e);process.exitCode=1});
