"use strict";
// Optional full-volume verification. Pass the TemplateFlow brain mask also used by envelope.cjs.
const dir=__dirname+"/";
const fs=require('node:fs'),z=require('node:zlib'),G=require(dir+'geometry.js'),B=require(dir+'brain-envelope.json'),assert=require('node:assert/strict');
require(dir+'../atlas-agent/atlas-data.js');
const sub=z.gunzipSync(Buffer.from(ATLAS_DATA.volumes.sub,'base64')),db=G.derive(sub,B);
const raw=fs.readFileSync(process.argv[2]);
assert.equal(require("node:crypto").createHash("sha256").update(raw).digest("hex"),B.sha256);
const source=z.gunzipSync(raw);
const mask=source.subarray(source.readFloatLE(108));
for(const key of Object.keys(G.items)){
  const plan=G.make(db,key);
  const axes=[plan.u,plan.v,plan.n], limits=[plan.width/2,plan.height/2,plan.depth/2];
  const left=[1e9,1e9,1e9],right=left.slice();let seen=0,clipped=0;
  const [x0,y0,z0]=plan.box;
  for(let z=0,k=0;z<182;z++)for(let y=0;y<218;y++)for(let x=0;x<182;x++,k++){
    if(!(plan.hip?(sub[k]===9||sub[k]===19):mask[k]))continue;seen++;
    for(let j=0;j<3;j++){
      const a=axes[j],t=(x-91-x0)*a[0]+(y-126-y0)*a[1]+(z-72-z0)*a[2],edge=.5*(Math.abs(a[0])+Math.abs(a[1])+Math.abs(a[2]));
      left[j]=Math.min(left[j],limits[j]+t-edge);
      right[j]=Math.min(right[j],limits[j]-t-edge);
      if(Math.abs(t)+edge>limits[j]+1e-7)clipped++;
    }
  }
  assert.equal(seen,plan.hip?11263:1827243);assert.equal(clipped,0);
  assert.ok(left[2]>=3&&right[2]>=3);
  console.log(key,seen,"outside",clipped,"distance at first/last plane boundaries",left[2].toFixed(3),right[2].toFixed(3));
}
