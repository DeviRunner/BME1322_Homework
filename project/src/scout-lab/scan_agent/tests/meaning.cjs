"use strict";
// Offline acceptance tests. The probes below check the parser, not medical performance.
const path=require("node:path"),assert=require("node:assert/strict");
for(const f of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../..","atlas-agent",f+".js"));
for(const f of ["indirect-data","indirect","language"])require("../web/"+f+".js");
const {interpret,chooseReference}=ScanLanguage;
const requests=[
  "我想研究脑脊液-静脉窦引流","我想研究脑脊液静脉窦引流","我想研究脑脊液通过静脉窦的引流。",
  "脑脊液 / 静脉窦 引流","腦脊液－靜脈竇引流","脑脊液如何汇入静脉窦？",
  "CSF 向硬脑膜静脉窦的引流通路","静脉窦如何参与脑脊液吸收？",
  "我想看看静脉窦和脑脊液清除的关系","脑脊液-静脉窦引流，正中矢状位",
  "CSF drainage into the dural venous sinuses","CSF-to-venous-sinus outflow",
  "Cerebrospinal fluid tracer efflux to parasagittal dura in humans",
  "CSF flow toward the superior sagittal sinus","CSF-SSS drainage",
  "上矢状窦旁硬脑膜","想看上矢状窦周围的脑脊液",
  "研究脑脊液与静脉窦的关系，层厚两毫米","脑脊液—静脉窦回流，1 mm"
];
const blocked=[
  "脑脊液","脑脊液循环","脑脊液清除","脑脊液压力","脑脊液运动","CSF pressure","CSF motion",
  "脑膜淋巴引流","想看静脉窦","脑室","静脉窦引流","脑脊液-静脉窦引流，横断位",
  "脑脊液引流量是多少","测量脑脊液的流速","定量分析上矢状窦的引流效率","CSF flow rate in the SSS",
  "我想沿丘脑极叶静脉窦引球","右侧静脉窦的脑脊液回流"
];
const unsupported=[
  "观察横窦","右侧乙状窦","下矢状静脉窦引流","脑脊液从直窦回流","脑脊液引流到海绵窦",
  "CSF flow in the transverse sinus","CSF drainage via the sigmoid sinus","脑脊液-静脉瘘","CSF-venous fistula"
];
function options(q){
  try{interpret(q)}catch(e){assert(e.choices?.length,q+" / "+e.message);return e.choices}
  assert.fail("Silent automatic fallback: "+q);
}
(async()=>{
  const volume=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(volume);
  for(const q of requests){
    const parsed=interpret(q),s=parsed.spec;
    assert.equal(s.key,"sss",q);assert.equal(s.scope,"whole");assert.equal(s.basis,"midline");
    assert.equal(parsed.study.kind,"reference");assert.match(parsed.hint,/静态 T1/);
    assert.equal(s.thickness,q.includes("两毫米")?2:q.includes("1 mm")?1:3);
    volume.select(s);const p=planner.make(s),geometry=planner.toJSONPlan(p,p.home,s);
    assert.equal(geometry.target.hasMask,false);assert.deepEqual(geometry.target.labels,[]);
    assert.equal(geometry.plane,"sagittal");assert.equal(geometry.preview,(geometry.count+1)/2);
    assert.equal(geometry.slices[geometry.preview-1].centerRAS[0],0);
  }
  for(const q of blocked){
    for(const c of options(q)){
      const pick=chooseReference(q,c);
      assert.equal(pick.text,q);assert(["sss","ventricle",null].includes(pick.spec.key));
      assert.equal(pick.study.kind,"alternative");
    }
  }
  for(const q of unsupported){
    for(const c of options(q))assert.equal(chooseReference(q,c).spec.key,null,q);
  }
  for(const q of ["请观察左侧脑室内的脑脊液","CSF in the left lateral ventricle"]){
    const p=interpret(q);assert.equal(p.spec.key,"ventricle");assert.equal(p.spec.side,"left");
  }
  assert.equal(interpret("我想研究空间记忆").spec.key,"hippocampus");
  assert.equal(interpret("我想研究情绪压力").spec.key,"amygdala");
  assert.equal(interpret("扫描左侧丘脑").spec.key,"thalamus");
  assert.equal(interpret("想从侧面看胼胝体").spec.key,"callosum");
  console.log("PASS",requests.length,"reference questions,",blocked.length,"clarifications,",unsupported.length,"unsupported targets, previous anatomy and topic requests.");
})().catch(e=>{console.error(e);process.exitCode=1});
