"""External 7T source. Official OpenNeuro public S3 objects."""
import argparse,re
from pathlib import Path
import xml.etree.ElementTree as et
from . import DATA,MAN,load,save
from .ixi import download,download_batch
from generalize.collect import get
NAME="ds001168"
D=DATA/NAME
HOSTS=["https://s3.us-east-1.amazonaws.com/openneuro.org/","https://s3.amazonaws.com/openneuro.org/"]
def setup():
    D.mkdir(exist_ok=True,parents=True)
    for f in ("dataset_description.json","README"):
        if not (D/f).exists():(D/f).write_bytes(get([h+NAME+"/"+f for h in HOSTS])[0])
    if not (D/"anon-anat.json").exists():
        from urllib.parse import quote
        token="";objs=[]
        for i in range(8):
            buf=get(HOSTS[0]+"?list-type=2&prefix="+NAME+"/sub-&max-keys=1000"+token)[0]
            root=et.fromstring(buf)
            for v in root.findall("{*}Contents"):
                k=v.findtext("{*}Key")
                if "/anat/" in k:objs.append(dict(name=k,bytes=int(v.findtext("{*}Size")),etag=v.findtext("{*}ETag").strip('"')))
            if root.findtext("{*}IsTruncated")=="false":break
            token="&continuation-token="+quote(root.findtext("{*}NextContinuationToken"),safe="")
        save(D/"anon-anat.json",objs)
    assert load(D/"dataset_description.json")["License"]=="CC0"
    items=[]
    for row in load(D/"anon-anat.json"):
        match=re.fullmatch(NAME+r"/sub-(\d+)/ses-1/anat/sub-\1_ses-1_(T1w|T1map)\.nii\.gz",row["name"])
        if match:items.append(dict(**row,id="LEI"+match[1],contrast="T1" if match[2]=="T1w" else "T1map"))
    assert len(items)==44 and len({x["id"] for x in items})==22
    save(MAN/"ds001168.json",items,True)
    return items
def file(i,c):return D/c/(i+".nii.gz")
def fetch(row):
    size=row["bytes"]
    download(file(row["id"],row["contrast"]),[h+row["name"] for h in HOSTS],0,size,size,row["etag"])
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--mod",nargs="+",choices=["T1","T1map"],default=["T1","T1map"])
    parser.add_argument("--workers",type=int,default=3)
    args=parser.parse_args()
    data=setup()
    download_batch(fetch,[x for x in data if x['contrast'] in args.mod],args.workers)
