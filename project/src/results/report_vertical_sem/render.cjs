'use strict';
// Local visual export only. No web content or external fonts are loaded.
const fs=require('node:fs'), path=require('node:path'), {chromium}=require('playwright')
const dir=path.resolve(__dirname,'../../figures/report_vertical_sem')
const tmp=path.resolve(__dirname,'../../../tmp/figures/report-vertical-sem')
const args=process.argv.slice(2), dry=args.includes('--check'), print=args.includes('--preview')
const pick=args.filter(x=>!x.startsWith('--'))
const svg=path.join(dir,'SVG')
const names=fs.readdirSync(svg,{recursive:true}).map(x=>x.replaceAll('\\','/')).filter(x=>x.endsWith('.svg')).sort().filter(x=>!pick.length||pick.some(y=>path.basename(x).startsWith(y)))
const exe=[process.env.REPORT_BROWSER,'C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(x=>x&&fs.existsSync(x))
const main=async()=>{
const browser=await chromium.launch({headless:true,executablePath:exe,args:['--disable-background-networking','--disable-extensions','--no-first-run','--disable-gpu']})
try{
 const p=await browser.newPage({viewport:{width:1540,height:1180},deviceScaleFactor:print||dry?1:3,locale:'zh-CN'})
 await p.route('**/*',r=>r.abort())
 let issues=[],stats=[]
 for(const name of names){
   const text=fs.readFileSync(path.join(svg,name),'utf8')
   await p.setContent('<!doctype html><meta charset="utf-8"><body style="margin:0">'+text+'</body>',{waitUntil:'load'})
   const diag=await p.evaluate(async()=>{
    const box=x=>x.getBoundingClientRect()
    await document.fonts.ready
    await Promise.all([...document.querySelectorAll('image')].map(x=>{const a=new Image();a.src=x.getAttribute('href');return a.decode()}))
    const g=box(document.querySelector('svg')),t=[...document.querySelectorAll('text')].map(e=>[e.textContent,box(e),e.getAttribute('class')])
    const errors=[],bars=[...document.querySelectorAll('.bar')]
    if(bars.length){
        if(document.querySelector('.note,.title,.context,.detail'))errors.push(['unexpected top/bottom section'])
        const grids=[...document.querySelectorAll('line.grid')],axes=[...document.querySelectorAll('text.metric')]
        if(!grids.length||grids.some(x=>getComputedStyle(x).display==='none'))errors.push(['grid missing or hidden'])
        if(!axes.length||axes.some(x=>x.getAttribute('transform')!=='rotate(-90)'))errors.push(['y-label missing'])
        for(const whisker of document.querySelectorAll('g.uncertainty')){
            const base=whisker.closest('g[id*="-bar-"]'),bar=base.querySelector('.bar'),lines=whisker.querySelectorAll('line.error')
            const y=+bar.getAttribute('y')+(+bar.dataset.value<0?+bar.getAttribute('height'):0)
            if(lines.length!==3||Math.abs(y-(+lines[0].getAttribute('y1') + +lines[0].getAttribute('y2'))/2)>.003)errors.push(['error alignment',base.id])
            if(Math.abs(+lines[0].getAttribute('x1')-Number(bar.dataset.x))>.002)errors.push(['error x position',base.id])
        }
    }
    for(const [i,[a,r,cl]]of t.entries()){
      if(r.top<-.01||r.left<-.01||r.right>g.right||r.bottom>g.bottom)errors.push(['edge',a,r.left,r.top,r.right,r.bottom])
      for(const [k,v]of t.slice(i+1)){
        const dx=Math.min(v.right,r.right)-Math.max(v.left,r.left)
        const dy=Math.min(v.bottom,r.bottom)-Math.max(v.top,r.top)
        if(dy>1.5&&dx>-2)errors.push(['collision',a,k,dx.toFixed(1),dy.toFixed(1)])
      }
      for(const bar of bars){
        const v=box(bar)
        const dx=Math.min(v.right,r.right)-Math.max(v.left,r.left)
        const dy=Math.min(v.bottom,r.bottom)-Math.max(v.top,r.top)
        if(dy>1.5&&dx>1.5)errors.push(['bar-overlap',a,bar.dataset.label,dx.toFixed(1),dy.toFixed(1)])
      }
    }
    for(const gr of document.querySelectorAll('.pair')){
       const path=box(gr.querySelector('.bracket'))
       const nearby=gr.parentElement.querySelectorAll('.bar')
       const first=box(nearby[Number(gr.dataset.i)]),last=box(nearby[Number(gr.dataset.j)])
       if(Math.abs(path.left-first.x-first.width/2)>.025||Math.abs(path.right-last.x-last.width/2)>.025)errors.push(['bracket-end',gr.dataset.code])
       for(const [a,r] of t){
          const dy=Math.min(path.bottom,r.bottom)-Math.max(path.top,r.top)
          const dx=Math.min(path.right,r.right)-Math.max(path.left,r.left)
          if(dy>0.5&&dx>0.5)errors.push(['bracket-overlap',a,gr.dataset.code,dy,dx])
       }
    }
    for(const bar of bars){
        const b=box(bar)
        const v=+bar.dataset.value,z=+bar.dataset.zero
        if(Math.abs((v>=0?b.bottom:b.top)-z)>.03||b.width<=0||b.height<=0)errors.push(['bar-baseline',bar.dataset.label,v,z,b.y,b.height])
    }
    return {errors,bars:bars.length,w:g.width,h:g.height}
   })
   if(diag.errors.length)issues.push([name,diag.errors])
   const el=p.locator('svg')
   const dest=path.join(dir,'PNG',name.replace('.svg','.png'))
   const prev=path.join(tmp,name.replace('.svg','.png'))
   fs.mkdirSync(path.dirname(prev),{recursive:true})
   if(!dry){
      if(!print&&!/^(01_workflow|09_paper)/.test(name))await el.screenshot({path:dest,scale:'device',animations:'disabled'})
      if(!name.includes('/')||print)await el.screenshot({path:prev,scale:'css',animations:'disabled'})
   }
   stats.push({file:name,...diag})
 }
 fs.writeFileSync(path.join(tmp,'layout_check.json'),JSON.stringify(stats,null,2))
 if(issues.length){console.log(JSON.stringify(issues,null,1));process.exitCode=1}
 console.log('Checked',stats.length,'figures containing',stats.reduce((a,x)=>a+x.bars,0),'bars. Issues:',issues.length)
}finally{await browser.close()}}
main().catch(e=>{console.error(e);process.exitCode=1})
