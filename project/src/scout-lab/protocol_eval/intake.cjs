"use strict";
const path=require('node:path'),fs=require('node:fs');
for (const k of ['anatomy','intent','agent','volume','planner','planning-intent','brain-envelope'])
  require(path.join(__dirname,'../../atlas-agent',k+'.js'));
for (const k of ['indirect-data','indirect','language','recommend'])
  require(path.join(__dirname,'../scan_agent/web',k+'.js'));
const rows=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(rows.map(({id,question})=>{
  try {return {id,query:ScanIntent.prepareOnline(question)}}catch(e){
    if(e.constructor!==Error) throw e;
    return {id,blocked:e.message}
  }
})));
