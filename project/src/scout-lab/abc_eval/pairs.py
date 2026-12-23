"""Additional *acquired* sequence geometry. Retrieve only official OpenNeuro anatomical pairs and acquisition metadata."""
import argparse,re
from urllib.parse import quote
import xml.etree.ElementTree as et
from . import DATA,MAN,load,save
from .leipzig import HOSTS
from .ixi import download,download_batch
from generalize.collect import get
def inventory(name):
    if not re.fullmatch(r"ds[0-9]{6}",name):raise ValueError(name)
    path=DATA/name;path.mkdir(exist_ok=True,parents=True)
    for f in ('dataset_description.json','README'):
        if not (path/f).exists():(path/f).write_bytes(get([h+name+'/'+f for h in HOSTS])[0])
    data=path/'anat-objects.json'
    if not data.exists():
        items=[];token=''
        for _ in range(50):
            root=et.fromstring(get(HOSTS[0]+'?list-type=2&prefix='+name+'/sub-&max-keys=1000'+token)[0])
            for row in root.findall('{*}Contents'):
                key=row.findtext('{*}Key')
                if '/anat/' in key:items.append(dict(name=key,bytes=int(row.findtext('{*}Size')),etag=row.findtext('{*}ETag').strip('"')))
            if root.findtext('{*}IsTruncated')=='false':break
            token='&continuation-token='+quote(root.findtext('{*}NextContinuationToken'),safe='')
        save(data,items,True)
    return load(data)
def fetch(row):
    p=DATA/row['name']
    if not p.resolve().is_relative_to(DATA.resolve()):raise ValueError('Bad key')
    if p.suffix=='.json':
        import hashlib,json
        tmp=p.with_name(p.name+".0.part")
        p.parent.mkdir(exist_ok=True,parents=True)
        if not (p.exists() or tmp.exists()):
            tmp.write_bytes(get([h+quote(row['name']) for h in HOSTS])[0])
        data=(p if p.exists() else tmp).read_bytes()
        assert len(data)==row['bytes'] and hashlib.md5(data).hexdigest()==row['etag']
        assert isinstance(json.loads(data),dict)
        if not p.exists():tmp.replace(p)
        return
    download(p,[h+quote(row['name']) for h in HOSTS],0,row['bytes'],row['bytes'],row['etag'])
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--get",action="store_true")
    args=ap.parse_args();r=inventory(args.name);meta=load(DATA/args.name/'dataset_description.json')
    print(meta.get('Name'),meta.get("License"),meta.get('DatasetDOI'))
    from collections import Counter
    print('objects',len(r),Counter(x['name'].rsplit('_',1)[-1] for x in r))
    for a in r[:9]:print(a['name'],a['bytes'])
    if args.get:
        assert args.name=="ds005115" and meta["License"]=="CC0" and len(r)==160
        save(MAN/(args.name+'.json'),r,True)
        download_batch(fetch,r,4)
