"""Read-only preflight of two versions. No submission, no project writes."""
import json,argparse
from project_io import read as load
from director import ACTIVE, routes, review_changes
from production_plan import compile_plan, plan_defaults

def compiled(doc, *, include_data=False, records=None):
    plan=doc.get("plan",doc)
    plan=plan_defaults(plan,doc.get("plan"))
    profiles=routes(plan)
    data,graph,order=compile_plan(plan,profiles,records=doc.get("records") if "plan" in doc else records)
    if include_data:
        return data,graph,order
    return {k:(v,profiles.get(v.get("route"))) for k,v in data["jobs"].items()},graph,order

def compare(before,after):
    a,_,_=compiled(before)
    src=before.get("plan",before)
    dst=after.get("plan",after)
    dst=plan_defaults(dst,before.get("plan"))
    b,graph,order=compiled(dst,records=before.get("records"))
    removed=a.keys()-b.keys()
    direct={k for k in b if b[k]!=a.get(k)}
    dirty=set(direct)
    inherited={}
    for k in order:
        parents=graph[k]&dirty
        if parents:
            inherited[k]=sorted(parents)
            dirty.add(k)
    records=before.get("records",{})
    changed=dirty|removed
    cuts=dst.get("edit",{})
    edit_ids=[v["id"] for v in cuts.get("clips",[]) if v["asset"] in dirty]
    reasons=review_changes(src,dst)
    import handoffplan
    seam_check=handoffplan.recheck(dst,changed)
    return dict(revision=before.get("revision"),**({"recheck_seams":seam_check} if seam_check else {}),direct=sorted(direct),removed=sorted(removed),
                via=inherited,unchanged=sorted(b.keys()-dirty),check_cuts=edit_ids,
                review_edit=bool(changed or src.get("edit")!=dst.get("edit")),
                review_story=bool(reasons),review_reasons=reasons,
                approved_at_risk=sorted(k for k in changed if records.get(k,{}).get("phase")=="approved"),
                in_flight=sorted(k for k in changed if records.get(k,{}).get("phase") in ACTIVE))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("before")
    p.add_argument("after")
    args=p.parse_args()
    r=compare(load(args.before),load(args.after))
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if r["in_flight"]:
        raise SystemExit(1)
