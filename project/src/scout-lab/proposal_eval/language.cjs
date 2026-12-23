"use strict";
// Invoke the same offline entry point as the simulation GUI. Never read reference labels.
const fs=require("node:fs"),path=require("node:path");
for(const k of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../atlas-agent",k+".js"));
for(const k of ["indirect-data","indirect","language"])require("../scan_agent/web/"+k+".js");
const geo=/没有独立|无法精确|未单独|图谱没有|不支持|无法测量|无法分割|本机模拟器输出|静态 T1 模拟无法|仅有正中|只提供这一结构|不在图谱|没有单独标注|不能单独定位/;
function result(q) {
  try{
    const a=ScanLanguage.interpret(q),v=MRIPlanner.family(a.spec.basis);
    return {action:["axial","sagittal"].includes(v)?v:"other",raw:v,basis:a.spec.basis,spec:a.spec,
      pinned:a.pinned,detail:a.hint||""};
  }catch(e){
    if(!(e instanceof Error)||e instanceof TypeError||e instanceof ReferenceError)throw e;
    // In the GUI either type of refusal stops automatic scanning. This is a
    // prespecified evaluation mapping, not an implemented referral interface.
    return {action:geo.test(e.message)?"manual":"clarify",raw:"stop",detail:e.message,basis:null};
  }
}
(async()=>{
  if(process.argv[2]==="atlas"){
    const vol=await AtlasVolume.load(ATLAS_DATA),pl=new MRIPlanner(vol);
    const specs={axial:"全脑横断位，按 AC-PC 线，层厚 3 mm",sagittal:"请规划全脑正中矢状位，层厚 3 mm"};
    const plans={};
    for(const [name,q] of Object.entries(specs)){
      const p=result(q);
      if(!p.spec||p.action!==name||p.spec.scope!=="whole")throw Error(JSON.stringify(p));
      vol.select(p.spec);const a=pl.make(p.spec),out=pl.toJSONPlan(a,a.home,p.spec);
      plans[name]={q,decision:p.action,spec:p.spec,plan:out};
      console.log(name,p.spec.basis,out.centerRAS,out.fov,out.count,out.preview);
    }
    fs.writeFileSync(path.join(__dirname,"data/atlas.json"),JSON.stringify(plans,null,1));
    return;
  }
  const rows=JSON.parse(fs.readFileSync(0,"utf8"));
  process.stdout.write(JSON.stringify(rows.map(q=>result(q))));
})().catch(e=>{console.error(e);process.exitCode=1});
