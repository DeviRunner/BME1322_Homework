"use strict";
const path=require("node:path"),assert=require("node:assert/strict");
for(const f of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../../atlas-agent",f+".js"));
for(const f of ["indirect-data","indirect","language"])require("../web/"+f+".js");
const {interpret,prepareOnline}=ScanLanguage;
const checks={
  pineal:["我想研究褪黑素分泌，应该观察哪里？","观察松果体","pineal gland","测绘松果腺的结构","melatonin secretion","用双侧丘脑和后连合定位松果体"],
  thirdVentricle:["观察第三脑室","第三脑室周围的脑脊液","3rd ventricle","双侧丘脑之间的第三脑室","根据丘脑定位第三脑室","第3脑室冠状位"],
  fourthVentricle:["观察第四脑室","用小脑和脑干定位第四脑室","fourth ventricle","第四脑室内的CSF"],
  hypothalamus:["下丘脑","研究人体生物钟","hypothalamus","体温调节","circadian rhythm"],
  pmj:["中脑与脑桥交界","PMJ","pontomesencephalic junction"],
  pons:["桥脑","脑桥","pons"],
  thalamus:["双侧丘脑","只看丘脑"],
  sss:["脑脊液与静脉窦引流"],ventricle:["观察侧脑室"]
};
const reject=["测量松果体体积","左侧松果体","量化第三脑室流速","第三脑室与第四脑室","松果体与海马","垂体","中脑导水管","脑桥小脑角",
  "视交叉上核","左下丘脑","下丘脑外侧核","脑桥肿瘤","松果体，沿目标长轴","分割下丘脑","measurement of pineal gland","右侧第三脑室","丘脑底核"];
(async()=>{
  for(const [k,questions] of Object.entries(checks))
    for(const q of questions){
      assert.equal(interpret(q).spec.key,k,q);
      assert.equal(typeof prepareOnline(q),"string");
    }
  for(const q of reject)assert.throws(()=>interpret(q),undefined,q);
  const ai={decision:"suggest",targets:["pineal","hypothalamus"],model:"test"};
  assert.equal(interpret("这个夜间激素从哪里产生？",ai).spec.key,"pineal");
  assert.equal(interpret("请观察第三脑室",ai).spec.key,"thirdVentricle");
  assert.throws(()=>interpret("这个夜间激素从哪里产生？",{...ai,targets:["bad"]}));
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol),out=[];
  for(const [key,r] of Object.entries(IndirectData)){
    const spec=interpret(r.name).spec;
    IndirectPlanning.select(vol,spec);
    for(const basis of ["acpc","callosal","midline","stem"])
      for(const scope of ["whole","target"])for(const thickness of [1,2,3,5,10]){
        const {p,plan}=IndirectPlanning.make(planner,{...spec,basis,scope,thickness,margin:thickness*4});
        assert(!p.roi&&p.referenceVolume.target&&p.indirect);
        assert(!plan.target.hasMask&&plan.target.labels.length===0&&plan.slices.every(s=>s.hasTargetVoxelCenter===null));
        assert.equal(plan.preview,plan.recommended);
        if(scope==="target")assert.deepEqual(plan.centerRAS,r.pointRAS);
        out.push(plan);
      }
  }
  console.log(JSON.stringify(out));
})().catch(e=>{console.error(e);process.exitCode=1});
