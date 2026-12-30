"""Coordinate asset handoffs without turning an edit list into a render queue."""
from collections import defaultdict
from promptcheck import frame_bounds, entry_slots
from roughcut import label, require


def record(data, prior, target, key, stage, refs, visible, kind):
    job=data["jobs"][target]
    job["wait_for"]=sorted(set(job.get("wait_for",[]))|{prior})
    data.setdefault("_handoffs",[]).append(dict(source=prior,target=target,key=key,stage=stage,
                                   options=sorted(refs),visible=visible,kind=kind))


def bind(data,profiles,hard):
    """Only a shared, explicitly selected still can replace an inferred video edge."""
    import shotmap
    jobs=data["jobs"]
    for j in jobs.values():
        j.pop("_seams",None)
        j.pop("_capture",None)
    captures=data.get("shotmap",{}).get("capture",{})
    require(isinstance(captures,dict),"capture 须按待制素材指定")
    for target,task in captures.items():
        require(label(target) and target in jobs and isinstance(task,dict)
                and set(task)=={"source","derive"} and isinstance(task["derive"],dict),
                "回片派生需指定待制素材、来源与派生方案")
        j=jobs[target]
        src,settings=task["source"],task["derive"]
        base=settings.get("parent")
        require(label(src) and src in jobs and j["kind"]=="image" and "file" in j
                and j.get("role") in ("character","prop","scene","frame")
                and not j.get("frame_origin") and not j.get("refs")
                and label(base) and base in jobs and jobs[base]["kind"]=="image" and base!=target,
                target+" 回片派生需待制阶段占位图与独立母图")
        refs=[e for e in data["_handoffs"] if e["source"]==src and target in e["options"]
              and target in entry_slots(jobs[e["target"]],profiles[jobs[e["target"]]["route"]]["mode"]).values()]
        require(refs,target+" 未绑定此来源变化后的阶段素材")
        require(label(settings.get("route")),target+" 缺派生入口")
        cap=profiles.get(settings["route"],{})
        require(cap.get("driver")=="agent" and cap.get("kind")=="image" and cap.get("images",0)>=2
                and label(settings.get("keep")) and label(settings.get("change"))
                and settings["keep"]!=settings["change"],target+" 需双图宿主入口、保留项和变化项")
        if j["role"]=="frame":
            subjects={name for name,r in data["shotmap"].get("scene_states",{}).items()
                      if any(e["key"]==r["key"] for e in refs)}
            require(jobs[base].get("role")!="scene" or jobs[base]["subject"] in subjects,
                    target+" 派生机位与场景母图不符")
            require(jobs[base].get("role") in ("frame","scene") and label(settings.get("view"))
                    and label(settings.get("landmarks")),target+" 换机位需视角和地标")
        else:
            require(j["role"]==jobs[base].get("role") and j["subject"]==jobs[base].get("subject")
                    and j.get("stage","base")!=jobs[base].get("stage","base")
                    and not {"view","landmarks"} & settings.keys(),target+" 母图或阶段不匹配")
        j["_capture"]=dict(source=src,states={e["key"]:e["stage"] for e in refs})
        j["wait_for"]=sorted(set(j.get("wait_for",[]))|{base,src})
    rules=data.get("shotmap",{}).get("shared_frames",{})
    require(isinstance(rules,dict),"shared_frames 须按后镜任务指定")
    if not rules:
        return
    shots=shotmap.resolve(data)["shots"]
    for target,entry in rules.items():
        require(target in jobs and isinstance(entry,dict) and set(entry)=={"source","frame","states"}
                and all(label(entry[k]) for k in ("source","frame")),target+" 共帧声明不完整")
        prior,frame=entry["source"],entry["frame"]
        links=[e for e in data["_handoffs"] if e["source"]==prior and e["target"]==target]
        require(links and all(e["visible"] and frame in e["options"] for e in links),
                target+" 共帧未覆盖全部可见变化")
        states={e["key"]:e["stage"] for e in links}
        require(entry["states"]==states,target+" 共帧状态与继承账不符")
        first=next(i for i,s in enumerate(shots) if s["job"]==target)
        require(first>0 and shots[first-1]["job"]==prior and
                shots[first-1]["lane"]==shots[first]["lane"] and
                shots[first-1]["scene"]==shots[first]["scene"] and
                all((not s.get("scene_hidden") if e["kind"]=="scene" else
                     e["key"] not in s.get("entity_hidden",{}))
                    for s in shots[first-1:first+1] for e in links) and
                all(shots[first]["before"].get(k)==v for k,v in states.items()),
                target+" 共帧必须相邻且起幅承接实际阶段")
        a,b=jobs[prior],jobs[target]
        require(prior not in hard[target] and prior not in b.get("refs",{}).values(),
                target+" 共帧不能解除显式、环境或素材依赖")
        end=frame_bounds(a,profiles[a["route"]]["mode"])[1]
        start=frame_bounds(b,profiles[b["route"]]["mode"])[0]
        require(end and start and a.get("refs",{}).get(end)==b.get("refs",{}).get(start)==frame
                and jobs[frame].get("role")=="frame",target+" 必须同一张上镜尾帧与下镜首帧")
        b["wait_for"].remove(prior)
        for edge in links:
            edge["shared"]=frame
        for job,side in ((a,"end"),(b,"start")):
            job.setdefault("_seams",{})[side]=dict(frame=frame,states=states)


def check_graph(data,graph,order):
    """A proposed common still cannot secretly depend on either clip."""
    if not data.get("shotmap",{}).get("shared_frames"):
        return
    for e in data["_handoffs"]:
        if "shared" not in e:
            continue
        blocked={e["source"]}
        for k in order:
            if graph[k]&blocked:
                blocked.add(k)
        require(e["target"] not in blocked,e["target"]+" 共帧仍间接依赖前镜，请改用实帧接续")
        reverse={e["target"]}
        for k in order:
            if graph[k]&reverse:
                reverse.add(k)
        require(e["source"] not in reverse,"共帧不能反向等待下游任务")


def guide(data,graph,order,records=None):
    import watch
    records=records or {}
    waiting=watch.waiting(records,data,graph,order)
    jobs=data["jobs"]
    waves=defaultdict(list)
    depth={}
    for k in order:
        depth[k]=max((depth[p]+1 for p in graph[k]),default=0)
        waves[depth[k]].append(k)
    groups=defaultdict(list)
    links=[]
    for edge in data.get("_handoffs",[]):
        before,after=edge["source"],edge["target"]
        dst=jobs[after]
        slots={s:ref for s,ref in entry_slots(dst,dst["mode"]).items() if ref in edge["options"]}
        if edge["kind"]=="environment":
            action="核对光源、受光面、声场与持续时间，等待变化镜"
        elif any(jobs[x].get("_capture") for x in slots.values()):
            action="等实帧批量派生"
        elif "shared" in edge:
            action="共帧预制，双端复核"
        elif not edge["visible"]:
            action="画外记账，保留前因"
        elif dst["mode"]=="last":
            action="复核前镜后用文字接起幅，仅绑定落幅"
        elif dst["mode"]=="keyframes" and not frame_bounds(dst,dst["mode"])[0]:
            action="复核前镜，用文字接起幅，后面的关键帧不充作首帧"
        elif dst["mode"]=="text":
            action="复核前镜后用文字接续，无图片输入"
        elif not edge["options"] and edge["kind"]=="prop":
            action="交接归属等非图像状态，核对正文与实物"
        elif not slots:
            action="仅有等待关系，核对文字或补当前阶段图"
        elif any("frame_origin" in jobs[x] for x in slots.values()):
            action="已绑定取证帧，复核采用点"
        elif any("file" not in jobs[x] for x in slots.values()):
            action="派生图，复核机位与变化"
        else:
            action="核对阶段图与回片，不符时按实帧派生"
        groups[before,edge["key"],edge["stage"]].append(after)
        mode=dst["mode"]
        links.append(dict(edge,slots=slots,mode=mode,action=action))
    changes=[]
    for (source,key,stage),targets in groups.items():
        changes.append(dict(source=source,key=key,stage=stage,targets=targets,
                            reuse=len(targets)>1))
    for group in changes:
        batch=[r for r in links if (r["source"],r["key"],r["stage"])==
               (group["source"],group["key"],group["stage"])]
        refs=set(x for r in batch for x in r["slots"].values())
        group["assets"]=sorted(refs)
        if any("shared" in r for r in batch):
            decision="预制同一接缝帧，分别验收两端"
        elif any("_capture" in jobs[x] for x in refs):
            decision="先取证，再分视角或主体派生"
        elif all(r["kind"]=="environment" for r in batch):
            decision="沿用环境状态，复核受光与声场"
        elif not refs:
            decision="不新增图，核对文字与遮挡，必要时补绑定"
        elif len(refs)>1:
            decision="多视角先检查几何一致性，避免重复制作"
        elif group["reuse"]:
            decision="一份阶段素材供多个后镜复用，变更前镜后按实际证据校正"
        else:
            decision="复核已有阶段图，或按回片派生"
        group["decision"]=decision
    def approved(k):
        return records.get(k,{}).get("phase")=="approved"
    return dict(watch_wait=waiting,layers=[waves[i] for i in sorted(waves)],changes=changes,links=links,
                capture={k:j["_capture"] for k,j in jobs.items() if "_capture" in j},
                unblocked=[k for k in order if k not in waiting and "_capture" not in jobs[k] and records.get(k,{}).get("phase","pending")=="pending"
                           and all(approved(p) for p in graph[k])],
                note="层次仅示依赖深度，无整批屏障。实际以工程就绪、复核及授权为准。")


def recheck(data,dirty):
    """A prelocked join survives a source redo, but its matching judgement goes stale."""
    return sorted(target for target,binding in data.get("shotmap",{}).get("shared_frames",{}).items()
                  if binding["source"] in dirty and target not in dirty)


def review(job,item,key):
    seams=job.get("_seams")
    if not seams or not item["accept"]:
        return
    expected={side:cfg["states"] for side,cfg in seams.items()}
    require(item.get("observed_states")==expected,key+" 共帧实测不符或未观察，拒绝错位镜头或改用实际回片")

