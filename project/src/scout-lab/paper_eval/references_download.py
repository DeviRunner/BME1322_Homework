"""Fetch only public open access article text and the missing published NFBS plate.
No MRI source, prompts, identifiers, secrets or outputs are requested or transmitted.
"""
import concurrent.futures as cf, pathlib, urllib.request as net, xml.etree.ElementTree as ET, re
P=pathlib.Path(__file__).resolve().parent/'work'
P.mkdir(exist_ok=True)
def fetch(path,url,kind):
    if path.exists():return True
    try:
        req=net.Request(url,headers={'Accept-Encoding':'identity'})
        with net.urlopen(req,timeout=16) as r: b=r.read(7_000_001)
        assert 500<len(b)<7_000_001
        if kind=='xml':
            assert ET.fromstring(b).find('body') is not None
        else: assert b[:3] in (b'\xff\xd8\xff',b'\x89PN')
        path.write_bytes(b)
        print(path.name,len(b),url,flush=True)
        return True
    except Exception as e:
        print(path.name,type(e).__name__,str(e)[:64],flush=True)
        return False
def go(item):
    s,id=item
    folder=f'PMC{id}.1'
    s3=[f'https://pmc-oa-opendata.s3.amazonaws.com/{folder}/',f'https://s3.amazonaws.com/pmc-oa-opendata/{folder}/']
    xml=P/(s+'.xml')
    urls=[s3[0]+folder+'.xml',f'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC{id}/fullTextXML',s3[1]+folder+'.xml']
    if not any(fetch(xml,u,'xml')for u in urls):return False
    a=ET.parse(xml)
    print(s, ''.join(a.find('.//article-title').itertext())[:120],flush=True)
    if s!='NFBS':return True
    g=a.find('.//fig/graphic').attrib['{http://www.w3.org/1999/xlink}href']
    assert re.fullmatch(r'[a-zA-Z0-9_\-.]+',g)
    if not g.endswith(('.jpg','.png')):g+='.jpg'
    print('NFBS plate',g,flush=True)
    return any(fetch(P/'NFBS1.jpg',u+g,'fig')for u in s3)
if __name__=='__main__':
    with cf.ThreadPoolExecutor(3)as pool:
        results=list(pool.map(go,[('NFBS',5080782),('Tullo',6007088),('Chu',11825668)]))
    print(results)
