"""Gather open article metadata and the authors' public figure files for geometric verification."""
import argparse
from pathlib import Path
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor,as_completed
import xml.etree.ElementTree as et
import json,re
from . import DATA,WORK,MAN,load,save,sha
from generalize.collect import get
P=DATA/"papers"
EP="https://www.ebi.ac.uk/europepmc/webservices/rest/"
DOIS={"pair":"10.1038/s41597-023-02400-y","ultra":"10.1038/sdata.2017.32","subfields":"10.1038/sdata.2015.59","thala":"10.1038/s41597-021-01062-y","multi":"10.1038/s41597-022-01682-y","sulci":"10.1038/sdata.2019.1"}
def fetch(path,urls,limit=15000000,tries=2):
    if not path.is_file():
        p=get(urls,ntry=tries,limit=limit)[0]
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(p)
    return path.read_bytes()
def report(k):
    doi=DOIS[k]
    dest=P/k
    a=json.loads(fetch(dest/"citation.json",EP+"search?query="+quote('DOI:"'+doi+'"')+"&format=json"))
    row=a["resultList"]["result"][0]
    pmcid=row.get("pmcid") or {"pair":"PMC10374655"}[k]
    body=fetch(dest/"article.xml",[EP+pmcid+"/fullTextXML","https://pmc-oa-opendata.s3.amazonaws.com/"+pmcid+".1/"+pmcid+".1.xml"],tries=3)
    tree=et.fromstring(body)
    def flatten(e):return re.sub(r"\s+"," ","".join(e.itertext())).strip()
    ext={e.tag.split("}")[-1]:e.attrib for e in tree.findall(".//license")}
    captions=[]
    for e in tree.findall(".//fig"):
        img=[g.attrib.get("{http://www.w3.org/1999/xlink}href","") for g in e.findall(".//graphic")]
        if e.find("caption") is None:continue
        captions.append(dict(k=e.get("id"),title=flatten(e.find("caption")),images=img))
    refs=re.findall(r"(?:10\.\d+/(?:[^\s\"<>]*?(?:dryad|figshare|zenodo|openneuro|osf\.io|doi\.org|data\.mendeley)[.\w\-\d]+))",body.decode(errors='ignore'),re.I)
    save(dest/"summary.json",dict(id=pmcid,doi=doi,title=row["title"],license=ext,figs=captions,refs=list(dict.fromkeys(refs))))
    print(k,pmcid,len(captions),list(dict.fromkeys(refs))[:3],flush=True)
def dryad(k):
    name,doi=k
    base="https://datadryad.org/api/v2"
    dest=P/name
    data=json.loads(fetch(dest/"dryad.json",base+"/datasets/"+quote("doi:"+doi,safe="")))
    link=data["_links"]["stash:version"]["href"]
    version=link.split("/")[-1]
    listing=json.loads(fetch(dest/"files.json",base+"/versions/"+version+"/files?per_page=100"))
    print(name,version,list(listing.keys()),flush=True)
def figs(k):
    name,j=k.split(".")
    t=load(P/name/"summary.json")
    f=t["figs"][int(j)-1]
    file=f["images"][0]
    pmc=t["id"]
    if not re.search(r'\.(?:png|jpg|jpeg)$',file):file+=".jpg"
    links=[f"https://pmc-oa-opendata.s3.amazonaws.com/{pmc}.1/{file}",
           f"https://s3.amazonaws.com/pmc-oa-opendata/{pmc}.1/{file}",
           f"https://media.springernature.com/full/springer-static/image/art%3A10.1038%2F{t['doi'].split('/')[1]}/MediaObjects/{file}",
           f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextImageList/{file}"]
    mime=fetch(P/name/("Fig"+j+".jpg"),links,limit=22000000,tries=4)
    from PIL import Image
    im=Image.open(P/name/("Fig"+j+".jpg"))
    print(k,im.size,len(mime),flush=True)
def run(fn,items):
    with ThreadPoolExecutor(4) as pool:
        jobs={pool.submit(fn,x):x for x in items}
        for job in as_completed(jobs):
            if job.exception():print(jobs[job],type(job.exception()).__name__,str(job.exception())[:130],flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("op",choices=["meta","dry","fig"])
    p.add_argument("items",nargs="*")
    a=p.parse_args()
    if a.op=="meta":run(report,a.items or list(DOIS))
    if a.op=="dry":run(dryad,[("ultra","10.5061/dryad.38s74"),("subfields","10.5061/dryad.gc72v")])
    if a.op=="fig":run(figs,a.items)
