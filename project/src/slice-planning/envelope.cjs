"use strict";
// Optional. Derive the exact YZ support of the pinned 1 mm TemplateFlow brain mask.
// Rebuild via node envelope.cjs <tpl-MNI152NLin6Asym_res-01_desc-brain_mask.nii.gz>.
const fs = require("node:fs");
const { gunzipSync } = require("node:zlib");
const crypto = require("node:crypto");
const path = require("node:path");
const file = fs.readFileSync(process.argv[2]);
const sha256 = crypto.createHash("sha256").update(file).digest("hex");
if (sha256 !== "6d540075dac093fa5070a929dc5ea52795d54cc9ab57fe1272086dc70314b428")
  throw Error("Expected TemplateFlow tpl-MNI152NLin6Asym_res-01_desc-brain_mask.nii.gz");
const raw = gunzipSync(file);
const affine = Array.from({length:12}, (_,i) => raw.readFloatLE(280+i*4));
if (raw.readInt16LE(70)!==2 || raw.readInt16LE(254)===0 ||
  affine.join() !== "1,0,0,-91,0,1,0,-126,0,0,1,-72" ||
  [42,44,46].map(i => raw.readInt16LE(i)).join() !== "182,218,182") throw Error("Unexpected mask grid");
const mask=raw.subarray(raw.readFloatLE(108));
const yz=[], x=[Infinity,-Infinity];
let count=0;
for (let iz=0;iz<182;iz++){
  let front=-Infinity,back=Infinity;
  for(let iy=0;iy<218;iy++)for(let ix=0;ix<182;ix++){
    if(!mask[ix+182*(iy+218*iz)])continue;
    count++; x[0]=Math.min(x[0],ix-91);x[1]=Math.max(x[1],ix-91);
    front=Math.max(front,iy-126);back=Math.min(back,iy-126);
  }
  if(back<=front)yz.push([iz-72,back,front]);
}
// A true left-right basis is assumed. Under this restriction projection
// extrema in all the displayed directions are exact from this envelope.
fs.writeFileSync(path.join(__dirname,"brain-envelope.json"), JSON.stringify({sha256,count,x,yz})+"\n");
console.log("Brain mask", count, "voxels,",yz.length,"occupied z planes");
