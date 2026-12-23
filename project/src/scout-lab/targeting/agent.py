"""Offline inference. Obtain a plan before giving any subject image to an evaluator."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import numpy as np
from geometry import ROOT, Stack, array, points, require_rigid, read_json
from . import HERE,regions,midline

def prompt(text,mode="title",choice=""):
    if mode not in ("title","command") or not isinstance(text,str) or not 1<=len(text.strip())<=500:
        raise ValueError("请输入不超过 500 个字的标题或指令。")
    data=json.dumps({"mode":mode,"text":text,"choice":choice},ensure_ascii=False)
    call=subprocess.run(["node",str(HERE/"intent.cjs")],input=data,encoding="utf-8",
                        capture_output=True,timeout=35,cwd=ROOT)
    if call.returncode:raise ValueError(call.stderr.strip()[:420] or "无法解析输入")
    return json.loads(call.stdout)

def stack_from_export(obj):
    if obj.get("space")!="virtual-scanner" or not obj.get("simulationOnly"):
        raise ValueError("Only virtual plans can be reloaded")
    return Stack(array(obj["centerRAS"]),array(obj["screenRight"]),array(obj["screenUp"]),
                 array(obj["sliceDirection"]),array(obj["fov"]),obj["count"],obj["thickness"],
                 obj["preview"],obj["basis"],obj.get("target"),obj.get("gap",0.))

def ask(pose,plan):
    M=require_rigid(pose)
    if (plan.get("target") or {}).get("hasMask"):
        return regions.request(M,plan)
    if plan["basis"] in ("acpc","callosal","midline"):
        return midline.request(M)
    return None

def finish(pose,plan,data):
    M=require_rigid(pose)
    nominal=Stack.from_plan(plan)
    if (plan.get("target") or {}).get("hasMask"):
        return regions.locate(M,plan,data)
    if data is None or plan["basis"] not in ("acpc","callosal","midline"):
        return nominal.transform(M),{"method":"atlas_only","applied":False,"flags":["no_local_geometry"]}
    detections=midline.detect(M,data)
    key=plan["basis"] if plan["basis"]!="midline" else "acpc"
    matrix,flags=midline.adjust(M,detections,key)
    return nominal.transform(matrix),{"method":"midline","pose":matrix,"matches":detections,
                                     "flags":flags,"applied":not flags}

def prediction(reg,plan,first,obs=None,pitch=.5):
    if "error" in reg:raise ValueError(reg["error"])
    M=require_rigid(reg["scanner_from_atlas"])
    nominal=Stack.from_plan(plan).transform(M)
    firstflags=reg["diagnostics"]["flags"]
    out={"registration":reg,"base":{"plan":nominal.export(pitch),"flags":firstflags,"observations":3}}
    if (plan.get("target") or {}).get("hasMask"):
        p,z=finish(M,plan,first)
        out["strict"]={"plan":p.export(pitch),"evidence":z,"observations":3,
                       "flags":sorted(set(firstflags+z["flags"]))}
    if obs is not None:
        p,z=finish(M,plan,obs)
        out["local"]={"plan":p.export(pitch),"evidence":z,"observations":3+obs.request.stack.count,
                      "flags":sorted(set(firstflags+z["flags"]))}
    return out
