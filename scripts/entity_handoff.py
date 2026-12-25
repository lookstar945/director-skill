"""Track character and object continuity across shots using the shotmap ledger."""
from itertools import groupby
from roughcut import require, label, span


def inventory(rules,jobs):
    versions={}
    owners=set()
    for key,r in rules.items():
        role,subject=r["role"],r["subject"]
        require(label(key) and role in ("character","prop") and label(subject)
                and r["stages"],key+" 需角色或道具及阶段")
        require(isinstance(r["stages"],dict),key+" 阶段格式错误")
        refs=set()
        cues=[]
        for stage,v in r["stages"].items():
            cue=v["cue"]
            require(label(stage) and label(cue) and not any(cue in c or c in cue for c in cues),
                    key+" 各阶段需可区分的可见证据")
            cues.append(cue)
            require(isinstance(v.get("forbid",[]),list) and all(map(label,v.get("forbid",[]))),
                    key+" 禁用动作需列出具体短语")
            for field,kind in (("blocks","character"),("grip","prop")):
                if field in v:
                    require(role==kind and isinstance(v[field],list) and v[field] and
                            all(map(label,v[field])) and (field!="grip" or len(v[field])==2),
                            key+" 抓握或受限部位格式错误")
            require(isinstance(v.get("refs",[]),list),key+" 参考须为数组")
            for ref in v.get("refs",[]):
                asset=jobs.get(ref,{})
                require(ref not in refs and asset.get("kind")=="image" and
                        (asset.get("role")=="frame" or (asset.get("role")==role and
                         asset.get("subject")==subject and asset.get("stage","base")==stage)),
                        key+" 参考图身份或阶段不符 "+ref)
                refs.add(ref)
        if refs:
            require((role,subject) not in owners,key+" 同一主体只用一条外观版本链")
            owners.add((role,subject))
        versions[key]=refs
    return versions


def physical(rules,state,name):
    blocked=set()
    for key,r in rules.items():
        if key in state:
            require(state[key] in r["stages"],name+" 未登记阶段 "+key)
            blocked.update((r["subject"],hand) for hand in r["stages"][state[key]].get("blocks",[]))
    for key,r in rules.items():
        if key in state:
            grip=r["stages"][state[key]].get("grip")
            require(not grip or tuple(grip) not in blocked,name+" 持物部位已受限 "+key)


def evidence(s,key,stages,a,b,body):
    name=s["id"]+" "+key
    old,new=stages[a],stages[b]
    if key in s.get("entity_hidden",{}):
        require(label(s["entity_hidden"][key]) and a==b,name+" 遮挡要有依据，变化需露出")
        require(old["cue"] not in body,name+" 已声明遮挡却仍写出证据")
    else:
        start=body.find(old["cue"])
        require(start>=0,name+" 缺入镜证据 "+old["cue"])
        if a!=b:
            trigger=body.find(s["cause"],start+len(old["cue"]))
            end=body.find(new["cue"])
            require(trigger>=0 and end>=trigger,name+" 缺变化过程或结果")
            if old.get("grip") and new.get("grip") and old["grip"]!=new["grip"]:
                pair=s.get("transfer",{}).get(key)
                require(isinstance(pair,list) and len(pair)==2 and all(map(label,pair)),
                        name+" 换手须给接稳、松开两处证据")
                contact,release=map(body.find,pair)
                require(trigger<=contact and contact+len(pair[0])<=release and
                        release+len(pair[1])<=end,name+" 接稳、松开和归属次序冲突")
    for stage,v in stages.items():
        require(stage in (a,b) or v["cue"] not in body,name+" 混入其他阶段 "+stage)
    split=body.find(new["cue"]) if a!=b else len(body)
    for part,entry in ((body[:split],old),(body[split:],new)):
        require(not any(term in part for term in entry.get("forbid",[])),name+" 出现受限动作")


def check(data,spec,profiles=None,bodies=None):
    rules=spec["entity_states"]
    jobs=data["jobs"]
    require(isinstance(rules,dict) and rules,"角色道具状态不可为空")
    require(not set(rules).intersection(r["key"] for r in spec.get("scene_states",{}).values()),
            "角色道具与场景不可共用状态键")
    versions=inventory(rules,jobs)
    worlds={lane:dict(v) for lane,v in spec["world"].items()}
    previous={}
    used=set()
    timeline=[]
    clips=data.get("edit",{}).get("clips",[])
    for job,group in groupby(spec["shots"],key=lambda s:s["job"]):
        shots=list(group)
        current=jobs[job]
        lane=shots[0]["lane"]
        state=worlds[lane]
        initial=state.copy()
        physical(rules,state,job)
        mode=profiles[current["route"]]["mode"] if bodies is None else current["mode"]
        slots=current.get("refs",{})
        inputs={v for k,v in slots.items() if mode!="ends" or k!="@图片2"}
        active,shown=set(),set()
        for s in shots:
            before,after=s.get("before",{}),s.get("after",{})
            hidden=s.get("entity_hidden",{})
            require(set(hidden)<=rules.keys(),s["id"]+" 遮挡状态未登记")
            for key,r in rules.items():
                visible=r["subject"] in s.get("visible" if r["role"]=="character" else "props",[])
                if not visible and key not in before and key not in after and key not in hidden:
                    continue
                active.add(key)
                if key not in hidden:
                    shown.add(key)
                a=state.get(key)
                b=after.get(key,a)
                require(a in r["stages"] and b in r["stages"] and before.get(key)==a,
                        s["id"]+" 入镜未承接 "+key+" 应为 "+str(a))
                if bodies is not None:
                    evidence(s,key,r["stages"],a,b,bodies[s["id"]])
            if bodies is not None and "state_window" in s:
                left,right=span(s["state_window"])
                require(right<=current["seconds"] and set(after)&rules.keys(),s["id"]+" 状态变化窗口无效")
                if "edit" in data:
                    matches=[(i,left) for i,c in enumerate(clips) if c["asset"]==job
                             and c["src"][0]<=left and right<=c["src"][1]]
                    require(matches,s["id"]+" 剪掉了关键变化或交接")
                    timeline.append((lane,s["id"],matches))
            state.update(after)
            physical(rules,state,s["id"])
        used.update(active)
        for key,r in rules.items():
            refs=versions[key]
            attached=inputs & refs
            if refs:
                attached|={x for x in inputs if jobs[x].get("role")==r["role"]
                           and jobs[x].get("subject")==r["subject"]}
            if key not in active:
                require(not attached and not (mode=="ends" and slots.get("@图片2") in refs),
                        job+" 引用主体却未核对 "+key)
                continue
            allowed=set(r["stages"][initial[key]].get("refs",[]))
            require(attached<=allowed,job+" 误用旧版或未来参考 "+key)
            require(not allowed or key not in shown or attached,job+" 缺当前参考 "+key)
            if mode=="ends" and slots.get("@图片2") in refs:
                require(slots["@图片2"] in r["stages"][state[key]].get("refs",[]),
                        job+" 尾帧状态错误 "+key)
            prior=previous.get((lane,key))
            if prior and bodies is None and prior!=job:
                import handoffplan
                handoffplan.record(data,prior,job,key,initial[key],allowed,key in shown,r["role"])
            if any(key in s.get("after",{}) for s in shots):
                previous[lane,key]=job
    require(used==set(rules),"存在未使用的角色道具状态 "+str(set(rules)-used))
    last={}
    for lane,name,matches in timeline:
        pos=next((pos for pos in matches if pos>last.get(lane,(-1,0))),None)
        require(pos is not None,name+" 同线关键变化剪辑顺序颠倒")
        last[lane]=pos
