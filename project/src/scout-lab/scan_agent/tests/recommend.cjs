"use strict";
// No network. Verify the same controller + geometry that the actual browser uses.
const path=require("node:path"),assert=require("node:assert/strict"),fs=require("node:fs");
for(const f of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data"])
  require(path.join(__dirname,"../../../atlas-agent",f+".js"));
for(const f of ["indirect-data","indirect","language","recommend"])require("../web/"+f+".js");
const L=ScanIntent,G=MRIPlanner;
const ai=(key,plane,side="both")=>({decision:key?"suggest":"whole",targets:key?[key]:[],
  plane,side,model:"fixture",reason:"overview"});
const clarify={decision:"clarify",targets:[],plane:"none",side:"none",reason:"none",model:"fixture"};

async function main(){
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new G(vol);
  function make(parsed){
    const s=parsed.spec;
    IndirectPlanning.select(vol,s);
    const {p,plan}=IndirectPlanning.make(planner,s);
    assert.equal(p.home+1,plan.recommended);
    assert.equal(plan.preview,plan.recommended);
    assert(p.roi?!!p.bands[p.home]:p.indirect||s.scope==="whole");
    assert(plan.slices[plan.preview-1].centerRAS.every(Number.isFinite));
    return plan;
  }
  if(process.argv[2]){
    const lines=fs.readFileSync(process.argv[2],"utf8").trim().split(/\r?\n/);
    for(const line of lines){
      const row=JSON.parse(line),{prompt,result,expected}=row;
      let outcome;
      if(expected.plane==="none"){
        assert.throws(()=>L.prepareOnline(prompt));
        assert.throws(()=>L.interpret(prompt,result));
        outcome={blocked:true};
      }else{
        const parsed=L.interpret(prompt,result),plan=make(parsed);
        outcome={target:parsed.spec.key,plane:plan.plane,side:parsed.spec.side,source:parsed.view.source,
          recommended:plan.preview,count:plan.count,center:plan.slices[plan.preview-1].centerRAS,
          thickness:plan.thickness,basis:plan.basis};
        for(const k of ["target","plane","side"])assert.equal(outcome[k],expected[k],prompt);
        if(process.argv.includes("--plans"))outcome.template=plan;
      }
      console.log(JSON.stringify({...row,outcome}));
    }
    return;
  }
  for(const r of Anatomy.regions){
    const q="我想看"+r.name;
    const local=L.interpret(q);
    assert.equal(local.spec.key,r.key,q);
    assert.equal(local.spec.side,r.paired?"both":"none",q);
    assert.equal(L.interpret(r.english).spec.key,r.key,r.english);
    assert.equal(L.prepareOnline(q),q);
    const auto=L.interpret(q,ai(r.key,r.plane,local.spec.side));
    const baseline=make(auto);
    assert.equal(baseline.plane,r.plane,q);
    assert.equal(auto.view.source,r.source==="reference"?"reference":"model",q);
    console.log(JSON.stringify(baseline));
    for(const [plane,label] of Object.entries(G.planeLabel)){
      const text=q+"，"+label,contrary=ai(r.key,plane==="axial"?"coronal":"axial");
      if(r.source==="reference"&&plane!=="sagittal"){
        assert.throws(()=>L.prepareOnline(text));
        assert.throws(()=>L.interpret(q,contrary,plane));
        continue;
      }
      const explicit=L.interpret(text,contrary);
      assert.equal(explicit.view.source,"text",text);
      assert.equal(L.interpret(q,contrary,plane).spec.basis,explicit.spec.basis,text);
      const plan=make(explicit);
      assert.equal(plan.plane,plane,text);
      console.log(JSON.stringify(plan));
    }
  }
  const context="希望一张图里能比较两侧丘脑各自的上缘和下缘";
  const recommendation=ai("thalamus","coronal");
  assert.equal(L.interpret(context).spec.basis,"acpc");
  assert.equal(L.interpret(context,recommendation).spec.basis,"stem");
  assert.equal(L.interpret("左侧丘脑冠状位",ai("thalamus","axial","right")).spec.side,"left");
  assert.equal(L.interpret("丘脑不是横断位，改成冠状位",ai("thalamus","axial")).spec.basis,"stem");
  assert.equal(L.interpret("我想看海马，不用再追问",clarify).spec.basis,"stem");
  assert.equal(L.interpret("想看海马，不要额外追问",clarify).spec.basis,"stem");
  assert.equal(L.interpret("丘脑 COR",ai("thalamus","axial")).spec.basis,"stem");
  assert.equal(L.interpret("LH hippocampus",ai("hippocampus","coronal","right")).spec.side,"left");
  assert.equal(L.interpret("海马，定位时先看矢状面，想要冠状位").spec.basis,"stem");
  assert.equal(L.interpret("冠状位",clarify).spec.basis,"stem");
  assert.equal(L.interpret("只要冠状面",ai(null,"none","none")).spec.scope,"whole");
  assert.equal(L.interpret("海马",ai("brainstem","sagittal")).spec.basis,"stem");
  assert.equal(L.interpret("丘脑，沿胼胝体前后缘",recommendation).spec.basis,"callosal");
  for(const q of ["我还没想好","请扫描底丘脑","左侧海马扫描T2","上矢状窦横断位","暂不安排扫描",
    "丘脑冠状矢状都要","先别扫描海马","取消扫描","心脏冠状面","测量脑脊液引流速度"]){
    assert.throws(()=>L.interpret(q,clarify),undefined,q);
  }
  assert.throws(()=>L.interpret("海马",{...clarify,decision:"unsupported"}));
  assert.throws(()=>L.interpret("海马",{...clarify,decision:"measurement"}));
}
main().catch(e=>{console.error(e);process.exitCode=1});
