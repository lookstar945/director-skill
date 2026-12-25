"""Optional motion timing checks shared by the plan and measured footage."""
from roughcut import label, number, require, span


def evaluate(spec, observations, planned=False):
    """Cue names in plans, observation IDs for footage. No inferred contacts."""
    require(isinstance(spec,dict) and spec,"节奏复核缺少事件")
    rows=[]
    for title,rule in spec.items():
        keys={"beats","read","blind"}
        if not planned:
            keys.add("use")
        require(label(title) and isinstance(rule,dict) and "beats" in rule and rule.keys()<=keys,
                "节奏复核字段无效")
        def refs(ids,n):
            require(isinstance(ids,list) and len(ids)==n and
                    all(label(k) and k in observations for k in ids)
                    and len(set(ids))==n,title+" 节奏依据缺失或重复")
            return [observations[k] for k in ids]
        ids=rule["beats"]
        events=refs(ids,4)
        hidden=rule.get("blind",[])
        require(isinstance(hidden,list),title+" 遮挡时段无效")
        windows=[refs(pair,2) for pair in hidden]
        minimum=number(rule.get("read",0))
        require(minimum>=0,title+" 读清时间无效")
        adopted=None
        if "use" in rule:
            require(isinstance(rule["use"],list) and len(rule["use"])==2,title+" 采用区间无效")
            adopted=span(rule["use"])
        missing=[k for k in dict.fromkeys(ids+[i for pair in hidden for i in pair])
                 if observations[k]["status"]!="seen"]
        row=dict(name=title,ids=ids,issues=[],gaps=None)
        issues=row["issues"]
        if missing:
            for k in missing:
                issues.append(("观察有偏差 " if observations[k]["status"] in ("missing","different")
                               else "尚未证实 ")+k)
        else:
            a,b,c,d=[number(x["seconds"]) for x in events]
            if not a<b<=c<d:
                issues.append("起动、峰值、反馈或余势时序冲突")
            else:
                row["gaps"]=[round(t-s,6) for s,t in ((a,b),(b,c),(c,d))]
                if c+minimum>d+1e-7:
                    issues.append("反馈后读清时间不足")
                if adopted:
                    lost=[k for k,x in zip(ids,events) if not adopted[0]<=x["seconds"]<adopted[1]]
                    if lost:
                        issues.append("采用区间丢失 "+"、".join(lost))
                for start,end in windows:
                    lo,hi=number(start["seconds"]),number(end["seconds"])
                    if lo>=hi:
                        issues.append("遮挡起止倒置")
                    elif lo<=d and hi>a:
                        issues.append("关键动作被遮挡 "+str(lo)+"–"+str(hi)+"s")
        row["status"]="，".join(issues) if issues else "四点顺序与声明区间成立"
        rows.append(row)
    return rows


def check(title, stage, ranges):
    points=stage["motion"]
    if "continuous" in stage:
        require(stage["continuous"] is True,title+" 连续镜头仅在需要时声明 true")
        require(any(float(r[1])<=points[0]["at"] and points[-1]["at"]<float(r[2])
                    for r in ranges),title+" 连续动作跨越多个镜头")
    if "rhythm" not in stage:
        return
    table={p["cue"]:dict(seconds=p["at"],status="seen") for p in points}
    require(len(table)==len(points),title+" 节奏动作点须唯一")
    for row in evaluate(stage["rhythm"],table,planned=True):
        require(not row["issues"],title+" "+row["name"]+" "+row["status"])

