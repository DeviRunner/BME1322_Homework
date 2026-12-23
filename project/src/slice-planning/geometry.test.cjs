"use strict";
const assert=require("node:assert/strict"),test=require("node:test");
const G=require("./geometry.js"),brain=require("./brain-envelope.json");
require("../atlas-agent/atlas-data.js");
const sub=require("node:zlib").gunzipSync(Buffer.from(ATLAS_DATA.volumes.sub,"base64"));
const d=G.derive(sub,brain),near=(x,y,e=1e-7)=>assert.ok(Math.abs(x-y)<e,x+" != "+y);
const {dot,add,deg}=G;
test("AC and PC and projected callosal endpoints are distinct definitions",()=>{
  near(deg(d.ac),6.212856034,1e-7);
  for (const k of ["acpc","callosal"]){
    const p=G.make(d,k);
    near(dot(p.n,p.pair[0]),dot(p.n,p.pair[1]));
    assert.ok(Math.abs(dot(p.n,p.pair[0])-p.layerT(p.home))>4);
  }
  assert.ok(Math.abs(G.make(d,"callosal").theta-d.ac)>.01);
});
test("Midline misses both hippocampi. Side-specific fits do not collapse to the left-right axis",()=>{
  assert.equal(d.all.filter(p=>p[0]===0).length,0);
  assert.deepEqual(d.sides.map(s=>s.pts.length),[5575,5688]);
  assert.deepEqual(d.sides.map(s=>s.x),[-27,28]);
  near(deg(d.sides[0].theta),37.5072704,1e-6);
  near(deg(d.sides[1].theta),38.6266864,1e-6);
  near(dot(G.make(d,"long").n,G.make(d,"short").n),0);
  near(deg(d.theta-d.ac),31.8541,.0001);
});
for (const key of Object.keys(G.items))test(key+" | finite FOV, both sides, both localizers, all slices and rotations",()=>{
  const p=G.make(d,key);
  for(const v of [p.u,p.v,p.n])near(dot(v,v),1);
  near(dot(p.u,p.v),0);near(dot(p.v,p.n),0);near(dot(p.u,p.n),0);
  near(p.depth,p.count*p.thickness);
  for(const v of d.sides)assert.ok(v.pts.some(pt=>Math.abs(dot(p.n,pt)-p.layerT(p.home))<p.thickness/2));
  for(const pt of d.all){
    const rel=add(pt,p.box,-1);
    assert.ok(Math.abs(dot(p.u,rel))+.5<=p.width/2);
    assert.ok(Math.abs(dot(p.v,rel))+.71<=p.height/2);
    assert.ok(Math.abs(dot(p.n,rel))<=p.depth/2-3);
  }
  const lower=p.layerT(0)-p.thickness/2,upper=p.layerT(p.count-1)+p.thickness/2;
  assert.ok(lower<=p.zrange[0]-p.margin && upper>=p.zrange[1]+p.margin);
  assert.equal(p.histogram.reduce((a,b)=>a+b),d.all.length);
  for(const side of [0,1])for(const rot of [0,10])
    for(const view of G.reference(p,d,side,rot)){
      const {org,r,up}=view;
      const normal=[r[1]*up[2]-r[2]*up[1],r[2]*up[0]-r[0]*up[2],r[0]*up[1]-r[1]*up[0]];
      for(let i=0;i<p.count;i++){
        near(dot(p.n,p.layerCenter(i)),p.layerT(i));
        assert.equal(p.indexAt(p.layerT(i)),i);
        const seg=G.trace(p,view,p.layerT(i));
        assert.ok(seg);
        for(const pt of seg){
          near(dot(normal,add(pt,org,-1)),0);
          near(dot(p.n,pt),p.layerT(i));
          assert.ok(Math.abs(dot(p.u,add(pt,p.box,-1)))<=p.width/2+1e-6);
          assert.ok(Math.abs(dot(p.v,add(pt,p.box,-1)))<=p.height/2+1e-6);
        }
      }
    }
});
