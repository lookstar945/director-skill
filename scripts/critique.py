"""Version-bound editorial notes, independent of technical media checks."""
import argparse
import json
from pathlib import Path
from roughcut import label, require, span, number
from pairreview import meta

def check_targets(targets):
    require(isinstance(targets,list) and targets and all(label(x) for x in targets)
            and len(targets)==len(set(targets)),"审美复核项缺失或重复")

def blank(targets,sha):
    check_targets(targets)
    return dict(sha256=sha,items=[dict(target=t,at=[],observation="",effect="",decision="pending",
                                     reason="") for t in targets])

def assess(doc,targets,sha,duration):
    check_targets(targets)
    require(doc.get("sha256")==sha,"审片版本不符")
    seen=set()
    notes=[]
    for row in doc["items"]:
        t=row["target"]
        require(t in targets and t not in seen,"复核项未知或重复 "+str(t))
        seen.add(t)
        action=row["decision"]
        require(action in ("pending","keep","deliberate","repair"),t+" 审片判断无效")
        if action!="pending":
            a,b=span(row["at"])
            require(b<=number(duration)+.001,t+" 证据超出片长")
            require(all(label(row.get(k)) for k in ("observation","effect","reason")),t+" 缺可见或可听事实、影响或取舍")
        if action in ("pending","repair"):
            notes.append(t)
    require(seen==set(targets),"漏查 "+str(sorted(set(targets)-seen)))
    return notes

if __name__=="__main__":
    from director import read
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("movie",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("notes",type=Path)
    p.add_argument("--init",action="store_true")
    a=p.parse_args()
    try:
        doc=read(a.plan)
        plan=doc.get("plan",doc)
        table=None
        if "combat" in plan or "transforms" in plan or "shortform" in plan or "flow" in plan or "scale_links" in plan.get("shotmap",{}) or "conform" in plan.get("inspection",{}):
            import conform, director
            plan,_,_=director.compile_plan(plan,director.routes(plan))
        targets=plan["inspection"]["targets"]
        if "conform" in plan["inspection"]:
            table=conform.resolve(plan)
            conform.sources(table,a.plan.resolve().parent)
        info=meta(a.movie.resolve(strict=True))
        if a.init:
            draft=blank(targets,info["sha256"])
            if table:
                conform.bind(draft,table)
            with a.notes.open("x",encoding="utf8") as f:
                json.dump(draft,f,ensure_ascii=False,indent=2)
        else:
            notes=read(a.notes)
            left=assess(notes,targets,info["sha256"],info["duration"])
            if table:
                conform.verify(notes,table)
            print(json.dumps(dict(unresolved=left,approved=False),ensure_ascii=False))
            if left: raise SystemExit(1)
    except (OSError,KeyError,ValueError,TypeError) as exc:
        p.error(str(exc))
