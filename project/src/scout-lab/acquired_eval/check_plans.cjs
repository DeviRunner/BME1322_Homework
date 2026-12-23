// Confirm that the production GUI still gives the locked whole-brain plans. No API calls.
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
for(const k of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../atlas-agent",k+".js"));
for(const k of ["indirect-data","indirect","language","recommend"])
  require(path.join(__dirname,"../scan_agent/web",k+".js"));
(async()=>{
  const records=JSON.parse(fs.readFileSync(path.join(__dirname,'../proposal_eval/data/atlas.json'),'utf8'));
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol);
  for(const [view,locked] of Object.entries(records)){
    const {spec}=ScanIntent.interpret(locked.q,null,null);
    IndirectPlanning.select(vol,spec);
    const {plan}=IndirectPlanning.make(planner,spec);
    for(const field of ['scope','plane','basis','centerRAS','screenRight','screenUp','sliceDirection','fov','thickness','count','slices'])
      assert.deepEqual(plan[field],locked.plan[field],view+' differs on '+field);
    console.log(view,plan.basis,plan.fov,plan.count,'GUI plan verified');
  }
})().catch(e=>{console.error(e);process.exitCode=1});
