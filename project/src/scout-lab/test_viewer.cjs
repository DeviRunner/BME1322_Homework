"use strict";
// Numerical verification without a DOM. Use --all to compare every rescan voxel.
const path=require("node:path"),fs=require("node:fs"),zlib=require("node:zlib");
const assert=require("node:assert/strict"),crypto=require("node:crypto");
const G=require("./ui/scan.js");
require("./assets/index.js");
const makePlans=require("./template_plan.cjs");
const root=__dirname;
const read=(...paths)=>fs.readFileSync(path.join(root,...paths));
const readJSON=(...p)=>JSON.parse(read(...p));
const checkClose=(a,b,tol=1e-5)=>{
  if(Array.isArray(a)){
    assert.equal(a.length,b.length);
    return a.forEach((x,k)=>checkClose(x,b[k],tol));
  }
  assert.ok(Math.abs(a-b)<tol,"Numerical mismatch "+a+" and "+b);
};
function volume(id){
  let source;
  globalThis.receiveVolume=(subject,md5,code)=>{
    assert.equal(subject,id);
    const raw=Buffer.from(code,"base64");
    assert.equal(crypto.createHash("md5").update(raw).digest("hex"),md5);
    const img=zlib.gunzipSync(raw);
    assert.equal(img.readInt32LE(0),348);assert.equal(img.readInt16LE(70),4);
    source={shape:LAB.cases[id].shape,data:new Int16Array(img.buffer,img.byteOffset+img.readFloatLE(108))};
  };
  const file=require.resolve("./assets/volumes/"+id+".js");
  require(file);delete require.cache[file];
  return source;
}
function geometry(p,folder){
  const plan=G.exportPlan(p,p.preview-1),py=readJSON(folder,"plan.json");
  for(const k of ["centerRAS","centerLPS","sliceDirectionLPS","screenRight","screenUp",
      "pixelSpacingRowColumnMM","imageOrientationPatientLPS","voxelColumnRowLayerToScannerRAS"]){
    checkClose(plan[k],py[k]);
  }
  for(const [i,r] of plan.slices.entries()){
    for(const k of ["centerRAS","centerLPS","firstPixelCenterLPS"])checkClose(r[k],py.slices[i][k]);
  }
  const corners=[[1,0,0],[0,1,0],[0,0,1]],o=[0,0,0];
  for(const [r,u] of [[corners[0],corners[1]],[corners[0],corners[2]],[[0,-1,0],corners[2]]]){
    const poly=G.footprint(p,o,r,u,120.75);
    for(let j=0;j<p.count;j++){
      const line=G.line(p,o,r,u,poly,j);
      assert.ok(line.length===0||line.length===2);
      for(const [a,b] of line){
        const x=G.add(G.mul(r,a),u,b);
        checkClose(G.dot(p.n,x),p.layerT(j));
        assert.ok(Math.abs(G.dot(p.u,G.add(x,p.box,-1)))<=p.width/2+1e-5);
        assert.ok(Math.abs(G.dot(p.v,G.add(x,p.box,-1)))<=p.height/2+1e-5);
      }
    }
  }
}
function compareVoxels(vol,pose,p,folder,save){
  const buf=zlib.gunzipSync(read(folder,"stack.nii.gz"));
  const ref=new Float32Array(buf.buffer,buf.byteOffset+352);
  const hdr=G.nifti(p);
  assert.equal(hdr.data.length,ref.length);
  const js=new DataView(hdr.bytes);
  for(let i=0;i<12;i++)checkClose(js.getFloat32(280+4*i,true),buf.readFloatLE(280+4*i),.00003);
  for(let i=0;i<p.count;i++){
    const x=G.slice(vol,pose.voxelFromScanner,p,i);
    hdr.data.set(x.data,i*hdr.w*hdr.h);
  }
  let sum2=0,max=0,count=0;
  for(let j=0;j<ref.length;j++){
    const delta=Math.abs(ref[j]-hdr.data[j]);max=Math.max(max,delta);
    if(delta>.01)count++;
    sum2+=delta*delta;
  }
  if(save){
    fs.mkdirSync(path.join(root,"work"),{recursive:true});
    fs.writeFileSync(path.join(root,"work/verified-viewer.nii"),new Uint8Array(hdr.bytes));
  }
  return {max,sum2,over01:count,n:ref.length};
}
async function main(){
  const all=process.argv.includes("--all");
  const summary={subjects:0,geometries:0,stacks:0,layers:0,max:0,sum2:0,over01:0,n:0};
  for(const [i,id] of LAB.subjects.entries()){
    const inspect=i===0||all,vol=inspect?volume(id):null;
    for(const pose of LAB.cases[id].poses){
      for(const k of ["A","B","C"]){
        const folder=pose.trial==="translation-only"?path.join("results/translation_only",id,k):
          path.join("results/held_out",id,"pose-"+pose.trial,k);
        if(!fs.existsSync(path.join(root,folder,"plan.json")))continue;
        const p=G.plan(LAB.plans.acpc,pose.scanner_from_atlas[k]);
        geometry(p,folder);summary.geometries++;
        if((pose.trial===1||pose.trial==="translation-only")&&inspect){
          const d=compareVoxels(vol,pose,p,folder,i===0&&k==="A"&&pose.trial===1);
          summary.max=Math.max(summary.max,d.max);
          for(const name of ["n","sum2","over01"])summary[name]+=d[name];
          summary.stacks++;summary.layers+=p.count;
        }
      }
    }
    summary.subjects++;
    console.log(id,"checked");
  }
  assert.ok(summary.stacks>=3);
  summary.rms=Math.sqrt(summary.sum2/summary.n);
  console.log(JSON.stringify(summary));
  assert.ok(summary.rms<.05&&summary.over01/summary.n<.00002);
  const pose=LAB.cases[LAB.subjects[0]].poses[1].scanner_from_atlas.A;
  for(const p of Object.values(LAB.plans))assert.equal(G.plan(p,pose).count,p.count);
  for(const prompt of [["左侧丘脑冠状位，目标区覆盖"],["全脑横断位，参考胼胝体前后缘"],
      ["双侧丘脑","冠状位","层厚3mm"],["全脑矢状位"]]){
    const plan=await makePlans(prompt);
    const p=G.plan(plan,pose);
    console.log(prompt.join(" / "),plan.plane,p.basis,plan.scope,p.thickness,p.count);
  }
  assert.throws(()=>G.plan({...LAB.plans.acpc,centerRAS:[0,0,0]},pose));
  assert.throws(()=>G.plan({...LAB.plans.acpc,screenUp:[1,0,0]},pose));
  fs.mkdirSync(path.join(root,"work"),{recursive:true});
  fs.writeFileSync(path.join(root,"work",all?"viewer-full.json":"viewer-sample.json"),JSON.stringify(summary,null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1});

