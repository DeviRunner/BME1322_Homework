"use strict";
// Use exactly the same text-to-template stack functions as the interactive application.
const path=require("node:path"),assert=require("node:assert/strict");
for(const name of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../atlas-agent",name+".js"));
for(const name of ["indirect-data","indirect","language"])require("../scan_agent/web/"+name+".js");
const prompts={
  pineal:"我想研究褪黑素分泌，应该观察哪里？",
  pmj:"观察中脑脑桥交界"
};
(async()=>{
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol),out={};
  for(const [key,question] of Object.entries(prompts)){
    const {spec}=ScanLanguage.interpret(question);
    assert.equal(spec.key,key);
    const run=s=>{
      IndirectPlanning.select(vol,s);
      return IndirectPlanning.make(planner,s).plan;
    };
    const plan=run(spec);
    assert.deepEqual(plan,run(ScanLanguage.interpret("观察"+IndirectData[key].name+"，矢状位，层厚 1 mm").spec));
    assert.deepEqual([plan.target.source,plan.target.hasMask,plan.target.labels,plan.basis,plan.scope],
                     ["indirect",false,[],"midline","target"]);
    out[key]={question,spec,plan};
  }
  console.log(JSON.stringify(out));
})().catch(e=>{console.error(e);process.exitCode=1});
