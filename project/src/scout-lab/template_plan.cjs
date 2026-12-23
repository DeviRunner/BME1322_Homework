"use strict";
// Use the existing offline anatomy/intent/geometry engine, not a second set of protocols.
const path=require("node:path"),fs=require("node:fs");
const home=path.resolve(__dirname,"../atlas-agent");
for(const file of ["anatomy","intent","agent","volume","planner","planning-intent","atlas-data","brain-envelope"])
  require(path.join(home,file+".js"));
async function makePlans(prompts){
  const agent=new PlanningAgent();
  const atlas=await AtlasVolume.load(ATLAS_DATA);
  const planner=new MRIPlanner(atlas);
  let result;
  for(const command of prompts){
    let reply=agent.process(command);
    if(!reply.plan || reply.plan.mode!=="planning")throw Error(reply.message||"请指定可规划的方向或结构。");
    atlas.select(reply.plan);
    const stack=planner.make(reply.plan);
    if(reply.plan.requestedPlane&&stack.plane!==reply.plan.requestedPlane)
      throw Error("请消除解剖长轴和切面方向之间的冲突。");
    agent.sync({...reply.plan,plane:stack.plane});
    result=planner.toJSONPlan(stack,stack.home,reply.plan);
  }
  return result;
}
module.exports=makePlans;
if(require.main===module){
 const [file,...prompts]=process.argv.slice(2);
 makePlans(prompts.length?prompts:["全脑横断位"]).then(plan=>{
   fs.mkdirSync(path.dirname(file),{recursive:true});
   fs.writeFileSync(file,JSON.stringify(plan,null,2)+"\n","utf8");
   console.log(plan.basis,plan.fov,plan.count,plan.preview);
 }).catch(e=>{console.error(e.message);process.exitCode=1});
}

