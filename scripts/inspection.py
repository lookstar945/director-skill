"""Optional editorial issue log and observed shot dispositions."""
from roughcut import require, label, span

def audit(plan):
    log=plan.get("inspection",{})
    require(type(log.get("require_heard",False)) is bool,"require_heard 应为布尔值")
    if log.get("require_heard"):
        lines=plan.get("edit",{}).get("lines")
        require(isinstance(lines,list) and lines and all(isinstance(x,dict) and label(x.get("speaker"))
                and label(x.get("text")) for x in lines),"请按声源逐句锁定 edit.lines")
        from cutreview import compare
        compare(lines,[],plan["edit"]["target"])
    if "targets" in log:
        from critique import check_targets
        check_targets(log["targets"])
    shots={s["id"]:s for s in plan.get("shotmap",{}).get("shots",[])}
    require(type(log.get("require_uses",False)) is bool,"require_uses 应为布尔值")
    issues=[]
    ids=set()
    for r in log.get("issues",[]):
        name=r["id"]
        require(label(name) and name not in ids,"问题编号重复或为空")
        ids.add(name)
        require(r["level"] in ("blocker","major","minor","note"),name+" 分级无效")
        require(r["stage"] in ("shoot","finish"),name+" 处理阶段无效")
        require(all(label(r[k]) for k in ("evidence","fix","cause")),name+" 缺证据、原因或修法")
        if "shot" in r:
            require(r["shot"] in shots,name+" 未知镜头")
        if "at" in r:
            span(r["at"])
        if "closed" in r:
            require(label(r["closed"]) and label(r.get("version")),name+" 关闭须有复核证据和版本")
        else:
            issues.append(r)
    uses=log.get("uses",{})
    for key,v in uses.items():
        require(key in shots,key+" 未知镜号")
        require(label(v["reason"]),key+" 缺取舍理由")
        if "omit" in v:
            require(v["omit"] is True and "clip" not in v and "src" not in v,key+" 弃用与采用冲突")
        else:
            a,b=span(v["src"])
            require(any(c["asset"]==shots[key]["job"] and c["id"]==v["clip"] and
                        c["src"][0]<=a<b<=c["src"][1] for c in plan.get("edit",{}).get("clips",[])),
                    key+" 实测画面不在所标采用段")
    return dict(open=issues,unaccounted=sorted(shots.keys()-uses.keys()))

def gate(plan,stage):
    r=audit(plan)
    blocked=[x["id"] for x in r["open"] if x["level"]=="blocker" and (stage=="finish" or x["stage"]=="shoot")]
    require(not blocked,"未解决的阻断问题 "+str(blocked))
    if stage=="finish" and plan.get("inspection",{}).get("require_uses"):
        require(not r["unaccounted"],"镜头缺取舍记录 "+str(r["unaccounted"]))
