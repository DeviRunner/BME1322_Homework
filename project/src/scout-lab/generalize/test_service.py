"""Offline loopback smoke test. No data or requests leave this computer."""
import threading,json,http.client,re
import numpy as np
from geometry import Stack,read_json,array
from targeting.live import create
from targeting.run import ALLOWED,default_model
from targeting.agent import prompt
from . import HERE,OUT,WORK
from .study import verify,stored
from .collect import read

def test():
    selected=verify()["selected"]
    group=read(HERE/"cohort.json")
    d=read(OUT/"summary.json")
    assert set(group["splits"]["test"]).issubset(ALLOWED)
    assert not (set(group["splits"]["valid"]+group["splits"]["train"])&set(ALLOWED))
    with create(0) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            host=server.authority
            con=http.client.HTTPConnection(host,timeout=100)
            con.request("GET","/")
            ans=con.getresponse()
            text=ans.read()
            assert ans.status==200 and b"__LIVE_" not in text
            assert b'id="initial"' in text and b'c2' in text
            for key,expected in [("models","calibrated,mni,c2"),("default",default_model())]:
                assert (f'<meta name="atlas-{key}" content="{expected}">').encode() in text
            assert default_model()==("c2" if d["preferred"]=="C2" else "calibrated")
            del text
            def ask(k,initial,query,more=False):
                c=http.client.HTTPConnection(host,timeout=180)
                c.request("POST","/run",json.dumps(dict(subject=k,mode="command",text=query,
                        choice="",follow=more,initial=initial)),{"Origin":"http://"+host,
                        "X-Atlas-Local":server.secret,"Content-Type":"application/json"})
                r=c.getresponse()
                return r.status,json.loads(r.read())
            query="全脑横断位，AC-PC，层厚5毫米"
            code,real=ask("prisma-01","c2",query)
            assert code==200 and real["realScout"] and len(real["first"])==3
            archive=read(HERE/"example/prisma3T/predictions.json")["C2"]
            frame=Stack.from_plan(prompt(query,"command","")["plan"]).transform(archive["scanner_from_atlas"])
            np.testing.assert_allclose(real["series"]["base"]["plan"]["centerRAS"],frame.center,atol=2.e-6)
            print("Prisma 3T real scouts confirmed",flush=True)
            assert ask("IXI002","other",query)[0]==400
            assert ask(group["splits"]["train"][0],"c2",query)[0]==400
            code,error=ask("sub-124","c2",query)
            assert code==422 and "解剖" in error["error"]
            print("Input checks passed",len(ALLOWED),"allowed volumes",default_model(),flush=True)
            for k,initial,txt,follow in [
                ("IXI002","c2",query,False),("IXI002","calibrated",query,False),
                ("ucla-11112","c2","观察左侧丘脑，横断位，只覆盖目标区，层厚2毫米",False),
                ("sub-C032","c2","全脑横断位，胼胝体前后缘，层厚5毫米",True),
                ("sub-087","c2",query,False)]:
                site=next((r["site"] for r in group["records"] if r["id"]==k),"SNSX" if k.startswith("sub-C") else "LHSCPD")
                cached=read(stored(site,k,1))["models"][selected if initial=="c2" else "C"]
                code,obj=ask(k,initial,txt,follow)
                assert code==200,(code,obj.get("error"))
                assert obj["initial"]==("C2" if initial=="c2" else "C")
                assert len(obj["first"])==3 and len(obj["localizer"])==(9 if follow else 0)
                assert "score" not in obj and "registration" not in obj
                assert obj["quality"]["model"]==cached["diagnostics"]["model"]
                plan=Stack.from_plan(prompt(txt,"command","")["plan"]).transform(array(cached["scanner_from_atlas"]))
                actual=obj["series"]["base"]["plan"]
                np.testing.assert_allclose(actual["centerRAS"],plan.center,atol=2e-6)
                np.testing.assert_allclose(actual["sliceDirection"],plan.n,atol=2e-6)
                assert obj["series"]["base"]["T1"]["image"].startswith("data:image/")
                print(k,initial,actual["basis"],len(obj["localizer"]),"OK",flush=True)
        finally:server.shutdown()
if __name__=="__main__":test()
