const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),{pathToFileURL}=require('url');
const exe=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(v=>fs.existsSync(v));
const home=path.join(__dirname,'../..');
(async()=>{
const b=await chromium.launch({headless:true,executablePath:exe,args:['--disable-gpu','--disable-background-networking','--disable-extensions']});
try{
 const p=await b.newPage({viewport:{width:1080,height:780}});
 const src=pathToFileURL(path.join(home,'Atlas-MRI-paper-inputs.html')).href;
 await p.route('**/*',r=>r.request().url()===src?r.continue():r.abort());
 await p.goto(src);await p.evaluate(()=>document.fonts.ready);
 console.log('cards',await p.locator('article').count(),await p.locator('figure').count());
 for(let j of [0,1,4,5])await p.locator('article').nth(j).screenshot({path:path.join(__dirname,'work','set-'+j+'.png')});
}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
