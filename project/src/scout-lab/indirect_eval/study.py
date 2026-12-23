"""Lock rules, methods, endpoints and cohorts BEFORE allowing label scoring."""
from . import *
import subprocess
import json
from collections import Counter


def audit():
    rows = load(ROSTER)
    ids = {r["id"] for r in rows}
    digests = {r["sha"] for r in rows}
    counts = Counter(r["cohort"] for r in rows)
    assert len(ids) == len(digests) == len(rows) == 60
    assert counts == dict(SNSX=20,LHSCPD=40)
    assert ids <= set(load(MAN/"subjects.json")["historical_protected"])
    images = load(MAN/"images.json")
    others = {s: [(r["id"],r["sha"]) for r in images if r["split"]==s] for s in ("train","valid","reg")}
    others["plan"] = [(r["id"],r["image"]["sha"]) for r in load(MAN/"plan_subjects.json")["rows"]]
    others["paired_field"] = [(r["id"],r["sha"]) for r in load(MAN/"field_images.json")]
    assert not ids.intersection(r["id"] for r in load(MAN/"field_subjects.json"))
    assert not ids.intersection(r["id"] for r in load(MAN/"development_people.json"))
    train_snsx={r["id"] for r in images if r["site"]=="SNSX" and r["split"]=="train"}
    assert len(train_snsx)==12
    out={}
    for name,items in others.items():
        people={i for i,_ in items}
        files={h for _,h in items}
        assert ids.isdisjoint(people) and digests.isdisjoint(files)
        out[name]=dict(people=len(people),files=len(files),shared_id=0,shared_sha256=0)
    return dict(cohorts=counts, people=len(ids), files=len(digests), compared=out,
                historical=True, snsX_train=len(train_snsx))


def freeze():
    if not __debug__:
        raise RuntimeError("Checks must be enabled")
    if LOCK.exists():
        verify()
        return
    assert not INPUT.exists() and not SEALED.exists() and not (WORK/"predictions").exists()
    from scan_agent import indirect,scanner
    assert (ROOT/"scan_agent/web/indirect-data.js").read_text(encoding="utf8")==indirect.script()
    plans=json.loads(subprocess.check_output(["node",str(HERE/"prescribe.cjs")]))
    assert list(plans)==list(TARGETS)
    for k,row in plans.items():
        p=row["plan"]
        st=scanner.checked_plan(p)
        assert p["target"]["key"]==k and not st.target["hasMask"] and st.target["labels"]==[]
        assert (st.count,st.preview,st.thickness,st.basis)==(19,10,1,"midline")
    save(PLANS,plans,True)
    files=[HERE/name for name in ["__init__.py","study.py","acquire.py","predict.py","score.py","metrics.py","prescribe.cjs","plans.json"]]
    files.extend(ROOT/k for k in [
        "geometry.py","estimator.py","simulate.py","references.py","data/atlas/T1w.nii.gz",
        "abc_eval/__init__.py","abc_eval/motion.py","abc_eval/portable.py","abc_eval/pyramid.py",
        "abc_eval/engine.py","abc_eval/prepare.py","generalize/teacher.py",
        "scan_agent/scanner.py","scan_agent/indirect.py","scan_agent/masks.json",
        "scan_agent/web/language.js","scan_agent/web/indirect-data.js","scan_agent/web/indirect.js",
        "targeting/regions.py","targeting/observe.py"])
    files.extend(MAN/k for k in ["manual_subjects.json","images.json","subjects.json","development_people.json",
                                 "plan_subjects.json","field_subjects.json","field_images.json","reg_frozen.json"])
    files.extend(MODELS/k for k in ["cnn/cnn.json","cnn/portable.npz","fit.json","pyramid/index.json"])
    verify_files(load(MODELS/"pyramid/index.json")["files"])
    files.extend(sorted((MODELS/"pyramid").glob("*.npy")))
    assets={k+".js":sha(ROOT.parent/"atlas-agent"/(k+".js")) for k in
            ["atlas-data","anatomy","intent","agent","volume","planner","planning-intent","brain-envelope"]}
    spec=dict(utc=utc(),files=sign(files),shared_atlas=assets,audit=audit(),targets=TARGETS,
        purpose="Retrospective task holdout. No patient AFIDs or template target points in inference. "
                "Reused previous registration audit participants, new objectives, poses and scouts. "
                "The template landmarks were historically public and inspected. Not a prospective or new external cohort.",
        endpoints="Primary: 3D Euclidean error in scanner RAS of the estimated pineal centre vs AFID14, mm. "
                  "PMJ AFID4 is exploratory. No inference about mask Dice, angle or disease.",
        cohorts="Show SNSX n=20 and LHSCPD n=40 separately. No pose-level pseudoreplication, pooling or exclusions.",
        perturbations=dict(namespace=NAMESPACE,trials=TRIALS,translation_mm="each axis U(-10,10)",
            rotation_deg="axis uniformly random, one angle in each third of [0,10), scanner origin",
            data="Native input T1w, no participant recentering. Three 161x161 T1-based scout proxies, 1.5 mm in-plane, 5 mm thick, same noise per pair."),
        inference="Question parsed locally through the GUI modules. Point-free B + C uses the CNN and the frozen "
            "contrast pyramid, plus the visible local anchors. No API. B learned pose partly using 12 distinct "
            "training subjects' manual midline fit including 14 and 4, never test subject AFIDs. A+C uses fixed MNI only.",
        comparisons={
            "anchor":"B + projected posterior commissure for pineal. B + brainstem centroid for PMJ. No relation.",
            "prior":"B + relation only, no local matching.",
            "agent":"B + relation + current C on anchors, with all fallbacks and QC flags retained.",
            "rigid":"A + same relation/C without trained weights, training templates or participant annotations.",
            "labelled":"Scoring-only control: project the actual template target AFID using frozen B. No search."},
        secondary="Participant averages of 3D error, TRE <= 3 and <= 5 mm, absolute normal offset, point within "
            "recommended slice (+/-0.5mm) or central 5 or full finite 19-slice FOV. Repeatability = within-person "
            "RMS of predicted locations mapped back into native RAS. Same 1 mm sagittal package per target for all methods.",
        tests="Two-sided paired t-tests on participant means for pineal agent - anchor and agent - prior, "
              "Holm family of 4 tests (2 cohorts x 2 contrasts). Paired individual bootstrap 10000 draws, "
              "percentile 95% CI, deterministic seed. Other contrasts and PMJ descriptive. Negative mm difference favours agent.",
        examples="Choose nearest to median and worst participant mean in each cohort, then nearest to their own mean and worst trial respectively. Show actual recommended slices and normal offsets.")
    save(LOCK,spec,True)
    print("Rules frozen",sha(LOCK),spec["audit"],flush=True)


if __name__=="__main__":
    freeze()
