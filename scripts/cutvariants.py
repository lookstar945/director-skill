"""Compare viable timelines under one shared set of editorial priorities."""
import argparse
from pathlib import Path
import json
import sequence
import roughcut
from roughcut import label, number, require


def compare(study,profiles):
    require(isinstance(profiles,dict) and 1<=len(profiles)<=6 and "综合" not in profiles,
            "需要一至六种试剪取向，综合为保留名")
    common=study["weights"]
    require(common and all(label(x) for x in common),"缺少统一评价维度")
    choices={o["id"]:o for s in study["stages"] for o in s["choices"]}
    joins={(r["left"],r["right"]):r for r in study.get("joins",[])}
    for o in list(choices.values())+list(joins.values()):
        require(o.get("value",{}).keys()<=common.keys(),"出现未知选镜维度")
        for x in o.get("value",{}).values():
            number(x)
    versions=[]
    seen={}
    for name,weights in [("综合",common),*profiles.items()]:
        require(label(name) and set(weights)==set(common) and all(number(x)>=0 for x in weights.values())
                and any(weights.values()),"各版共用维度和非负权重")
        spec=sequence.select(dict(study,weights=weights))
        ids=tuple(x["id"] for x in spec["clips"])
        if ids in seen:
            seen[ids]["profiles"].append(name)
            continue
        rows,total,_,_,_,duck=roughcut.plan(spec,Path.cwd(),False)
        entries=[choices[k] for k in ids]
        edges=[joins.get((a,b),{}) for a,b in zip(ids,ids[1:])]
        metrics={k:sum(o.get("value",{}).get(k,0) for o in entries+edges) for k in common}
        checks=[dict(at=r["dst_in"],pair=list(ids[i:i+2]),shift=r["shift"],
                     check=spec["clips"][i+1].get("join_review") or edges[i].get("why","原速核动作、视线、声音及意图")) for i,r in enumerate(rows[1:])]
        item=dict(profiles=[name],metrics=metrics,priority=sum(metrics[k]*w for k,w in common.items()),
                  shots=list(ids),seconds=total,joins=checks,protected_audio=duck[1],edit=spec)
        seen[ids]=item
        versions.append(item)
    return dict(versions=sorted(versions,key=lambda x:-x["priority"]),pending=True,
                note="综合按统一权重重新选镜。只作预排，须回看实片。")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("study",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    result=compare(**json.loads(a.study.read_text(encoding="utf-8-sig")))
    if a.out:
        require(a.out.resolve().parent==a.study.resolve().parent,"需保留原素材的相对路径")
        with a.out.open("x",encoding="utf-8") as f:
            json.dump(result["versions"][0]["edit"],f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False,indent=2))
