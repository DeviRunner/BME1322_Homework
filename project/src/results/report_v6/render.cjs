'use strict';
const fs=require('fs'),path=require('path'),{chromium}=require('playwright'),assert=require('assert/strict')
const dir=path.join(__dirname,'../../figures/report_v6')
const work=path.join(__dirname,'../../../tmp/pdfs/report-v6')
fs.mkdirSync(work,{recursive:true})
;(async()=>{
 const exe=[process.env.REPORT_BROWSER,'C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(x=>x&&fs.existsSync(x))
 const b=await chromium.launch({headless:true,executablePath:exe,args:['--disable-background-networking','--disable-extensions','--no-first-run','--disable-gpu']})
 try {
 const p=await b.newPage({viewport:{width:1280,height:680},deviceScaleFactor:2,locale:'zh-CN'})
 await p.route('**/*',r=>r.abort())
 let problems=[]
 const imgs=fs.readdirSync(dir).filter(x=>x.endsWith('.svg')).sort()
 assert.equal(imgs.length,9)
 for(const name of imgs){
   const svg=fs.readFileSync(path.join(dir,name),'utf8')
   await p.setContent('<meta charset="utf-8"><body style="margin:0">'+svg+'</body>',{waitUntil:'load'})
   const diag=await p.evaluate(async()=>{
    await document.fonts.ready
    await Promise.all([...document.querySelectorAll('image')].map(x=>{const preview=new Image();preview.src=x.getAttribute('href');return preview.decode()}))
    const g=document.querySelector('svg').getBoundingClientRect(),t=[...document.querySelectorAll('text')].map(e=>[e.textContent,e.getBoundingClientRect()])
    const errors=[]
    for(const [i,[a,r]]of t.entries()){
      if(r.top<-.01||r.left<-.01||r.right>g.right||r.bottom>g.bottom)errors.push(['edge',a,r.left,r.top,r.right,r.bottom])
      for(const [k,v]of t.slice(i+1))if(Math.min(v.bottom,r.bottom)-Math.max(v.top,r.top)>1.5&&Math.min(v.right,r.right)-Math.max(v.left,r.left)>-1.5)errors.push(['collision',a,k])
    }
    return errors
   })
   if(diag.length)problems.push([name,diag])
   const el=p.locator('svg')
   await el.screenshot({path:path.join(dir,name.replace('.svg','.png')),scale:'device'})
   await el.screenshot({path:path.join(work,name.replace('.svg','.png')),scale:'css'})
 }
 console.log('SVG/PNG layout checks',JSON.stringify(problems))
 assert.deepEqual(problems,[])
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
