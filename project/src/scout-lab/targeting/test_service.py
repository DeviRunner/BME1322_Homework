"""Regression test against the local service only, with a disposable ephemeral port."""
import threading,json,http.client,re
from pathlib import Path
from geometry import read_json
from .build_view import OUTPUT
from .live import create
from .experiment import RUN,STUDIES

def check():
    with create(0) as service:
        thread=threading.Thread(target=service.serve_forever,daemon=True)
        thread.start()
        try:
            base=service.authority
            con=http.client.HTTPConnection(base,timeout=120)
            con.request("GET","/")
            r=con.getresponse()
            buf=r.read()
            assert r.status==200 and b"__LIVE_KEY__" not in buf and b"__LIVE_SUBJECTS__" not in buf
            assert b'chu-12' in re.search(br'<meta name="atlas-subjects" content="([^"]+)">',buf).group(1)
            token=re.search(br'<meta name="atlas-local" content="([A-Za-z0-9_-]+)">',buf).group(1)
            def post(req,valid=True):
                cli=http.client.HTTPConnection(base,timeout=90)
                cli.request("POST","/run",json.dumps(req),{"Content-Type":"application/json",
                    "X-Atlas-Local":token if valid else b"bad-token","Origin":"http://"+base})
                r=cli.getresponse()
                data=json.loads(r.read())
                return r.status,data
            obj=dict(text=STUDIES[0]["title"],mode="title",subject="chu-12",choice="hippocampus",follow=True)
            assert post(obj,False)[0]==403
            assert post({**obj,"subject":"../../data"})[0]==400
            assert post({**obj,"text":"记忆与学习有什么关系？","choice":""})[0]==422
            status,data=post(obj)
            assert status==200,data.get("error")
            stored=read_json(RUN/"chu-12/hippocampus/prediction.json")
            for k in ["base","local","strict"]:
                plan=data["series"][k]["plan"]
                reference=stored[k]['plan']
                assert plan["preview"]==reference["preview"]
                import numpy as np
                np.testing.assert_allclose([s["centerRAS"] for s in plan["slices"]],[s["centerRAS"] for s in reference["slices"]],atol=1e-7)
                assert data["series"][k]["T1"]["image"].startswith("data:image/")
                assert data["series"][k]["T1"]["mask"].startswith("data:image/")
            assert "score" not in data and len(data["first"])==3 and len(data["localizer"])==9 and data["rerank"]==18
            print("OK: fresh title request, 3+9, all slice centers, review flags, isolated HTTP request validation")
            for text,follow in [("全脑横断位，胼胝体前后缘，层厚5毫米",True),("观察左侧丘脑，横断位，只覆盖目标区，层厚2毫米",False)]:
                status,data=post(dict(text=text,mode="command",subject="sub-C032",choice="",follow=follow))
                assert status==200,data.get("error")
                assert len(data["localizer"])==(9 if follow else 0)
                assert ("local" in data["series"])==follow
                assert data["series"]["base"]["plan"]["basis"]==("callosal" if follow else "acpc")
                print("OK:",text,list(data["series"]))
            status,data=post(dict(text="Hippocampal subfields",mode="title",subject="chu-07",choice="",follow=True))
            assert status==200 and data["subject"]=="chu-07"
            locked=read_json(RUN.parent/"validation_v1/chu-07/C.json")
            for k in ["base","local","strict"]:
                assert data["series"][k]["plan"]["preview"]==locked[k]["plan"]["preview"]
                np.testing.assert_allclose(data["series"][k]["plan"]["centerRAS"],locked[k]["plan"]["centerRAS"],atol=1e-7)
            print("OK: validation subject 07, first run only")
        finally:
            service.shutdown()
            thread.join()
if __name__=="__main__":check()
