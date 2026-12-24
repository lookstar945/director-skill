"""Inspect local takes, compare compliant substitutions and remeasure the visual prototype."""
import argparse
import json
import hashlib
from copy import deepcopy
from pathlib import Path
import cutvariants
import filmreview
import roughcut
from roughcut import require, label, number
from contactreview import fingerprint


def assess(frames,start,end,fps,moving):
    require(type(start)==type(end)==int and 0<=start<end<=len(frames),"素材帧区间越界")
    rows=frames[start:end]
    require(all(abs(r["t"]*fps-i)<.1 for i,r in enumerate(rows,start)),"源帧率或时间轴不一致，先核对 PTS")
    repeats=sum(a["hash"]==b["hash"] for a,b in zip(rows,rows[1:]))
    quiet=sum(b["YDIF"]<.2 for b in rows[1:])
    # A duplicate held frame is significant only in expected movement.
    short=sum(b["YDIF"]<.2 and max(a["YDIF"],c["YDIF"])>=1
              for a,b,c in zip(rows,rows[1:],rows[2:]))
    risk=round(min(10,(repeats+short*.5)*20/max(1,len(rows)-1)),4) if moving else 0
    return dict(frames=len(rows),repeat=repeats,low=quiet,intermittent=short,risk=risk,
                movement_expected=moving)


def inspect_sources(study,base):
    files={}
    notes={}
    for stage in study["stages"]:
        for o in stage["choices"]:
            if o.get("reject"):
                continue
            name=o["file"]
            require(label(name) and not Path(name).is_absolute() and ":" not in name and
                    not name.startswith(("/",chr(92))),"只读取素材目录内的相对文件")
            p=(base/name).resolve()
            require(p.is_relative_to(base) and p.is_file(),"素材路径超界或不存在")
            files.setdefault(p,[]).append(o)
    for p,options in files.items():
        stamp=fingerprint(p)
        frames=filmreview.decode(p)
        for o in options:
            moving=o.get("moving",False)
            require(type(moving)==bool,"moving 须明确为布尔值")
            notes[o["id"]]=dict(sha256=stamp,source=o["frames"],
                                **assess(frames,*o["frames"],study["fps"],moving))
        require(fingerprint(p)==stamp,"看片期间文件变化")
    return notes


def rerank(request,notes):
    study=deepcopy(request["study"])
    for stage in study["stages"]:
        for choice in stage["choices"]:
            choice.setdefault("value",{})
    study.setdefault("weights",{"base":1})
    profiles_in=request.get("profiles",{"原稿":study["weights"]})
    baseline=cutvariants.compare(study,profiles_in)
    strength=number(request.get("weight",1))
    require(0<=strength<=10 and "motion_quality" not in study["weights"],"动作权重越界或维度重名")
    study["weights"]["motion_quality"]=strength
    for stage in study["stages"]:
        for o in stage["choices"]:
            if o.get("reject"):
                continue
            n=notes[o["id"]]
            require(n["source"]==o["frames"] and n["movement_expected"]==o.get("moving",False)
                    and 0<=number(n["risk"])<=10,"复看依据与候选不对应")
            o.setdefault("value",{})["motion_quality"]=-n["risk"]
    profiles={k:dict(w,motion_quality=strength) for k,w in profiles_in.items()}
    result=cutvariants.compare(study,profiles)
    before=baseline["versions"][0]["shots"]
    after=result["versions"][0]["shots"]
    return dict(before=before,after=after,changed=before!=after,observations=notes,**result)


def summary(report):
    c=report["cadence"]
    return dict(sha256=report["sha256"],pts_gaps=len(c["pts_gaps"]),
                flashes=len(c["single_flash_candidates"]),clusters=len(c["clusters"]),
                check_holds=[r["at"] for r in c["runs"] if not r["intent"]],
                sound_edges=[r["at"] for r in report["cuts"] if r["audio"].get("review")],
                dark_tail=[d for d in report["dark"] if d["tail"]],pending=True)


def preview(result,base,out,fps):
    # The preview tests picture only. The actual sound edit stays intact in the proposal.
    selected=result["versions"][0]
    spec=deepcopy(selected["edit"])
    spec.pop("rhythm",None)
    spec["video_only"]=True
    for c in spec["clips"]:
        c.pop("audio_shift",None)
        c.pop("protect",None)
        c.update(gain=0,verified=True)
        require(fingerprint(base/c["file"])==result["observations"][c["id"]]["sha256"],"素材已变化")
    layout=roughcut.plan(spec,base,True)
    roughcut.render(spec,*layout,out)
    movie=out/"review.mp4"
    frames=filmreview.decode(movie)
    require(len(frames)==round(fps*layout[1]),"输出帧数异常")
    checks=[]
    for c,r in zip(spec["clips"],layout[0]):
        original=result["observations"][c["id"]]
        review=assess(frames,round(fps*r["dst_in"]),round(fps*r["dst_out"]),fps,
                      original["movement_expected"])
        checks.append(dict(shot=c["id"],before=original["risk"],after=review["risk"],
                           increased=review["risk"]>original["risk"]))
    return dict(sha256=fingerprint(movie),visual_only=True,frames=len(frames),checks=checks,
                review_required=True)


def experience(request,result):
    context=request.get("context",{})
    require(isinstance(context,dict) and all(k in ("project","genre","model","version","intent")
            and label(v) for k,v in context.items()),"复盘背景只保留项目代号、类型、模型、版本与意图")
    info=result["observations"]
    evidence=[(key,info[key]["sha256"],info[key]["source"],info[key]["movement_expected"])
              for key in sorted(info)]
    basis=json.dumps([request["study"],request.get("profiles"),request.get("weight",1),evidence],
                     ensure_ascii=False,sort_keys=True).encode()
    return dict(case_id=hashlib.sha256(basis).hexdigest(),context=context,
                before=result["before"],after=result["after"],changed=result["changed"],
                source_risk={k:v["risk"] for k,v in info.items()},
                output=result.get("rendered"),decision="待复看",reason="",audience_data=None)


def main():
    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("request",type=Path)
    cmd.add_argument("media",type=Path)
    cmd.add_argument("out",type=Path)
    cmd.add_argument("--preview",action="store_true")
    args=cmd.parse_args()
    req=json.loads(args.request.read_text(encoding="utf-8-sig"))
    root=args.media.resolve()
    require(not args.out.exists(),"请另选输出目录")
    notes=inspect_sources(req["study"],root)
    result=rerank(req,notes)
    args.out.mkdir(parents=True)
    if args.preview:
        result["rendered"]=preview(result,root,args.out/"picture",req["study"]["fps"])
    record=experience(req,result)
    (args.out/"experience.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf8")
    (args.out/"comparison.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps({k:result[k] for k in ("before","after","changed","pending")},ensure_ascii=False))


if __name__=="__main__":
    main()
