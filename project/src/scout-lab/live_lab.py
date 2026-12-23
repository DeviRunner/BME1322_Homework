"""Optional loopback experiment. No uploads, external requests, database or scanner access."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse
import base64
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from io import BytesIO
import json
import secrets
import shutil
import threading
from time import monotonic
from urllib.parse import urlsplit
import webbrowser
import numpy as np

from geometry import ROOT, DATA, relative_rotation
from simulate import Scanner, perturbation, seed_for, native_file
from infer import solve
from full_model import estimate_3d
from fetch_data import file_ok, manifest
from run_experiment import CONFIG
from references import manual

LOCK=threading.Lock()
TOKEN=secrets.token_urlsafe(24)
APP="/scout-lab/index.html"
ALLOWED=frozenset(CONFIG["held_out"])
TYPES={".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",
       ".js":"application/javascript; charset=utf-8",".json":"application/json; charset=utf-8",
       ".md":"text/plain; charset=utf-8",".csv":"text/csv; charset=utf-8",".png":"image/png",
       ".txt":"text/plain; charset=utf-8",".gz":"application/gzip"}


def checked_source(subject):
    """Portable demos store the source only once, wrapped in the offline viewer file."""
    if subject not in ALLOWED:
        raise ValueError("Unknown participant")
    if not (DATA/"metadata/snsx.xml").is_file():
        raise FileNotFoundError("Missing local manifest")
    catalog={item["name"]:item for item in manifest()}
    src=native_file(subject)
    meta=catalog[src.name]
    labels=DATA/"ds004470"/(subject+"_afids.fcsv")
    if not file_ok(labels,catalog[labels.name]["size"],catalog[labels.name]["md5"]):
        raise FileNotFoundError("Missing AFIDs")
    if not src.exists():
        wrapper=ROOT/"assets/volumes"/(subject+".js")
        record=wrapper.read_bytes()
        prefix=('globalThis.receiveVolume("'+subject+'","'+meta["md5"]+'","').encode("ascii")
        if not record.startswith(prefix) or not record.endswith(b'");\n'):
            raise ValueError("Bad viewer resource")
        pending=src.with_suffix(".restoring")
        pending.write_bytes(base64.b64decode(record[len(prefix):-4],validate=True))
        if not file_ok(pending,meta["size"],meta["md5"]):
            raise ValueError("Bad embedded NIfTI")
        pending.replace(src)
    if not file_ok(src,meta["size"],meta["md5"]):
        raise ValueError("Source image checksum mismatch")
    return src


def calculate(subject,seed):
    """Repeat estimation from scratch. Neither model receives simulation truth."""
    if subject not in ALLOWED or type(seed) is not int or not 1<=seed<=999999999:
        raise ValueError("Invalid subject or seed")
    start=monotonic()
    motion=perturbation(subject,1,seed)
    sim=Scanner.from_file(checked_source(subject),motion)
    packet=sim.scout(seed_for(subject,1,seed))
    # Serialize the packet to keep the exact same two-array boundary as infer.py.
    with BytesIO() as tmp:
        np.savez(tmp,**packet)
        tmp.seek(0)
        A=solve(tmp)
        tmp.seek(0)
        C=solve(tmp,model="calibrated")
    volume,aff=sim.volume(CONFIG["control_input_mm"])
    B,quality_b=estimate_3d(volume,aff)
    del volume
    # Only now derive the evaluation-only frame and the renderer's pull matrix.
    truth,ref=manual(subject,motion)
    poses={"A":A["scanner_from_atlas"],"B":B,"C":C["scanner_from_atlas"],
           "manual":ref,"identity":np.eye(4)}
    quality={"A":A["diagnostics"],"B":quality_b,"C":C["diagnostics"]}
    scouts=[base64.b64encode(np.clip(np.rint(s*230),0,255).astype("u1").tobytes()).decode("ascii")
            for s in packet["images"]]
    return {"subject":subject,"trial":"seed-"+str(seed),"seed":seed,
            "motion":relative_rotation(motion,np.eye(4)),"shift":float(np.linalg.norm(motion[:3,3])),
            "scanner_from_native":motion,"voxelFromScanner":np.linalg.inv(sim.voxel_to_scanner),
            "scanner_from_atlas":poses,"quality":quality,"scouts":scouts,
            "landmarks":{"AC":truth[0],"PC":truth[1]},"seconds":round(monotonic()-start,2)}


def encode(record):
    return json.dumps(record,separators=(",",":"),ensure_ascii=False,allow_nan=False,
        default=lambda x:x.tolist() if isinstance(x,np.ndarray) else x.item()).encode("utf8")


def catalog():
    files={}
    allowed_dirs={ROOT/"ui":{".js",".css"},ROOT/"assets":{".js"},ROOT/"assets/volumes":{".js"},
                  ROOT.parent/"atlas-agent":{".js",".html",".css"},ROOT.parent/"atlas-agent/voice":{".js",".txt"},
                  ROOT/"results/figures":{".png"}}
    for directory,extensions in allowed_dirs.items():
        if not directory.is_dir():continue
        for p in directory.iterdir():
            if p.is_file() and p.suffix in extensions and p.resolve().parent==directory.resolve():
                files["/"+p.relative_to(ROOT.parent).as_posix()]=p
    for name in ["index.html","report.html","README.md","protocol.json",
                 "results/held_out/evaluation/paired.csv","results/held_out/evaluation/dataset.csv",
                 "results/held_out/evaluation/verification.json","results/translation_only/evaluation/paired.csv",
                 "results/held_out/sub-C013/pose-1/scouts/geometry.json",
                 "results/held_out/sub-C013/pose-1/A/registration.json","results/held_out/sub-C013/pose-1/A/plan.json",
                 "results/held_out/sub-C013/pose-1/A/stack.nii.gz","results/held_out/sub-C013/pose-1/B/stack.nii.gz"]:
        if (ROOT/name).is_file():files["/scout-lab/"+name]=ROOT/name
    return files


class Lab(BaseHTTPRequestHandler):
    server_version="ScoutLab"
    def log_message(self,*args):
        pass

    @property
    def host(self):return "127.0.0.1:"+str(self.server.server_port)

    def headers_for(self,status,length,content_type):
        self.send_response(status)
        self.send_header("Content-Length",str(length))
        self.send_header("Content-Type",content_type)
        self.send_header("Cache-Control","no-store")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.end_headers()

    def payload(self,status,data):
        b=encode(data)
        self.headers_for(status,len(b),TYPES[".json"])
        if self.command!="HEAD":self.wfile.write(b)

    def do_GET(self):
        if self.headers.get("Host")!=self.host:return self.send_error(403)
        key=urlsplit(self.path).path
        if key=="/":
            self.send_response(302);self.send_header("Location",APP);self.end_headers()
            return
        file=self.server.files.get(key)
        if not file or not file.is_file():return self.send_error(404)
        if key==APP:
            body=file.read_text(encoding="utf-8").replace("<head>",'<head>\n  <meta name="scout-live" content="'+TOKEN+'">',1).encode("utf-8")
            self.headers_for(200,len(body),TYPES[".html"])
            if self.command!="HEAD":self.wfile.write(body)
            return
        self.headers_for(200,file.stat().st_size,TYPES[file.suffix])
        if self.command=="HEAD":return
        try:
            with file.open("rb") as f:shutil.copyfileobj(f,self.wfile,1024*256)
        except (ConnectionResetError,BrokenPipeError,ConnectionAbortedError):
            pass

    do_HEAD=do_GET

    def do_POST(self):
        if (self.path!="/scout-lab/estimate" or self.headers.get("Host")!=self.host or
            self.headers.get("Origin")!="http://"+self.host or self.headers.get_content_type()!="application/json"
            or not secrets.compare_digest(self.headers.get("X-Scout-Lab","").encode("utf8"),TOKEN.encode("ascii"))):
            return self.send_error(403)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=512:raise ValueError()
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict) or set(body)!={"subject","seed"}:raise ValueError()
            s=body["subject"];seed=body["seed"]
            if not isinstance(s,str) or s not in ALLOWED or type(seed) is not int or not 1<=seed<=999999999:
                raise ValueError()
        except (TypeError,ValueError):
            return self.payload(400,{"error":"样本或种子无效。"})
        if not LOCK.acquire(blocking=False):
            return self.payload(409,{"error":"本机已有计算正在进行，请稍后重试。"})
        try:
            print("Estimating",s,"seed",seed,flush=True)
            result=calculate(s,seed)
            print("Ready",s,"seed",seed,result["seconds"],"s",flush=True)
        except Exception as err:
            print("Estimation failed",type(err).__name__,str(err),flush=True)
            return self.payload(500,{"error":"未能完成配准。请检查本地数据、标注和模型，原摆位仍可使用。"})
        finally:
            LOCK.release()
        try:self.payload(200,result)
        except (ConnectionAbortedError,BrokenPipeError,ConnectionResetError):pass


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--open",action="store_true",help="Open the local workspace in the default browser")
    parser.add_argument("--stop-on-enter",action="store_true",help="Also close the demo when Enter is pressed")
    args=parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1",args.port),Lab) as server:
        server.files=catalog()
        url="http://127.0.0.1:"+str(server.server_port)+APP
        print(url,flush=True)
        print("Offline research simulation. Press Ctrl+C to stop.",flush=True)
        if args.open:webbrowser.open(url)
        if args.stop_on_enter:
            def stop():
                try:input()
                except (EOFError,KeyboardInterrupt):return
                server.shutdown()
            threading.Thread(target=stop,daemon=True).start()
        try:server.serve_forever()
        except KeyboardInterrupt:pass


if __name__=="__main__":
    main()

