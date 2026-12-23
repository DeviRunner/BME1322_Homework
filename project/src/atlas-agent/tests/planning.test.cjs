"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
for(const lib of ["anatomy","intent","agent","volume","atlas-data","brain-envelope","planner","stack-render","planning-intent"])
  require("../"+lib+".js");
const G=MRIPlanner,{dot,add,scale}=G;
const close=(x,y,eps=1e-6)=>assert.ok(Math.abs(x-y)<eps,x+" expected "+y);
const vector=(a,b,eps)=>a.forEach((x,i)=>close(x,b[i],eps));
const volume=AtlasVolume.load(ATLAS_DATA);

test("anatomy, baseline, laterality, view mode and coverage are independent",()=>{
  const a=new PlanningAgent(), command=s=>{
    const r=a.process(s);assert.ok(r.plan,s+" "+r.message);return r.plan;
  };
  assert.equal(a.current.key,null);
  for(const t of ["双侧丘脑","左侧海马","右侧脑室","脑干","小脑","左侧杏仁核","尾状核"]){
    const plan=command(t);
    assert.equal(plan.basis,"acpc",t);
    assert.equal(plan.scope,"whole",t);
  }
  command("看左侧丘脑的 transverse");
  assert.equal(command("平行于胼胝体前后端连线").key,"thalamus");
  assert.equal(command("层厚改成三毫米").thickness,3);
  assert.equal(command("保持 FOV，改成右侧").side,"right");
  assert.equal(a.current.basis,"callosal");
  assert.equal(command("只覆盖目标区").scope,"target");
  assert.equal(command("改成左侧").thickness,3);
  assert.equal(command("换成冠状位").basis,"stem");
  assert.equal(command("横断位").basis,"callosal");
  assert.equal(command("左侧脑室，沿目标长轴").basis,"parallel");
  assert.equal(command("垂直于目标长轴").basis,"perpendicular");
  assert.equal(command("全脑覆盖").key,"ventricle");
  assert.equal(command("前后连合线").basis,"acpc");
  assert.equal(command("图谱浏览").mode,"atlas");
  assert.equal(command("回到原点").mode,"atlas");
  assert.equal(command("切到规划模式").mode,"planning");
  assert.equal(command("脑干矢状位").basis,"midline");
  assert.equal(command("上矢状窦").plane,"sagittal");
  assert.equal(a.process("沿目标长轴").kind,"ask");
  assert.equal(a.process("新对话").kind,"reset");
  assert.deepEqual(a.current,PlanningAgent.standard());
});

test("conflicts, unavailable targets and pending choices preserve the displayed plan",()=>{
  const a=new PlanningAgent();
  assert.equal(a.process("目标区覆盖").kind,"ask");
  a.process("右侧尾状核横断位");
  const before={...a.current};
  for(const s of ["层厚设成0毫米","层厚2.3毫米","层厚11mm","全脑覆盖和目标区覆盖","垂体","左侧丘脑冠状位 AC-PC","判断患者是否有病变"]){
    assert.ok(["ask","review"].includes(a.process(s).kind),s);
    assert.deepEqual(a.current,before,s);
  }
  const q=a.process("左侧丘脑和右侧杏仁核，层厚3毫米，按胼胝体前后缘定位");
  assert.equal(q.kind,"ask");
  const next=a.process("第二个").plan;
  assert.equal(next.key,"amygdala");
  assert.equal(next.side,"right");
  assert.equal(next.thickness,3);
  assert.equal(next.basis,"callosal");
  assert.equal(a.process("第12层").layer,11);
  assert.equal(a.process("下一层").delta,1);
});

test("each planning frame respects its baseline, including oblique target axes",async()=>{
  const v=await volume,planner=new G(v);
  v.select({key:"thalamus",side:"both"});
  for(const basis of Object.keys(G.basisNames)){
    const p=planner.make({basis}),{n,u,v:up}=p;
    for(const a of [n,u,up])close(dot(a,a),1);
    close(dot(n,u),0);close(dot(n,up),0);close(dot(u,up),0);
    if(G.bases[basis]){
      const [s,e]=G.bases[basis];close(dot(n,add(s,e,-1)),0);
    }else if(basis==="midline"){
      vector(n,[1,0,0]);close(p.box[0],0);assert.equal(p.count%2,1);
    }else{
      const angle=p.roi.axis.theta,axis=[0,-Math.cos(angle),Math.sin(angle)];
      close(Math.abs(dot(n,axis)),basis==="parallel"?0:1);
    }
    vector(add(p.layerCenter(1),p.layerCenter(0),-1),scale(n,p.thickness));
    vector(scale(add(p.layerCenter(p.count-1),p.layerCenter(0)),.5),p.box);
  }
});

test("all supported masks have a preview, adequate coverage and invariant whole-brain prescriptions",async t=>{
  const volumeData=await volume,planner=new G(volumeData);
  volumeData.select({key:null});
  const conventional=["acpc","callosal","stem","midline"];
  const fixed=Object.fromEntries(conventional.map(b=>[b,planner.make({basis:b})]));
  let regions=0,selections=0,plans=0;
  for(const region of Anatomy.regions){
    if(region.source==="reference")continue;
    regions++;
    const sides=region.paired?["left","right","both"]:["none"];
    // Non-lateralized cerebellar labels include the vermis in addition to both hemispheres.
    if(region.ids.left&&region.ids.all)sides.push("none");
    for(const side of sides){
      const request={key:region.key,side},agent=new PlanningAgent();
      const a=agent.process(Anatomy.describe(request));
      assert.equal(a.plan?.key,region.key,region.name);
      assert.equal(a.plan.side,side,region.name);
      assert.equal(a.plan.basis,"acpc");
      volumeData.select(request);const roi=planner.update();selections++;
      const keys=roi.axis.reason?conventional:Object.keys(G.basisNames);
      for(const basis of keys)for(const scope of ["whole","target"]){
        const p=planner.make({basis,scope});plans++;
        assert.ok(p.home>=0&&p.home<p.count);
        assert.ok(p.bands[p.home],region.key+" "+side+" "+basis+" "+scope+" empty layer");
        if(fixed[basis]&&scope==="whole"){
          const base=fixed[basis];
          vector(p.box,base.box);vector(p.n,base.n);
          assert.equal(p.width,base.width);assert.equal(p.height,base.height);assert.equal(p.count,base.count);
        }
        // Independent containment check against every occupied (y,z) row
        // and the extrema of x, including half-voxel edges.
        for(const [axis,span] of [[p.u,p.width],[p.v,p.height],[p.n,p.depth]]){
          const c=dot(axis,p.box),h=span/2;
          const pad=axis===p.n?3:scope==="target"?p.margin:0;
          const edge=axis.reduce((s,v)=>s+Math.abs(v),0)/2;
          let limit=0;
          if(Math.abs(axis[0])===1)limit=Math.max(...roi.x.map(x=>Math.abs(x-c)));
          else for(const row of roi.yz)limit=Math.max(limit,Math.abs(dot(axis,row)-c));
          assert.ok(h+1e-6>=limit+pad+edge,"coverage "+region.key+" "+side+" "+basis+" "+scope);
        }
        if(G.projected(basis))assert.ok(!roi.axis.reason);
      }
    }
  }
  assert.equal(regions,51);t.diagnostic(regions+" segmented structures, "+selections+" selections, "+plans+" stacks");
});

test("finite slice traces, simulated rotation and reference point inversion agree in mm",async()=>{
  const v=await volume,planner=new G(v);
  for(const [key,side] of [["ventricle","left"],["brainstem","none"],["thalamus","both"],["occipitalPole","right"]]){
    v.select({key,side});
    for(const basis of Object.keys(G.basisNames)){
      if(G.projected(basis)&&planner.update().axis.reason)continue;
      for(const scope of ["whole","target"])for(const thickness of [1,3,5,10]){
        const p=planner.make({basis,scope,thickness});
        for(const name of Object.keys(AtlasVolume.planes))for(const pose of [0,10]){
          if(name===p.plane)continue;
          const f=StackRender.frame(p,name,p.home,pose);
          const corners=StackRender.corners(p,f);
          assert.equal(corners.length,4,[key,basis,scope,thickness,name,pose].join(" "));
          for(const idx of [0,p.home,p.count-1]){
            const cut=StackRender.trace(p,f,p.layerT(idx));
            if(!cut)continue;
            for(const pt of cut){
              close(dot(p.n,pt),p.layerT(idx));
              assert.equal(p.indexAt(dot(p.n,pt)),idx);
              const [x,y]=StackRender.project(f,pt);
              const w=StackRender.worldAt({...f,mm:2,ox:300,oy:220},300+2*x,220-2*y);
              vector(w,pt);
              assert.ok(Math.abs(dot(p.u,add(w,p.box,-1)))<=p.width/2+1e-6);
              assert.ok(Math.abs(dot(p.v,add(w,p.box,-1)))<=p.height/2+1e-6);
            }
          }
        }
      }
    }
  }
});

test("no made-up ROI, no unidentifiable axis and explicit RAS JSON export",async()=>{
  const v=await volume,planner=new G(v);
  for(const key of [null,"sss","callosum"]){
    v.select({key,side:"none"});assert.equal(planner.update(),null);
    assert.throws(()=>planner.make({scope:"target"}));
    assert.throws(()=>planner.make({basis:"parallel"}));
  }
  assert.ok(G.longAxis([{yz:[[0,1,1,80],[0,1,-1,80],[0,-1,1,80],[0,-1,-1,80]]}]).reason);
  const a={key:"caudate",side:"both"};v.select(a);
  const p=planner.make({basis:"callosal",thickness:3});
  const data=JSON.parse(JSON.stringify(planner.toJSONPlan(p,p.home,a)));
  assert.ok(data.simulationOnly);assert.equal(data.count,data.slices.length);
  assert.ok(data.slices[data.recommended-1].hasTargetVoxelCenter);
  vector(data.slices[0].centerRAS,p.layerCenter(0));
  vector(data.slices.at(-1).centerRAS,p.layerCenter(p.count-1));
  assert.equal(data.target.name,Anatomy.describe(a));
  assert.throws(()=>planner.make({thickness:0}));
});

