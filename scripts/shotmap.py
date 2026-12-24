"""Optional project-wide source and production checks. Never a provider payload."""
import promptcheck
from roughcut import require, label, span

def resolve(data):
    """Reuse direction facts without copying them into a second persistent record."""
    from copy import deepcopy
    spec=deepcopy(data["shotmap"])
    direction=data.get("direction",{})
    by_id={b["id"]:b for b in direction.get("beats",[])}
    seen=set()
    numbers={}
    for s in spec["shots"]:
        j=s["job"]
        numbers[j]=numbers.get(j,0)+1
        if "direction_id" not in s:
            continue
        key=s["direction_id"]
        require(key in by_id and key not in seen,s["id"]+" 关键拍缺失或重复")
        seen.add(key)
        b=by_id[key]
        require(b["asset"]==j and b.get("shot")==numbers[j] and b.get("lane")==s["lane"],
                key+" 关键拍与合生镜次不符")
        for dst,src in (("before","expect"),("after","change"),("cause","cause")):
            if src in b:
                require(dst not in s or s[dst]==b[src],key+" 两套状态声明冲突")
                s[dst]=b[src]
        s["visible"]=sorted(set(s.get("visible",[]))|set(b.get("visible",[])))
        s["absent"]=sorted(set(s.get("absent",[]))|set(b.get("absent",[])))
        initial=spec.setdefault("world",{}).setdefault(s["lane"],{})
        for k in direction.get("lanes",{}).get(s["lane"],direction["world"]):
            require(k not in initial or initial[k]==direction["world"][k],key+" 初态冲突 "+k)
            initial[k]=direction["world"][k]
    return spec

def validate(data):
    spec=data.get("shotmap")
    if spec is None:
        return
    spec=resolve(data)
    shots=spec["shots"]
    ids=[s["id"] for s in shots]
    require(ids and len(ids)==len(set(ids)) and all(map(label,ids)), "镜号为空或重复")
    bodies=bind(data,shots)
    if "impacts" in spec or any("ensemble" in s for s in shots):
        import ensemble
        ensemble.validate(data,shots,bodies)
    if "scale" in spec or any("scale" in s for s in shots):
        import scalecheck
        scalecheck.validate(data,spec,bodies)
    elif "impacts" in spec:
        import scalecheck
        scalecheck.traces(shots,bodies)
    state={k:dict(v) for k,v in spec["world"].items()}
    rules=spec.get("locks",{})
    used=set()
    for shot in shots:
        name=shot["id"]
        world=state[shot["lane"]]
        for k,v in shot.get("before",{}).items():
            require(k in world and world[k]==v,name+" 开拍状态未承接 "+k)
        if shot.get("after"):
            require(label(shot.get("cause")),name+" 状态改变缺证据")
        require(label(shot["start"]) and label(shot["end"]),name+" 缺起止画面")
        require(not set(shot.get("visible",[])) & set(shot.get("absent",[])),name+" 禁入角色出现")
        world.update(shot.get("after",{}))
    for k,r in rules.items():
        i,j=ids.index(r["from"]),ids.index(r["to"])
        require(i<=j and label(r["phrase"]),k+" 锁区间或锁定词错误")
        for s in shots[i:j+1]:
            if r["subject"] in s.get("visible",[]) and s["lane"]==r["lane"]:
                used.add(k)
                require(r["phrase"] in bodies[s["id"]],s["id"]+" 缺连戏锁 "+k)
                require(not any(v in bodies[s["id"]] for v in r.get("forbid",[])),s["id"]+" 连戏冲突 "+k)
    require(used==set(rules),"存在未生效的连戏锁")

    return bodies


def bind(data,shots):
    from itertools import groupby
    jobs=data["jobs"]
    generated={k for k,j in jobs.items() if j["kind"]=="video" and "file" not in j}
    found=set()
    bodies={}
    for key,group in groupby(shots,key=lambda s:s["job"]):
        require(key in generated and key not in found,key+" 合生镜头必须相邻且唯一")
        found.add(key)
        members=list(group)
        job=jobs[key]
        text=job["prompt"].split("【逐镜演绎】",1)[1].split("【全局约束】",1)[0]
        marks=list(promptcheck.RANGE.finditer(text))
        require(len(members)==len(marks)==len(promptcheck.SHOT.findall(text)),key+" 镜头数与计时行不符")
        require(len({(s["lane"],s["scene"]) for s in members})==1,key+" 合生跨场或跨时空")
        clock=0
        for i,(s,m) in enumerate(zip(members,marks)):
            a,b=map(float,m.groups())
            name=s["id"]
            require(b>a and abs(clock-a)<1e-6 and abs(b-a-s["seconds"])<1e-6,name+" 排时错位")
            clock=b
            body=text[m.end():marks[i+1].start() if i+1<len(marks) else None]
            bodies[name]=body
            left=body.find(s["start"])
            require(left>=0 and body.find(s["end"],left)>=0,name+" 起止画面与正文不符")
            if s.get("after"):
                require(label(s.get("cause")) and s["cause"] in body,name+" 改变缺镜内依据")
        require(abs(clock-job["seconds"])<1e-6,key+" 合生时长不符")
    require(found==generated,"未分配的生成视频 "+str(generated-found))
    if "source" in data["shotmap"]:
        script=data["script"]
        cursor=0
        require(label(script),"缺少原稿")
        for block in data["shotmap"]["source"]:
            quote=block["quote"]
            require(label(quote) and script.startswith(quote,cursor),"原稿漏段或改动，字符位置 "+str(cursor))
            cursor+=len(quote)
            if "omit" in block:
                require(label(block["omit"]) and "shot" not in block,"舍弃须单列理由")
            else:
                proof=block["proof"]
                require(label(proof) and proof in bodies[block["shot"]],"改编证据未落镜 "+quote)
        require(cursor==len(script),"原稿尾部还未分配")
    return bodies
