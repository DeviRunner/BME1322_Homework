"""Check original hashes, then preserve just the scalar data needed for analysis."""
from pathlib import Path
import hashlib, json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def obj(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def snapshot():
    src=HERE/"inputs"
    src.mkdir(exist_ok=True)
    frozen=ROOT/"indirect_eval/frozen.json"
    scored=ROOT/"indirect_eval/results/scored.json"
    diag=ROOT/"transfer_audit/summary.json"
    sealed=ROOT/"indirect_eval/results/sealed.json"
    assert sha(sealed)==obj(scored)["seal"]
    assert obj(sealed)["freeze"]==sha(frozen)
    for source in [obj(scored)["files"],obj(diag)["checks"]]:
        for fn,h in source.items():
            assert sha(ROOT/fn.replace("\\","/"))==h,fn
    files={}
    for tag,source in (("people.csv","indirect_eval/results/people.csv"),
                       ("paired.csv","transfer_audit/paired.csv"),
                       ("original.json","indirect_eval/results/summary.json")):
        original=ROOT/source
        out=src/tag
        if not out.exists():out.write_bytes(original.read_bytes())
        assert sha(out)==sha(original)
        files[tag]={"path":source,"sha256":sha(original)}
    study=obj(frozen)
    checks={path.relative_to(ROOT).as_posix():sha(path) for path in [frozen,scored,sealed,diag,
            ROOT/"indirect_eval/results/trials.csv",ROOT/"abc_eval/results/manual/trials.csv"]}
    info={"inputs":files,"verified_sources":checks,
          "design":{k:study[k] for k in ["purpose","endpoints","tests","cohorts","comparisons","perturbations"]}}
    p=src/"provenance.json"
    if not p.exists():p.write_text(json.dumps(info,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    assert obj(p)==info
    print("Source hashes checked. Scalar inputs copied to",src)

if __name__=="__main__":
    if not __debug__:raise RuntimeError("Enable checks")
    snapshot()
