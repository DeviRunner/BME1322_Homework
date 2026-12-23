"""Freeze identities without looking at images, then download just those T1 files."""
import re,sys
from abc_eval.ixi import index_path, cat, download, url, TAR, download_batch
from . import ROOT, MAN, HERE, LOCAL, LOCK, load, save, sha, sign, verify_files

def select():
    sources = [MAN/p for p in ('subjects.json','development_people.json','images.json')]
    sources += [ROOT/'generalize/cohort.json',ROOT/'proposal_eval/data/split.json']
    excluded=sorted({s for f in sources for s in re.findall(r'IXI[0-9]{3}',f.read_text(encoding='utf8'))})
    pool=sorted([e for e in cat('T1') if e['site']=='Guys' and e['id'] not in excluded],key=lambda e:int(e['id'][3:]))
    assert len(excluded)==144 and len(pool)==len({e['id'] for e in pool})==221
    chosen=pool[:40]
    assert not any(e['id'] in excluded for e in chosen)
    files=sources+[index_path('T1'),HERE/'select.py',ROOT/'abc_eval/ixi.py',ROOT/'abc_eval/models/cnn/portable.npz',
        ROOT/'abc_eval/models/fit.json',ROOT/'abc_eval/models/pyramid/index.json',ROOT/'proposal_eval/data/atlas.json',
        ROOT/'scan_agent/scanner.py',ROOT/'simulate.py',ROOT/'abc_eval/engine.py',ROOT/'abc_eval/portable.py',
        ROOT/'acquired_eval/nfbs_regions.py',ROOT/'acquired_eval/local/synthseg-2.0.onnx']
    save(LOCK,dict(cohort='IXI',source='https://brain-development.org/ixi-dataset/',license='CC BY-SA 3.0',
        study="Exploratory cohort change after the previous analysis. Not an independent site or a new confirmatory test.",
        criterion="Guy's Hospital Philips 1.5 T T1, first 40 eligible numeric IDs in the existing 465-entry T1 index. Exclude all previously used IXI IDs across contrasts. No filtering by image centre, scores or warnings.",
        excluded=excluded,eligible=len(pool),subjects=chosen,archive=url('T1'),archive_size=TAR['T1'],
        inference="No added motion. Three simulated scouts at native physical zero. Fixed B registration with automatic contrast selection. Whole-brain sagittal production C path, 220 mm square. No recentering.",
        reference="Independent offline SynthSeg 2.0 bilateral caudate, putamen, thalamus and hippocampus centroids on 1 mm RAS. Score all 8 for both endpoints. These are automatic proxies, not human landmarks.",
        statistics="Same k within each cohort. 2D RMS over all unordered subject pairs and corresponding targets. Native grid versus actual 220 mm output. 20000 subject bootstrap samples and 200000 paired label swaps, Holm across 3 cohorts per endpoint. Keep all warnings.",
        files=sign(files)),True)
    print('frozen',sha(LOCK),len(chosen),chosen[0]['id'],chosen[-1]['id'],sum(e['size'] for e in chosen))

def source(e):
    return LOCAL/'images'/ (e['id']+'.nii.gz')

def get(e):
    download(source(e),url('T1'),e['offset'],e['size'],TAR['T1'],e['etag'])

def fetch():
    spec=load(LOCK)
    verify_files(spec['files'])
    download_batch(get,spec['subjects'],4)
    paths={e['id']:sha(source(e)) for e in spec['subjects']}
    assert len(paths)==len(set(paths.values()))==40
    previous=' '.join((ROOT/f).read_text(encoding='utf8') for f in spec['files'] if f.endswith('.json'))
    assert not any(h in previous for h in paths.values())
    save(HERE/'download.json',dict(protocol=sha(LOCK),sha256=paths),True)
    print('40 distinct image hashes, no overlap with the historical manifests.')

if __name__=='__main__':
    {'select':select,'fetch':fetch}[sys.argv[1]]()
