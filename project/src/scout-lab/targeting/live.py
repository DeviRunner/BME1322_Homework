"""On-demand local teaching UI. Bind exclusively to loopback, no file-serving API."""
import argparse
import json
import numpy as np
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import secrets,threading,webbrowser,time
from .run import simulate,ALLOWED,INITIAL,EXTRA,default_model
from .build_view import OUTPUT

class Lab(BaseHTTPRequestHandler):
    server_version="AtlasTargetLab"
    def log_message(self,*args):pass
    def reply(self,status,body,mime="application/json"):
        if not isinstance(body,bytes):
            def encode(x):
                if isinstance(x,np.ndarray):return x.tolist()
                if isinstance(x,np.generic):return x.item()
                raise TypeError(type(x).__name__)
            body=json.dumps(body,default=encode,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        for k,v in {"Content-Type":mime+"; charset=utf-8","Content-Length":len(body),
                    "X-Content-Type-Options":"nosniff","Cache-Control":"no-store",
                    "X-Frame-Options":"DENY","Cross-Origin-Resource-Policy":"same-origin",
                    "Referrer-Policy":"no-referrer"}.items():self.send_header(k,str(v))
        self.end_headers()
        try:self.wfile.write(body)
        except (ConnectionResetError,BrokenPipeError):pass

    def do_GET(self):
        if self.headers.get("Host")!=self.server.authority:return self.reply(403,{"error":"origin"})
        if self.path=="/":
            return self.reply(200,self.server.page,"text/html")
        return self.reply(404,{"error":"unknown"})

    def do_POST(self):
        if (self.path!="/run" or self.headers.get("Host")!=self.server.authority
                or self.headers.get("Origin")!="http://"+self.server.authority
                or not secrets.compare_digest(self.headers.get("X-Atlas-Local","").encode(),self.server.secret.encode())
                or self.headers.get_content_type()!="application/json"):
            return self.reply(403,{"error":"请从本机实验页运行。"})
        try:
            n=int(self.headers.get("Content-Length",0))
            if not 1<=n<=4096:raise ValueError()
            obj=json.loads(self.rfile.read(n))
            if type(obj) is not dict:raise ValueError()
            obj.setdefault("initial","calibrated")
            if set(obj)!={"subject","mode","text","choice","follow","initial"} or not all(isinstance(obj[k],str) for k in ("subject","mode","text","choice","initial")):raise ValueError()
            if obj["initial"] not in INITIAL:raise ValueError()
            if obj["subject"] not in ALLOWED or type(obj["follow"]) is not bool:raise ValueError()
        except (TypeError,ValueError):
            return self.reply(400,{"error":"无效的本机任务。"})
        if not self.server.lock.acquire(blocking=False):return self.reply(409,{"error":"本机有一项运行中的任务，请稍后再试。"})
        try:
            answer=simulate(**obj,display=True)
            return self.reply(200,answer)
        except ValueError as e:
            msg=str(e)[:250]
            if msg=="Visible anatomy too small":msg="原点三片内可见解剖范围过小，无法可靠定位。请复核定位像。"
            return self.reply(422,{"error":msg})
        except Exception as e:
            print("failed",type(e).__name__,str(e)[:240],flush=True)
            return self.reply(500,{"error":"运行失败，请查看本地终端中的错误信息。"})
        finally:self.server.lock.release()

def create(port):
    svc=ThreadingHTTPServer(("127.0.0.1",port),Lab)
    svc.authority="127.0.0.1:"+str(svc.server_port)
    svc.secret=secrets.token_urlsafe(32)
    svc.page=OUTPUT.read_bytes().replace(b"__LIVE_KEY__",svc.secret.encode(),1)
    svc.page=svc.page.replace(b"__LIVE_SUBJECTS__",",".join(ALLOWED).encode("ascii"),1)
    svc.page=svc.page.replace(b"__LIVE_MODELS__",",".join(INITIAL).encode("ascii"),1)
    svc.page=svc.page.replace(b"__LIVE_DEFAULT__",default_model().encode("ascii"),1)
    svc.page=svc.page.replace(b"__LIVE_SITES__",",".join(k+"="+EXTRA[k][0] for k in ALLOWED if k in EXTRA).encode("ascii"),1)
    svc.lock=threading.Lock()
    return svc

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=0)
    p.add_argument("--no-open",action="store_true")
    p.add_argument("--seconds",type=int,default=0)
    args=p.parse_args()
    if not ALLOWED:
        raise SystemExit("No T1 found. Run python -m targeting.demo_input or open the offline HTML.")
    with create(args.port) as service:
        uri="http://"+service.authority+"/"
        print("Serving",uri,"only on this computer. Ctrl+C to exit.",flush=True)
        if not args.no_open:webbrowser.open(uri+"#try")
        if args.seconds:
            timer=threading.Timer(args.seconds,service.shutdown)
            timer.daemon=True
            timer.start()
        try:service.serve_forever()
        except KeyboardInterrupt:pass
