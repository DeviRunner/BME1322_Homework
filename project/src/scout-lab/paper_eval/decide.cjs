"use strict";
// Stateless first submission in automatic mode. Import the GUI code, never a reference.
const fs=require("node:fs"),path=require("node:path");
const root=path.join(__dirname,"..");
for(const k of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(root,"../atlas-agent",k+".js"));
for(const k of ["indirect-data","indirect","language","recommend"])
  require(path.join(root,"scan_agent/web",k+".js"));
const rows=JSON.parse(fs.readFileSync(0,"utf8"));
const mode=process.argv[2];
function before(r){
  try{return {id:r.id,query:ScanIntent.prepareOnline(r.request)}}
  catch(e){if(e.constructor!==Error)throw e;return {id:r.id,stage:"preflight",error:e.message}}
}
(async()=>{
  if(mode==="preflight"){process.stdout.write(JSON.stringify(rows.map(before)));return}
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol);
  const output=rows.map(r=>{
    const gate=before(r);
    if(gate.error)return gate;
    if(!r.answer)throw Error("Missing model response "+r.id);
    let stage="interpret";
    try{
      const parsed=ScanIntent.interpret(r.request,r.answer,null);
      stage="atlas";
      const spec=parsed.spec;
      IndirectPlanning.select(vol,spec);
      const {p,plan}=IndirectPlanning.make(planner,spec);
      if(MRIPlanner.projected(spec.basis)&&parsed.direction&&p.plane!==parsed.direction)
        throw Error("所选长轴基线与指定切面不一致，请只指定基线或切面。");
      const trace=ScanIntent.trace(parsed,spec,p.plane);
      return {id:r.id,stage:"planned",plan,source:trace.source,detail:trace.detail,
        spec,targets:parsed.view.targets,localRescue:parsed.view.localRescue,model:parsed.model};
    }catch(e){
      if(e.constructor!==Error)throw e;
      return {id:r.id,stage,error:e.message}
    }
  });
  process.stdout.write(JSON.stringify(output));
})().catch(e=>{console.error(e);process.exitCode=1});
