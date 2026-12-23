"""No external calls and no credential access. Validate the protocol allowlist and locks."""
import unittest,json
from unittest.mock import patch
from .. import protocols as kb
from .. import openai_intent as api

def request(**kwargs):
    d=dict(mode='retrieve',target='hippocampus',side='both',plane='coronal',
           basis='stem',question='观察两侧海马的内部形态',model=api.MODEL,lockBasis=False,lockPlane=False)
    return {**d,**kwargs}
def fake(d,candidates):
    return dict(id='hip_short',model=d['model'],usage={})

class TestProtocols(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(kb.RECORDS),18)
        self.assertEqual(len(kb.ACTIVE),10)
        for k,c in kb.RECORDS.items():
            self.assertTrue(c['refs'] and c['guide'] and c['when'] and c['limit'])
            for ref in c['refs']:
                self.assertIn(ref['source'],kb.CATALOG['sources'])
        self.assertNotIn('pc_mrv',kb.ACTIVE)
        self.assertNotIn('tof_mrv',kb.ACTIVE)
        self.assertNotIn('sella',kb.ACTIVE)

    def test_never_send_local_or_fixed(self):
        with patch.object(api.credentials,'get_key',side_effect=AssertionError('offline vault access')):
            for d in (request(model=None),request(mode='fixed'),request(lockBasis=True,lockPlane=True),
                      request(target='whole',side='none',plane='sagittal',basis='midline',lockPlane=True)):
                result=kb.GuideService().action('/api/protocol/resolve',d)
                self.assertIsNone(result['decision'])

    def test_user_plane_and_baseline(self):
        for basis,plane in kb.PLANES.items():
            for mode in ('retrieve','fixed'):
                d=request(plane=plane,basis=basis,mode=mode,lockPlane=True,lockBasis=True)
                self.assertEqual(kb.resolve(d,fake)['basis'],basis)
        d=request(plane='sagittal',basis='midline',lockPlane=True)
        self.assertEqual(kb.resolve(d,fake)['basis'],'midline')
        for k in ('sss','callosum'):
            d=request(target=k,side='none',plane='sagittal',basis='midline')
            self.assertEqual(kb.resolve(d,fake)['basis'],'midline')

    def test_grounded_choice(self):
        d=request()
        r=kb.resolve(d,fake)
        self.assertEqual((r['basis'],r['plane']),('perpendicular','coronal'))
        self.assertIn('hip_short',[m['id'] for m in r['candidates']])
        self.assertLessEqual(len(r['candidates']),4)
        for bad in ('pc_mrv','arbitrary','posterior_profile'):
            with self.assertRaises(ValueError):
                kb.resolve(d,lambda *x:{'id':bad})
        self.assertEqual(kb.resolve(d,lambda *x:{'id':'keep'})['basis'],'stem')

    def test_payload(self):
        d=request()
        body=kb.selection_payload(d,kb.rank(d))
        self.assertFalse(body['store'])
        self.assertEqual(body['input'],d['question'])
        self.assertTrue(body['text']['format']['strict'])
        self.assertEqual(set(body['text']['format']['schema']['required']),{'protocol_id'})
        self.assertNotIn('http',body['instructions'])
        self.assertNotIn('centerRAS',body['instructions'])
        with self.assertRaises(ValueError):kb.prepare(request(question='sk-'+'example'*9))
        with self.assertRaises(ValueError):kb.prepare(request(extra='untrusted'))
        with self.assertRaises(ValueError):kb.prepare(request(target='unlisted'))
        with self.assertRaises(ValueError):kb.prepare(request(model='unlisted'))

    def test_unlisted_output(self):
        def result(obj):
            return json.dumps(dict(status='completed',model=api.MODEL,output=[
                dict(type='message',content=[dict(type='output_text',text=json.dumps(obj))])]))
        self.assertEqual(kb.parse_selection(result({'protocol_id':'hip_short'}),api.MODEL,['hip_short'])['id'],'hip_short')
        for obj in (dict(protocol_id='hip_long'),dict(protocol_id='hip_short',x=1),dict(protocol_id='pc_mrv')):
            with self.assertRaises(ValueError):kb.parse_selection(result(obj),api.MODEL,['hip_short'])
