"use strict";
// node build.cjs. Only the T1 and HOSPA arrays are needed from the existing offline viewer.
const fs=require("node:fs"),path=require("node:path");
require("../atlas-agent/atlas-data.js");
const brain=require("./brain-envelope.json");
const {space,origin,shape,volumes:{t1,sub},labels}=global.ATLAS_DATA;
if(space!=="MNI152NLin6Asym" || String(shape)!=="182,218,182" || String(origin)!=="-91,-126,-72"
   || !/Left Hippocampus/.test(labels.sub[9]) || !/Right Hippocampus/.test(labels.sub[19]))
  throw Error("Unexpected space, grid or label table");
const read=f=>fs.readFileSync(path.join(__dirname,f),"utf8");
const assets={STYLES:read("style.css"),DATA:"const SOURCE="+JSON.stringify({brain,t1,sub})+";",GEOMETRY:read("geometry.js"),DRAW:read("draw.js"),APP:read("app.js")};
const html=read("guide.html").replace(/\/\*([A-Z]+)\*\//g,(_,id)=>assets[id]);
// Keep the original research demonstrator separate from the merged GUI.
const out=path.join(__dirname,"reference.html");
fs.writeFileSync(out,html);
console.log(out,fs.statSync(out).size,"bytes");
