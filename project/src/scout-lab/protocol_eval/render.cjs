"use strict";
const path=require("path"),fs=require("fs"),assert=require("node:assert/strict"),{pathToFileURL}=require("url");
const {chromium}=require("playwright"),root=path.resolve(__dirname,"../..");
const fig=path.join(root,"figures/protocol_guides"),out=path.resolve(root,"../output/pdf");
const file=f=>pathToFileURL(f).href;
(async()=>{
 const browser=await chromium.launch({executablePath:"C:/Program Files/Google/Chrome/Application/chrome.exe",
     headless:true,args:["--disable-extensions","--disable-background-networking","--no-first-run","--disable-gpu"]});
 try{
   const page=await browser.newPage({viewport:{width:1260,height:900},deviceScaleFactor:1});
   const errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   await page.route(/^https?:\/\//,r=>{errors.push("Unexpected remote request");r.abort()});
   for(const [name,h]of [["comparison",550],["anatomy",661]]){
      await page.setViewportSize({width:1260,height:h});
      await page.goto(file(path.join(fig,name+".svg")));await page.evaluate(()=>document.fonts.ready);
      const bad=await page.evaluate(()=>[...document.querySelectorAll("text")].filter(t=>{
        const box=t.getBoundingClientRect();return box.right>innerWidth||box.left<0||box.bottom>innerHeight
      }).map(t=>t.textContent));
      assert.deepEqual(bad,[]);
      await page.screenshot({path:path.join(fig,name+".png")});
   }
   await page.goto(file(path.join(root,"Atlas-MRI-protocol-guides.html")));
   await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()))});
   for(const [v,n]of Object.entries({all:60,diff:16,only:2,failure:3,stop:12})){
     await page.locator("#status").selectOption(v);assert.equal(await page.locator("#items details:visible").count(),n);
   }
   await page.locator("#status").selectOption("only");await page.locator("#query").fill("头、体");assert.equal(await page.locator("#items details:visible").count(),1);
   await page.locator("#items details:visible summary").first().click();assert.equal(await page.locator(".rule").count(),18);
   for(const [width,height]of [[390,800],[1340,960]]){
     await page.setViewportSize({width,height});
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   }
   await page.emulateMedia({media:"print"});
   console.log("pages",await page.evaluate(()=>[...document.querySelectorAll(".sheet:not(.appendix)")].map(
    s=>[s.id,s.scrollHeight,s.clientWidth,s.querySelector("footer").getBoundingClientRect().top-s.getBoundingClientRect().top])));
   fs.mkdirSync(out,{recursive:true});
   await page.pdf({path:path.join(out,"Atlas-MRI-protocol-guides.pdf"),preferCSSPageSize:true,printBackground:true,tagged:true});
   assert.deepEqual(errors,[]);console.log("PASS report filters, figures, 18 cards and mobile width");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
