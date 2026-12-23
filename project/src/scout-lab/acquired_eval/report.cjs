// Make the research report readable offline. No analytics, assets or scripts fetched at runtime.
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const {marked}=require("marked");
const dir=path.resolve(__dirname,"../../results/acquired_fov");
const read=(name)=>fs.readFileSync(path.join(dir,name),'utf8');
const labels=['实采协议','三个队列','画面位置','相对构图','全脑覆盖','评估方法','人工对照','数据复核'];
let i=0,figures=0;
const body=marked.parse(read("README.md"))
  .replace(/<h1>(.+?)<\/h1>\s*<p><strong>(.+?)<\/strong>[\s\S]*?<\/p>/,
     '<p class="tag">$2</p><h1>$1</h1><div class="actions"><a class="primary" href="explore.html">交互查看点位 ↗</a><a href="summary.csv">主结果 CSV</a><a href="README.md">Markdown 稿</a></div>')
  .replace('<p><strong>证据边界','<p class="boundary"><strong>证据边界')
  .replace(/<h2>(.*?)<\/h2>/g,(_,s)=>'<h2 id="section'+(++i)+'"><small>'+String(i).padStart(2,'0')+'</small>'+s+'</h2>')
  .replace(/<p><img src="([\w-]+\.png)" alt="(.*?)"><\/p>/g,(_,src,alt)=>{
    const png=fs.readFileSync(path.join(dir,src)).toString('base64');
    figures++;
    return '<figure><a href="'+src+'" title="打开大图"><img src="data:image/png;base64,'+png+'" alt="'+alt+'"></a></figure>';
  })
  .replace(/<table>/g,'<div class="wide"><table>').replace(/<\/table>/g,'</table></div>')
  .replace(/<a href="(https:[^"]+)">/g,'<a target="_blank" rel="noopener noreferrer" href="$1">');
assert.equal(i,labels.length);assert.equal(figures,4);
for (const m of body.matchAll(/href="([^"]+)"/g)) {
  if (!m[1].startsWith('https:'))assert.ok(fs.existsSync(path.resolve(dir,m[1])),m[1]);
}
const nav=labels.map((label,j)=>'<a href="#section'+(j+1)+'">'+label+'</a>').join("");
const doc=`<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>三片定位与实采 FOV 的跨人一致性 · MRI 课程研究</title>
<style>
*{box-sizing:border-box}
body{color:#183346;background:#fff;font:16px/1.86 "Microsoft YaHei",system-ui,sans-serif;margin:0;font-variant-numeric:tabular-nums}
nav{position:sticky;top:0;z-index:2;background:#122f41;overflow:auto;scrollbar-width:thin}
nav div{display:flex;max-width:1100px;width:max-content;padding:12px 22px;margin:auto;gap:24px;align-items:center}
nav a{color:#f4fdff;text-decoration:none;font-size:14px;white-space:nowrap}nav a:hover{color:#87dfd0}
nav a:first-child{font-weight:bold;color:#81ded0}
main{max-width:1050px;padding:30px 32px 75px;margin:auto}
h1,h2{line-height:1.42;letter-spacing:-.01em}h1{font-size:clamp(23px,3vw,34px);margin:7px 0 16px}
h2{font-size:clamp(20px,2vw,25px);margin:41px 0 16px;padding-top:23px;border-top:1px solid #c8dce2;scroll-margin-top:58px}
h2 small{font:600 15px system-ui;color:#00786a;vertical-align:middle;margin-right:15px}
p{margin:14px 0;text-align:justify}a{color:#006e65;text-underline-offset:.24em;text-decoration-thickness:1px}
.tag{letter-spacing:.08em;color:#00786a;font-weight:650;font-size:14px;margin:0}
.actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px 20px;margin:16px 0 25px;font-size:14px}
.primary{color:white;background:#007769;text-decoration:none;padding:8px 16px;border-radius:6px}
strong{font-weight:650}.boundary{padding:15px 18px;border-left:4px solid #be8030;background:#fcf7ef;color:#5f4223}
figure{margin:25px 0 20px;border:1px solid #d5e3e8;border-radius:9px;overflow:hidden}
figure a,figure img{display:block;width:100%;height:auto}
li{margin:10px 0}ol,ul{padding-left:1.65em}li::marker{color:#007669;font-weight:bold}
.wide{margin:17px 0;overflow:auto}table{min-width:100%;font-size:14px;white-space:nowrap;border-spacing:0}
th,td{border-bottom:1px solid #d8e4ea;padding:9px 12px;text-align:left}
th{color:#335765;background:#e9f2f4;font-weight:600}td[align=right],th[align=right]{text-align:right}
tbody tr:nth-child(even){background:#f7fafb}code{font:14px/1.6 Consolas,monospace;background:#eef4f6;border-radius:4px;padding:3px 6px;overflow-wrap:anywhere}
@media(max-width:690px){main{padding:20px 15px 48px}body{font-size:15px}nav div{gap:17px;padding:11px 15px}.actions{font-size:13px;gap:9px 13px}
figure{margin:18px 0}th,td{padding:8px;font-size:13px}.boundary{padding:12px}.primary{padding:7px 10px}h2 small{margin-right:8px}}
@media print{nav,.actions{display:none}main{max-width:none;padding:0}body{font-size:10pt}h2{break-after:avoid}figure,.wide,tr{break-inside:avoid}.wide{overflow:visible}th,td{font-size:8pt;white-space:normal;padding:5px}a{color:inherit;text-decoration:none}}
</style></head><body id="start"><nav aria-label="报告页内导航"><div><a href="#start">MRI · FOV</a>__NAV__</div></nav>
<main>__ARTICLE__</main></body></html>`.replace('__NAV__',nav).replace('__ARTICLE__',body);
fs.writeFileSync(path.join(dir,"index.html"),doc);
console.log('Verified internal links. Wrote offline report with four embedded figures.');
