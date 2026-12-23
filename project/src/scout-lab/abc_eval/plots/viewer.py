"""Create the portable comparison charts. The only input is the checked summary series."""
import argparse, json, re
from pathlib import Path

HERE=Path(__file__).resolve().parent
def read(p):return p.read_text(encoding='utf-8')
def payload():
    data=json.loads(read(HERE/'data'/'series.json'))
    compact={}
    for key,v in data.items():
        g=compact[key]=dict(unit=v['unit'],people=v['people'],count=v['unit_count'],kind=v['unit_kind'],
            n=v['records_per_method'],methods={},paired={})
        if 'reference_flags' in v:g['flags']=v['reference_flags']
        for m,u in v['methods'].items():
            g['methods'][m]={k:xx for k,xx in u.items() if k not in ('min','max')}
        for m,u in v['paired'].items():
            if m.endswith('-A'):g['paired'][m]=dict(mean=u['mean'],ci=u['ci'])
    return json.dumps(compact,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--fragment',type=Path)
    p.add_argument('--only-fragment',action='store_true')
    args=p.parse_args()
    source=read(HERE/'panel.html')
    assert source.count('__DATA__')==1
    fragment=source.replace('__DATA__',payload())
    assert len(fragment.encode('utf-8'))<1_000_000 and not re.search(r'\\["n]',fragment)
    if args.fragment:
        args.fragment.write_text(fragment,encoding='utf-8')
        assert read(args.fragment)==fragment
        print(args.fragment,args.fragment.stat().st_size)
    if args.only_fragment:return
    shell=read(HERE/'shell.html')
    assert shell.count('<!--INTERACTIVE-->')==1
    content=shell.replace('<!--INTERACTIVE-->',fragment)
    target=HERE/'index.html'
    target.write_text(content,encoding='utf-8')
    print(target,target.stat().st_size)
if __name__=='__main__':main()
