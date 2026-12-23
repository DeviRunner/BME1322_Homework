"use strict";
// No labels. Reproduce the simulator's default automatic path through template creation.
const fs=require("node:fs"),path=require("node:path");
const root=path.join(__dirname,"..");
for(const k of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(root,"../atlas-agent",k+".js"));
for(const k of ["indirect-data","indirect","language","recommend"])
  require(path.join(root,"scan_agent/web",k+".js"));
const old=fs.readFileSync(path.join(root,"proposal_eval/language.cjs"),"utf8");
const mapping=old.match(/^const geo=\/(.+)\/;/m);
if(!mapping)throw new Error("Missing frozen legacy refusal mapping");
const geo=new RegExp(mapping[1]);
function stop(e,stage){
  if(e.constructor!==Error)throw e;
  const action=geo.test(e.message)?"manual":"clarify";
  // Do not change the primary endpoint. Record the explicit new out-of-scope
  // message as a separate sensitivity check defined before any inference.
  const scope=e.message==="本模拟器仅支持脑部结构成像。";
  return {action,scopeAction:scope?"manual":action,stage,raw:"stop",detail:e.message};
}
function preflight(request){
  try{
    return {query:ScanIntent.prepareOnline(request),gate:null};
  }catch(e){
    return {query:request.trim().normalize("NFKC").replace(/\s+/g," "),gate:stop(e,"preflight")};
  }
}
function modelAction(a){
  if(a.invalid)return {action:"other",raw:"invalid"};
  if(["measurement","unsupported"].includes(a.decision))return {action:"manual",raw:"stop"};
  if(a.decision==="clarify")return {action:"clarify",raw:"stop"};
  return {action:["axial","sagittal"].includes(a.plane)?a.plane:"other",raw:a.plane};
}
(async()=>{
  const rows=JSON.parse(fs.readFileSync(0,"utf8"));
  if(process.argv[2]==="preflight"){
    process.stdout.write(JSON.stringify(rows.map(({id,request})=>({id,request,...preflight(request)}))));
    return;
  }
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol);
  function decide(request,a){
    if(a?.invalid)return {action:"other",scopeAction:"other",raw:"invalid",stage:"adapter",detail:"Invalid response"};
    let parsed;
    try{parsed=ScanIntent.interpret(request,a,null)}catch(e){return stop(e,"interpret")}
    const s=parsed.spec;
    IndirectPlanning.select(vol,s);
    const {p,plan}=IndirectPlanning.make(planner,s);
    if(MRIPlanner.projected(s.basis)&&parsed.direction&&p.plane!==parsed.direction)
      return stop(Error("所选长轴基线与指定切面不一致，请只指定基线或切面。"),"planning");
    const action=["axial","sagittal"].includes(p.plane)?p.plane:"other";
    return {action,scopeAction:action,raw:p.plane,stage:"planned",source:parsed.view.source,
      rescued:parsed.view.localRescue,matched:parsed.view.matched,key:s.key,side:s.side,basis:s.basis,
      layer:plan.preview,count:plan.count,detail:parsed.hint||""};
  }
  const out=rows.map(({id,request,answer})=>{
    const {gate}=preflight(request);
    const local=decide(request,null),sol=modelAction(answer),agent=gate||decide(request,answer);
    return {id,local,sol,agent,usedByAgent:!gate};
  });
  process.stdout.write(JSON.stringify(out));
})().catch(e=>{console.error(e);process.exitCode=1});
