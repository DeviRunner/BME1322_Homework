"""Make a separate local viewer from the original published charts, without modifying the source."""
import json, re
from pathlib import Path
from collections import defaultdict
HERE=Path(__file__).resolve().parent
def splice(src,old,new):
    assert src.count(old)==1,old[:110]
    return src.replace(old,new)
def main():
    rows=json.loads((HERE/'results'/'comparisons.json').read_text(encoding='utf-8'))
    groups=defaultdict(list)
    for r in rows:groups[r['series']].append(r)
    panel=(HERE/'test-panel.html').read_text(encoding='utf-8')
    panel=splice(panel,'__TESTS__',json.dumps(groups,separators=(',',':'),ensure_ascii=False,allow_nan=False).replace('<',r'\u003c'))
    html=(HERE.parent/'plots'/'index.html').read_text(encoding='utf-8')
    obs=json.loads(re.search(r'<script type="application/json" id="abc-observations">(.*?)</script>',html,re.S)[1])
    assert set(obs)==set(groups)
    html=splice(html,'<footer>',panel+'\n<footer>')
    html=splice(html,'<title>脑 MRI 定位与切片规划 · A/B/C 对照</title>','<title>脑 MRI 配准与规划 · 配对 t 检验</title>')
    html=splice(html,'<h1>脑 MRI 定位与切片规划</h1>','<h1>脑 MRI 配准与规划的配对检验</h1>')
    html=splice(html,'restore(window.openai?.widgetState)','configure({stage:"reg",metric:"pass",group:"all"})')
    html=splice(html,'const w=1024,h=626','const w=1024,h=654+30*JSON.parse($("inf-payload").textContent)[root.dataset.selection].length')
    html=splice(html,'label(32,554,$("abc-change-label").textContent,15,false,"#506477")','root.dispatchEvent(new CustomEvent("vector-table",{detail:{label,add}}))')
    html=splice(html,';[...$("abc-changes").children].forEach((item,i)=>label(32+445*i,591,item.textContent,18,true))','')
    html=splice(html,'id="abc-mean-title"','id="abc-mean-title"')
    html=splice(html,'均值与 95% 置信区间','均值与 95% 重采样区间')
    html=splice(html,'"配对 dᶻ"','"效应量 dz"')
    dest=HERE/'index.html'
    dest.write_text(html,encoding='utf-8')
    print(dest,dest.stat().st_size)
if __name__=='__main__':main()
