"""Loopback-only desktop simulator. Start with python -m scan_agent.app."""
import os
for key,value in [('OPENBLAS_NUM_THREADS','1'),('MKL_NUM_THREADS','1'),('OMP_NUM_THREADS','2')]:os.environ[key]=value
import argparse, base64, json, secrets, time, threading, webbrowser, logging
from functools import lru_cache
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .scanner import Visit,HERE,pool,encode
from .openai_intent import MODELS, MODEL
from .protocols import GuideService as SemanticService, FILE as PROTOCOLS
from geometry import ROOT

ATLAS=ROOT.parent/'atlas-agent'
WEB=HERE/'web'
MEDIA={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8',
       '.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.webp':'image/webp'}
PAGES={('/'+p):(WEB/p) for p in ('studio.css','workflow.js','guides.css','guides.js','protocol-plan.js','indirect-data.js','indirect.js','language.js','recommend.js','scenes.js','controls.js','semantic.js','mark.svg',
                                 'speech-tokens.js','axial.webp','coronal.webp','sagittal.webp')}
PAGES['/protocols.json']=PROTOCOLS
MEDIA['.json']='application/json; charset=utf-8'
for name in ('anatomy','intent','agent','volume','planner','planning-intent',
             'atlas-data','brain-envelope','stack-render','speech'):
    PAGES['/atlas/'+name+'.js']=ATLAS/(name+'.js')
for name in ('vosk.js','mandarin-0.js','mandarin-1.js'):
    PAGES['/voice/'+name]=ATLAS/'voice'/name
API={'/api/visit','/api/scout','/api/prescribe','/api/scan','/api/nifti','/api/end','/api/pulse'} | SemanticService.routes

@lru_cache(maxsize=1)
def speech_scripts():
    """Serve the bundled Vosk worker separately so the document never needs JS eval."""
    original=PAGES['/voice/vosk.js'].read_bytes()
    prefix,sep,tail=original.partition(b"var WorkerFactory = createBase64WorkerFactory('")
    code,end,suffix=tail.partition(b"', null, false);")
    if not sep or not end:raise ValueError('Unexpected Vosk bundle')
    client=prefix+b'function WorkerFactory(opts){return new Worker("/voice/recognizer.js",opts);}'+suffix
    return {'/voice/vosk.js':client,'/voice/recognizer.js':base64.b64decode(code,validate=True)}

class Handler(BaseHTTPRequestHandler):
    server_version='AtlasMRI'
    def log_message(self,*args):pass
    def respond(self,status,data,kind='application/json; charset=utf-8'):
        body=data if isinstance(data,bytes) else encode(data)
        csp=("default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
             "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
             "connect-src 'self' blob: data:; worker-src 'self'; media-src 'self' blob:")
        if self.path=='/voice/recognizer.js':
            # Emscripten in vosk-browser 0.0.8 generates embind functions at runtime.
            # No HTTP endpoints, imported scripts or further workers in this worker.
            csp=("default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
                 "script-src 'unsafe-eval'; connect-src blob: data:; worker-src 'none'")
        self.send_response(status)
        for k,v in [('Content-Type',kind),('Content-Length',str(len(body))),
          ('Cache-Control','no-store' if self.path in API|{'/'} else 'private, max-age=0, must-revalidate'),
          ('X-Frame-Options','DENY'),('X-Content-Type-Options','nosniff'),
          ('Cross-Origin-Resource-Policy','same-origin'),('Referrer-Policy','no-referrer'),
          ('Permissions-Policy','camera=(), geolocation=(), microphone=(self)'),
          ('Content-Security-Policy',csp)]:
            self.send_header(k,v)
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionAbortedError,ConnectionResetError):pass
    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:return self.respond(403,{'error':'仅限本机访问。'})
        if self.path=='/':
            self.server.touch()
            return self.respond(200,self.server.page,MEDIA['.html'])
        if self.path in ('/voice/vosk.js','/voice/recognizer.js'):
            try:return self.respond(200,speech_scripts()[self.path],MEDIA['.js'])
            except (OSError,ValueError):return self.respond(404,{'error':'缺少离线识别器。'})
        if self.path in PAGES:
            src=PAGES[self.path]
            if src.is_file():return self.respond(200,src.read_bytes(),MEDIA[src.suffix])
        self.respond(404,{'error':'未找到资源。'})
    def do_POST(self):
        srv=self.server
        if (self.path not in API or self.headers.get('Host')!=srv.host
             or self.headers.get('Origin')!='http://'+srv.host or self.headers.get_content_type()!='application/json'
             or not secrets.compare_digest(self.headers.get('X-Atlas-App','').encode(),srv.key)):
            return self.respond(403,{'error':'请从本机扫描界面发起操作。'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 1<=length<=96000:raise ValueError()
            data=json.loads(self.rfile.read(length))
            if type(data) is not dict:raise ValueError()
        except (TypeError,ValueError,RecursionError):
            return self.respond(400,{'error':'请检查请求数据。'})
        srv.touch()
        if self.path=='/api/pulse':return self.respond(200,{'ok':True})
        try:
            if self.path in srv.ai.routes:
                result=srv.ai.action(self.path,data)
            else:
                with srv.mutex:
                    result=srv.action(self.path,data)
            if result is None:return self.respond(410,{'error':'扫描会话已过期。请返回图谱重新确认。'})
            if isinstance(result,bytes):return self.respond(200,result,'application/octet-stream')
            return self.respond(200,result)
        except ValueError as err:
            msg=str(err)
            if msg.isascii() or len(msg)>150:msg='未能生成该层组，建议调整覆盖范围后重试。'
            self.respond(422,{'error':msg})
        except (KeyError,TypeError,OverflowError,IndexError):
            self.respond(422,{'error':'规划参数无效，请返回图谱重新确认。'})
        except Exception:
            if self.path in srv.ai.routes:
                return self.respond(500,{'error':'语义服务未完成，请检查 API 设置或切换到本地模式。'})
            logging.exception('simulation')
            self.respond(500,{'error':'本次模拟未完成。请重新尝试，或新建扫描。'})
        finally:srv.touch()

class App(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,port=0,inputs=None,start_model=None):
        self.sources=pool() if inputs is None else inputs
        if not self.sources:raise RuntimeError('没有找到本地全脑数据，请先解压完整项目。')
        self.key=secrets.token_urlsafe(32).encode('ascii')
        if start_model is not None and start_model not in MODELS:
            raise ValueError('未知的启动模型。')
        self.page=((WEB/'index.html').read_bytes().replace(b'__LOCAL_KEY__',self.key)
                   .replace(b'__AI_START__',(start_model or 'local').encode('ascii')))
        self.mutex=threading.Lock()
        self.ai=SemanticService()
        self.sessions={}
        self.last=None
        self.touch()
        super().__init__(('127.0.0.1',port),Handler)
        self.host=f'127.0.0.1:{self.server_port}'
    def touch(self):self.activity=time.monotonic()
    def expire(self):
        now=time.monotonic()
        for k in list(self.sessions):
            if now-self.sessions[k].touch>7200:self.sessions.pop(k)
    def action(self,route,data):
        self.expire()
        if route=='/api/visit':
            while len(self.sessions)>=3:
                oldest=min(self.sessions,key=lambda k:self.sessions[k].touch)
                del self.sessions[oldest]
            # Draw once on entry into localization, independent of prompt, geometry or model score.
            possible=[s for s in self.sources if s!=self.last] or list(self.sources)
            while possible:
                source=secrets.choice(possible)
                try:visit=Visit(source)
                except (OSError,ValueError):
                    possible.remove(source)
                    continue
                self.last=source
                self.sessions[visit.token]=visit
                return {'id':visit.token}
            raise ValueError('未能读取全脑影像，请检查本地文件。')
        k=data.get('id')
        if not isinstance(k,str):raise ValueError('无效的会话。')
        if route=='/api/end':
            self.sessions.pop(k,None)
            return {'ok':True}
        if k not in self.sessions:return None
        visit=self.sessions[k]
        visit.touch=time.monotonic()
        if route=='/api/scout':return visit.localize()
        if route=='/api/prescribe':return visit.prescribe(data.get('plan'))
        if route=='/api/scan':return visit.scan(data.get('ticket'))
        if route=='/api/nifti':return visit.nifti(data.get('ticket'))
        raise ValueError('未知操作。')

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument('--no-open',action='store_true')
    arg.add_argument('--openai',nargs='?',choices=MODELS,const=MODEL,help='Enable a text-only model on submit')
    arg.add_argument('--port',type=int,default=0)
    arg.add_argument('--idle',type=int,default=480,help='Idle timeout after the last connected page, seconds. Set 0 to disable.')
    args=arg.parse_args()
    with App(args.port,start_model=args.openai) as service:
        url='http://'+service.host+'/'
        print('Atlas MRI   |   Local simulation   |  ',url,flush=True)
        if not args.no_open:webbrowser.open(url)
        if args.idle>0:
            def monitor():
                while True:
                    time.sleep(min(15,args.idle))
                    if time.monotonic()-service.activity>args.idle and not service.mutex.locked() and not service.ai.lock.locked():
                        service.shutdown()
                        return
            threading.Thread(target=monitor,daemon=True).start()
        try:service.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
