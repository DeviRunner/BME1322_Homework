"use strict";
// Optional loopback-only preview for browsers that restrict local file resources.
const fs=require("node:fs"),path=require("node:path"),http=require("node:http");
const root=path.dirname(__dirname);
const safe=new Set(["scout-lab/index.html","scout-lab/assets/index.js","atlas-agent/index.html"]);
for(const dir of ["atlas-agent","atlas-agent/voice","scout-lab/ui","scout-lab/assets/volumes"]){
  if(!fs.existsSync(path.join(root,dir)))continue;
  for(const f of fs.readdirSync(path.join(root,dir))){
    if(/^[-\w]+\.(js|css)$/.test(f))safe.add(dir+"/"+f);
  }
}
const types={".html":"text/html",".css":"text/css",".js":"application/javascript"};
const server=http.createServer((req,res)=>{
  const key=req.url.slice(1).split("?")[0];
  if(!["HEAD","GET"].includes(req.method)||req.headers.host!=="127.0.0.1:"+server.address().port){
    res.writeHead(403);return res.end();
  }
  if(!key){res.writeHead(302,{"Location":"/scout-lab/index.html"});return res.end()}
  if(!safe.has(key)||!fs.existsSync(path.join(root,key))){res.writeHead(404);return res.end()}
  const target=path.join(root,key);
  res.writeHead(200,{"Content-Type":types[path.extname(key)]+"; charset=utf-8",
    "Content-Length":fs.statSync(target).size,"Cache-Control":"no-store",
    "Cross-Origin-Resource-Policy":"same-origin","X-Content-Type-Options":"nosniff"});
  if(req.method==="HEAD")return res.end();
  const stream=fs.createReadStream(target);res.on("close",()=>stream.destroy());
  stream.on("error",()=>res.destroy()).pipe(res);
});
server.listen(0,"127.0.0.1",()=>console.log("http://127.0.0.1:"+server.address().port+"/scout-lab/index.html"));
process.stdin.on("data",()=>{server.close();process.exit()});

