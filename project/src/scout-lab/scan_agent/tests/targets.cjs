"use strict";
const path=require("node:path"),assert=require("node:assert/strict");
for(const f of ["anatomy","intent","agent","volume","planner","planning-intent","brain-envelope","atlas-data","stack-render"]){
  require(path.join(__dirname,"../../..","atlas-agent",f+".js"));
}
for(const f of ["indirect-data","indirect","language"])require("../web/"+f+".js");
require("../web/scenes.js");
const parse=q=>ScanLanguage.interpret(q).spec;
async function main(){
  const goals=[
    ["我想研究空间记忆","hippocampus","both","stem",1],
    ["左侧海马和右侧海马，层厚两毫米","hippocampus","both","stem",2],
    ["左海马和右杏仁核","hippocampus","left","stem",3],
    ["从侧面看上矢状窦","sss","none","midline",3],
    ["听觉加工涉及哪些脑区？","heschl","both","acpc",1],
    ["我想研究右手手指运动","precentral","both","acpc",1],
    ["想看左侧海马，transverse方向，在sagittal上平行于胼胝体的前后端连线，coronal上应该让中线和纵列对齐","hippocampus","left","callosal",1],
    ["看看右侧海马旁回，三毫米","parahippocampal","right","stem",3],
    ["我不要看左海马，改为右海马","hippocampus","right","stem",1],
    ["left thalamus, transverse, 1 mm","thalamus","left","acpc",1],
    ["全脑矢状位，层厚 2 mm",null,"none","midline",2]
  ];
  for(const [q,...expected] of goals){
    const p=parse(q);
    assert.deepEqual([p.key,p.side,p.basis,p.thickness],expected,q);
  }
  for(const q of ["","随便","请扫描底丘脑","左侧海马扫描T2","上矢状窦横断位","杏仁核2 mm或3 mm","左海马，层厚0.8 mm","左海马冠状矢状都要","不要看海马"])assert.throws(()=>parse(q),undefined,q);
  const vol=await AtlasVolume.load(ATLAS_DATA),planner=new MRIPlanner(vol),outputs=[];
  for(const region of Anatomy.regions){
    for(const name of [region.name,region.english])assert.equal(parse(name).key,region.key,name);
    for(const side of region.paired?["left","right","both"]:["none"]){
      const name=Anatomy.describe({key:region.key,side}),spec=parse("观察"+name);
      assert.equal(spec.key,region.key,name);assert.equal(spec.side,side,name);
      IndirectPlanning.select(vol,spec);
      for(const plane of region.source==="reference"?[region.plane]:["axial","coronal","sagittal"]){
        const basis=MRIPlanner.defaults[plane];
        const {p,plan}=IndirectPlanning.make(planner,{...spec,basis});
        assert.equal(p.plane,plane);assert(p.home>=0&&p.home<p.count);
        assert(p.roi?!!p.bands[p.home]:region.source==="reference"||p.indirect);
        if((process.argv.includes("--sides")||["both","none"].includes(side))&&basis===spec.basis)
          outputs.push(plan);
      }
    }
  }
  console.log(JSON.stringify(outputs));
}
main().catch(e=>{console.error(e);process.exitCode=1});
