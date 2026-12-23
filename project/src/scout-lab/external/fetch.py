"""Independent external cohort. Only public T1w images, reference labels and citations."""
from pathlib import Path
import concurrent.futures as cf
import re
import argparse
import sys
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from fetch_data import MIRRORS,part,file_ok

DATA=HERE/"data"
CATALOG=DATA/"ds004471.xml"


def inventory():
    xml=ET.parse(CATALOG).getroot()
    if xml.findtext("{*}IsTruncated")!="false":raise ValueError("Incomplete S3 catalog")
    items={}
    for e in xml.findall("{*}Contents"):
        key=e.findtext("{*}Key")
        filename=key.split("/")[-1]
        if re.fullmatch(r"ds004471/sub-\d+/anat/sub-\d+_run-01_T1w.nii.gz",key):
            name="images/"+filename[:7]+".nii.gz"
        elif re.fullmatch(r"ds004471/derivatives/afids_groundtruth/sub-\d+/anat/sub-\d+_space-T1w_desc-groundtruth_afids.fcsv",key):
            name="reference/"+filename[:7]+".fcsv"
        elif key in ("ds004471/dataset_description.json","ds004471/LICENSE","ds004471/README","ds004471/CHANGES"):
            name=filename
        else:continue
        size=int(e.findtext("{*}Size"))
        md5=e.findtext("{*}ETag").strip('"')
        assert name not in items and re.fullmatch("[0-9a-f]{32}",md5)
        items[name]=dict(key=key,name=name,size=size,md5=md5)
    per_type=lambda cat:sorted(k.split("/")[1].split(".")[0] for k in items if k.startswith(cat+"/"))
    assert len(per_type("images"))==40 and per_type("images")==per_type("reference")
    return items


def ids():
    return sorted(k.split("/")[1].split(".")[0] for k in inventory() if k.startswith("images/"))


def validated(row):
    path=DATA/row["name"]
    if not file_ok(path,row["size"],row["md5"]):
        raise ValueError("Incomplete or unverified "+str(path))
    return path


def fetch(row):
    dest=DATA/row["name"]
    if file_ok(dest,row["size"],row["md5"]):return
    dest.parent.mkdir(exist_ok=True,parents=True)
    urls=[url+row["key"] for url in MIRRORS]
    stage=dest.with_suffix(".partial")
    limit=row["size"]
    # Download ranges with resume support when a slow link disconnects.
    if limit>1536*1024:part(stage,urls,(0,limit-1),tries=10)
    else:part(stage,urls)
    if not file_ok(stage,limit,row["md5"]):raise ValueError("Checksum mismatch "+str(dest))
    stage.replace(dest)
    print("verified",row["name"],limit,flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=8)
    parser.add_argument("--only",choices=["all","images","reference"],default="all")
    args=parser.parse_args()
    if not CATALOG.exists():
        DATA.mkdir(exist_ok=True,parents=True)
        part(CATALOG,[u[:-1]+"?list-type=2&prefix=ds004471/&max-keys=1000" for u in MIRRORS])
    items=inventory()
    tasks=[r for k,r in items.items() if "/" not in k or args.only=="all" or k.startswith(args.only+"/")]
    tasks.sort(key=lambda r:("/" in r["name"],r["name"]))
    errors=[]
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(fetch,r):r["name"] for r in tasks}
        for result in cf.as_completed(futures):
            try:result.result()
            except Exception as err:
                errors.append(futures[result]);print("failed",futures[result],str(err)[:140],flush=True)
    if errors:raise ValueError("Retry for "+str(errors))
    print("all requested files verified",len(tasks))


if __name__=="__main__":main()

