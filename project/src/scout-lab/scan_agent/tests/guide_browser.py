"""Local Chromium QA with actual frozen first and second model outputs. No new model calls."""
import os,sys,threading,subprocess,json,hashlib
from unittest.mock import patch
from pathlib import Path
from scan_agent.app import App,HERE
from scan_agent import openai_intent as api
from scan_agent import protocols
from protocol_eval.capture import cache,read,BASE,OUT,tasks
from protocol_eval.run import LOG,POLICY
from .browser import running
CASE='T06-zh'
PROMPT=next(r['question']for r in tasks() if r['id']==CASE)
DIR=HERE/'work/guides_qa'
class Frozen:
    status=200
    calls=[]
    def request(self,method,path,body,headers):
        assert method=='POST' and path=='/v1/responses'
        d=json.loads(body)
        assert d['input']==PROMPT and not d['store']
        name=d['text']['format']['name']
        assert name in ('atlas_protocol','atlas_view')
        self.calls.append(name)
        if name=='atlas_protocol':
            digest=hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()
            entry=next(e for e in read(POLICY)['choose']if e['id']==CASE)
            assert entry['digest']==digest
            a=cache(LOG)[CASE]['answer']
            obj={'protocol_id':a['id']}
        else:
            assert d==api.payload(PROMPT)
            a=cache(BASE)[CASE]['answer']
            obj={k:a[k]for k in api.SCHEMA['required']}
        self.body=json.dumps(dict(status='completed',model=a['servedModel'],usage=a['usage'],
             output=[dict(type='message',content=[dict(type='output_text',text=json.dumps(obj))])])).encode()
    def getresponse(self):return self
    def read(self,*args):return self.body
    def close(self):pass

def main():
    env=dict(os.environ)
    env.setdefault('NODE_PATH',str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'))
    portable='--portable' in sys.argv
    outdir=DIR/('portable' if portable else 'full')
    outdir.mkdir(exist_ok=True,parents=True)
    with patch.object(api,'_connection',Frozen),patch.object(api.credentials,'get_key',lambda:('sk-'+'unit-test-only'*4,'env')):
        with running(portable,False) as url:
            subprocess.run(['node',str(HERE/'tests/guide_browser.cjs'),url,str(outdir),PROMPT,
                            'offline' if portable else 'replay'],env=env,check=True,timeout=250)
    if not portable:assert Frozen.calls==['atlas_view','atlas_protocol'],Frozen.calls
    print('Verified offline UI' if portable else 'Verified both replayed payloads and the GUI export')
if __name__=='__main__':main()
