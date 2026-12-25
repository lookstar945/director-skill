"""Link selected final-review questions to edit evidence, optionally to a reference file."""
import argparse
import json
from pathlib import Path
import re

from roughcut import label, require, span
from production_plan import digest


def windows(log, spec, rows, data=None):
    from cutbeats import audit
    rules=log["conform"]
    targets=log.get("targets",[])
    require(isinstance(rules,dict) and rules and set(rules)<=set(targets),
            "conform 需要对应 inspection.targets")
    require("rhythm" in spec,"终验定位需要 edit.rhythm")
    marks=audit(spec,rows)["marks"]
    result={}
    for target,q in rules.items():
        require(isinstance(q,dict) and set(q)<={"mark","keep","change","reference"}
                and q.get("mark") in marks and label(q.get("keep")) and label(q.get("change")),
                target+" 缺时间轴标记、保留要求或允许变化")
        m=marks[q["mark"]]
        row=next(r for r in rows if r["id"]==m["clip"])
        if "reference" in q:
            ref=q["reference"]
            require(isinstance(ref,dict) and set(ref)=={"file","sha256","src"} and
                    label(ref["file"]) and not Path(ref["file"]).is_absolute() and
                    ".." not in Path(ref["file"]).parts and
                    re.fullmatch("[0-9a-f]{64}",ref["sha256"]),target+" 参考路径或摘要无效")
            span(ref["src"])
        result[target]=dict(rule=q,at=m["at"],clip=m["clip"],track=m["track"],src=m["src"],
                            asset=next((c["asset"] for c in spec["clips"]+spec.get("voices",[])
                                        if c["id"]==row["id"] and "asset" in c),row["id"]))
    if data is not None and "flow" in data:
        import flow
        from production_plan import tracks
        assets={t["id"]:t["asset"] for t in tracks(spec)}
        for title in data["flow"]:
            entry=result[title]
            entry["asset"]=assets[entry["clip"]]
        flow.check_windows(data,result)
        import sizelink
        sizelink.order(data,result)
    if data is not None and "moments" in data:
        import setpieces
        setpieces.timeline(data,result)
    if data is not None and "combat" in data:
        import combat
        combat.audit(data,table=result)
    if data is not None and "transforms" in data:
        import transform
        transform.timeline(data,result)
    if data is not None and "shortform" in data:
        import shortform
        shortform.timeline(data,result,spec["target"])
    if data is not None and "previs" in data:
        basis=[data["previs"],data.get("dimensions")]
        if "layouts" in data.get("shotmap",{}):
            basis.append(data["shotmap"])
        stamp=digest(basis)
        for entry in result.values():
            entry["previs_basis"]=stamp
    return result


def resolve(data):
    import roughcut
    from production_plan import timeline
    spec=timeline(data,None)
    rows=roughcut.plan(spec,Path.cwd(),False)[0]
    return windows(data["inspection"],spec,rows,data)


def sources(table,root):
    from director import local
    from pairreview import meta
    checked={}
    for target,entry in table.items():
        ref=entry["rule"].get("reference")
        if ref is None:
            continue
        path=local(root,ref["file"])
        if path not in checked:
            checked[path]=meta(path)
        actual=checked[path]
        require(actual["sha256"]==ref["sha256"],target+" 参考片版本已变")
        require(ref["src"][1]<=actual["duration"]+.002,target+" 参考区间超出视频")
        if entry["track"]!="picture":
            require(actual["audio"],target+" 参考片没有对应音轨")
    return checked


def bind(doc,table):
    doc["basis"]=digest(table)
    for item in doc["items"]:
        entry=table.get(item["target"])
        if entry:
            item["at"]=entry["at"].copy()
            if "reference" in entry["rule"]:
                item["reference_observation"]=""
    return doc


def verify(doc,table):
    require(doc.get("basis")==digest(table),"验收依据已变，请按当前标记和参考重新复核")
    items={item["target"]:item for item in doc["items"]}
    for target,entry in table.items():
        item=items[target]
        if item["decision"]=="pending":
            continue
        a,b=entry["at"]
        x,y=span(item["at"])
        require(a-.001<=x and y<=b+.001,
                f"{target} 观察不在指定成片窗口 {a:g}–{b:g} 秒内")
        if "reference" in entry["rule"]:
            require(label(item.get("reference_observation")),target+" 缺参考片观察依据")


def comparisons(table,root,movie,out):
    from director import local
    from pairreview import meta, render
    files=sources(table,root)
    require(files,"没有已登记的参考片")
    film=meta(movie)
    require(not out.exists(),"对照目录已存在")
    for i,(source,info) in enumerate(files.items(),1):
        matches=[]
        for target,entry in table.items():
            q=entry["rule"]
            ref=q.get("reference")
            if ref and local(root,ref["file"])==source:
                matches.append(dict(id=target,reference=ref["src"],candidate=entry["at"],
                                    keep=q["keep"],change=q["change"],question=target))
        render([source,movie],dict(hashes=[info["sha256"],film["sha256"]],matches=matches),
               out/f"{i:02d}")


if __name__=="__main__":
    import director
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("--compare",type=Path,metavar="MOVIE")
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    try:
        plan=director.read(args.plan)
        plan=plan.get("plan",plan)
        data,_,_=director.compile_plan(plan,director.routes(plan))
        table=resolve(data)
        require(bool(args.compare)==bool(args.out),"--compare 与 --out 同用")
        if args.compare:
            comparisons(table,args.plan.resolve().parent,args.compare.resolve(strict=True),args.out)
        print(json.dumps(dict(windows=table,basis=digest(table),approved=False),ensure_ascii=False,indent=2))
    except (OSError,TypeError,KeyError,ValueError) as exc:
        parser.error(str(exc))
