"use strict";
const {chromium}=require('playwright'),{pathToFileURL}=require("node:url"),fs=require("fs"),path=require("path"),assert=require("node:assert/strict");
const base=path.join(__dirname,"../.."),home=path.join(__dirname,"work");
const finished=path.join(base,"figures","paper_agent"),dest=path.join(base,"../output/pdf/Atlas-MRI-paper-agent.pdf");
const link=pathToFileURL(path.join(base,"Atlas-MRI-paper-agent.html")).href;
const exe=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(x=>fs.existsSync(x));
const after=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const b=await chromium.launch({headless:true,executablePath:exe,args:['--disable-extensions','--disable-background-networking','--no-first-run','--disable-gpu']});
 const notes=[],net=[];
 try{
 const pg=await b.newPage({viewport:{width:1380,height:1000},deviceScaleFactor:1.5,locale:'zh-CN'});
 pg.on("pageerror",e=>notes.push(e.message));
 await pg.route("**/*",r=>{if(r.request().url()===link)return r.continue();net.push(r.request().url().slice(0,80));return r.abort()});
 await pg.goto(link,{timeout:50000});await pg.evaluate(()=>document.fonts.ready);
 const snap=(f)=>pg.screenshot({path:path.join(home,f+".png"),scale:"css"});
 const count=await pg.locator('#studies button').count();
 console.log('nav',count,notes);assert.equal(count,6);
 await pg.waitForSelector('#slice',{timeout:5800});await snap("gallery");
 const tests=await pg.evaluate(async()=>{
   const pause=()=>new Promise(a=>setTimeout(a,20));
   let film=0,runs=0,stops=0,errors=[],screens=0;
   for(const grp of ['EN','ZH']){
     document.getElementById(grp.toLowerCase()).click();
     for(const paper of d.studies){
       const id=paper.key+'-'+grp;
       document.querySelector('[data-key="'+paper.key+'"]').click();
       const entry=d.summary.find(z=>z.id===id);
       if(!entry.output){stops++;if(!document.querySelector('.empty')||document.querySelector('#slice'))errors.push(id+' false slide')}
       const ids=[...document.querySelector('#window').options].map(o=>o.value);
       for(const ref of ids){
         $('window').value=ref;$('window').dispatchEvent(new Event('change'));
         const svg=$('original').querySelector("svg svg");
         if(!(svg.width.baseVal.value>0))errors.push(ref+' invalid view');
         screens++;
       }
       if(entry.output)for(const n of [1,2,3]){
         $('pose').value=n;$('pose').dispatchEvent(new Event('change'));
         for(let it=0;it<110&&!$('slice');it++)await pause();
         if(!$('slice')){errors.push(id+' no film'); continue}
         const key=id+'-'+d.panels.find(c=>c.key===state.ref).source+'-p'+n,m=d.media[key];
         const target=$('slice'),ctx=target.getContext('2d');
         const gold=new Image();gold.src=m.previewPNG;await gold.decode();
         const v=document.createElement("canvas");v.width=m.w;v.height=m.h;
         const c=v.getContext("2d");c.drawImage(gold,0,0);
         const verify=()=>{
           const res=ctx.getImageData(0,0,m.w,m.h).data,truth=c.getImageData(0,0,m.w,m.h).data;
           if(!res.every((u,i)=>u===truth[i]))errors.push(key+' preview mismatched')
         };
         verify();$('plus').click();$('minus').click();verify();
         const frozen=$("geometry").textContent;
         for(const ix of [1,m.n]){$("layer").value=ix;$("layer").dispatchEvent(new Event("input"));if($("geometry").textContent!==frozen)errors.push("score changed");film++}
         $('reset').click();verify();
         if($('scoutBox').querySelectorAll('svg.local').length!==3)errors.push(key+' scout count');
         runs++
       }
     }
   }
   return {film,runs,stops,errors,screens}
 });
 console.log('QA',tests);
 assert.deepEqual(tests.errors,[]);assert.equal(tests.runs,24);assert.equal(tests.screens,42);assert.equal(tests.stops,4);
 const auto=async(k)=>{await pg.locator('[data-key="'+k+'"]').click();await pg.evaluate(()=>scrollTo(0,0));await after(90)};
 await pg.locator('#en').click();await auto('TU');await snap('tu');await auto('UN');await snap('un');
 for(let w of [375,414,768,1024,1392]){
  await pg.setViewportSize({width:w,height:w<800?940:980});
  for(const k of ['ED','NF','CH']){await auto(k);const sw=await pg.evaluate(()=>document.documentElement.scrollWidth);if(sw>w+1)notes.push([w,k,sw])}
  if(w===375)await snap("mobile")
 }
 await pg.setViewportSize({width:1440,height:810});
 await pg.emulateMedia({media:'print'});await pg.evaluate(()=>scrollTo(0,0));
 await pg.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.querySelectorAll('.page img')].map(x=>x.decode()))});
 const diag=await pg.evaluate(()=>{
  const out=[];
  for(const item of document.querySelectorAll('.page')){
   const f=item.querySelector('.pfoot'),bounds=f.getBoundingClientRect(),lim=item.getBoundingClientRect();
   const elems=[...item.querySelectorAll('*')].filter(e=>!e.closest('.pfoot')&&!e.closest('svg')&&!e.matches('svg'));
   const gap=bounds.top-Math.max(...elems.map(e=>e.getBoundingClientRect().bottom));
   const issues=[];
   for(const el of elems)if(el.childElementCount===0||el.tagName==='FIGCAPTION'){
    if(el.scrollWidth>el.clientWidth+3&&el.clientWidth>2)issues.push([el.tagName,el.textContent.slice(0,14),'wide']);
    const r=el.getBoundingClientRect();if(r.width>0&&(r.left<lim.left+22||r.right>lim.right-22))issues.push([el.tagName,el.textContent.slice(0,14),'bounds'])
   }
   out.push({id:item.id,gap:Math.round(gap),issues});
  }
  return out
 });
 console.log('checks',JSON.stringify(diag),'net',net,'errors',notes);
 assert.equal(diag.length,10);
 await pg.pdf({path:dest,printBackground:true,displayHeaderFooter:false,preferCSSPageSize:true,tagged:true});
 for(const [i,name]of [[1,'overview'],[2,'hippocampus'],[3,'thalamus'],[4,'gyri'],[5,'basal_ganglia'],[6,'paired_mri'],[7,'brain_extraction'],[8,'levels'],[9,'methods']]){
    await pg.locator('#p'+(i===1?1:i+1)).screenshot({path:path.join(finished,'0'+i+'_'+name+'.png'),scale:'device',animations:'disabled'});
 }
 await pg.locator('#p2').screenshot({path:path.join(finished,'01b_comparison.png'),scale:'device',animations:'disabled'});
 const state={diag,tests,net,notes};
 fs.writeFileSync(path.join(home,'browser_check.json'),JSON.stringify(state,null,2));
 assert.deepEqual(net,[]);assert.deepEqual(notes,[]);
 assert(!diag.some(x=>x.gap<3||x.issues.length));
 console.log('Created PDF and 10 figures, each 2160 × 1215 pixels.');
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
