"""Carry the existing entity rules from rehearsal to casting, requests and actual takes."""
from collections import defaultdict
from functools import lru_cache
from copy import deepcopy
import entity_handoff as entity
from production_plan import ID
from visual_gate import layout_only
from roughcut import label, require


def identity(a):
    return a["role"], a["subject"]


def lane_rules(story,lane):
    rules=story.get("entity_states",{})
    lanes=story.get("spine",{}).get("lanes",{})
    if not lanes:
        return rules
    require(label(lane) and lane in lanes,"状态缺有效故事线")
    other={field for name,fields in lanes.items() if name!=lane for field in fields}
    return {k:r for k,r in rules.items() if k not in other}


def states(story, assets=None):
    rules=story.get("entity_states",{})
    if "entity_states" not in story:
        return {}
    require(isinstance(rules,dict) and rules and "spine" in story,"状态需非空对象与剧情预演")
    state=story["spine"]["world"].copy()
    require(rules.keys()<=state.keys(),"状态缺开场初值 "+str(sorted(rules.keys()-state.keys())))
    # At story time assets do not yet exist. Verify every real ID and stage during design.
    jobs={}
    for key,r in rules.items():
        require(isinstance(r,dict) and label(r.get("subject")) and r.get("role") in ("character","prop")
                and isinstance(r.get("stages"),dict),key+" 角色或道具状态格式错误")
        if r["role"]=="character":
            require(r["subject"] in story["context"].get("people",{}),key+" 未登记人物")
        for name,v in r["stages"].items():
            require(isinstance(v,dict) and label(v.get("cue")) and isinstance(v.get("refs",[]),list),
                    key+" 阶段缺 cue 或 refs 不合法")
            for ref in v.get("refs",[]):
                require(label(ref) and ID.fullmatch(ref),key+" 参考 ID 无效")
                entry=dict(kind="image",role=r["role"],subject=r["subject"],stage=name)
                require(jobs.setdefault(ref,entry)==entry,ref+" 跨线素材身份或阶段冲突")
    if assets is not None:
        jobs={k:dict(a,kind="image") for k,a in assets.items()}
    versions={}
    lanes=story["spine"].get("lanes",{})
    for lane in lanes or [None]:
        local=lane_rules(story,lane)
        versions.update(entity.inventory(local,jobs))
        entity.physical(local,state,"开场")
    rows={}
    used=set()
    for b in story["spine"]["beats"]:
        key=b["id"]
        local=lane_rules(story,b.get("lane"))
        need=b.get("need",{})
        hidden=b.get("entity_hidden",{})
        require(isinstance(hidden,dict) and hidden.keys()<=local.keys(),key+" 未登记遮挡项或越线")
        props=b.get("props",[])
        require(isinstance(props,list) and all(label(x) for x in props),key+" 道具名单错误")
        present={("character",who) for who in b.get("business",{})} | {("prop",p) for p in props}
        present.update(identity(jobs[k]) for k in need if k in jobs)
        before,after=b.get("expect",{}),b.get("change",{})
        row={}
        for field,r in local.items():
            if (identity(r) not in present and field not in hidden and field not in after
                    and (field not in before or field in lanes.get(b.get("lane"),[]))):
                continue
            a=state[field]
            z=after.get(field,a)
            require(z in r["stages"] and before.get(field)==a, f"{key} 遗漏继承 {field}，应接 {a}")
            stages=r["stages"]
            entity.evidence(b,field,stages,a,z,b["proof"],
                            r["subject"] if r["role"]=="character" else None,story.get("context",{}).get("people",{}))
            expected=set(stages[a].get("refs",[]))
            if versions[field]:
                require(not (versions[field] & need.keys())-expected,key+" 引用其他阶段 "+field)
                if field not in hidden and expected:
                    require(expected & need.keys(),key+" 缺当期造型 "+field)
            row[field]=dict(subject=r["subject"],start=a,end=z,cue=stages[z]["cue"],
                            hidden=hidden.get(field),refs=sorted(expected),
                            end_refs=list(stages[z].get("refs",[])))
            used.add(field)
        state.update(after)
        entity.physical(local,state,key)
        if row:
            rows[key]=row
    require(used==rules.keys(),"未出场的状态 "+str(sorted(rules.keys()-used)))
    return rows


def design(wf, story, assets):
    if "spine" not in story:
        return
    prior=wf.get("carry_in",{})
    inherited=prior.get("anchors",{})
    on_set={identity(a) for a in assets.values()}
    for field,last in prior.get("ends",{}).items():
        if identity(last) in on_set:
            require(field in story.get("entity_states",{}),field+" 上集末态未进入本集设计")
    versions=defaultdict(set)
    for k,a in assets.items():
        if a["role"] not in ("character","prop"):
            continue
        group=identity(a)
        stage=a.get("stage","base")
        if stage=="base" and group[0]=="character" and group[1] in inherited:
            source=a.get("source")
            require(isinstance(source,dict) and source.get("sha256")==inherited[group[1]]["sha256"],
                    k+" 请复用已验身份母图，造型变化用新阶段")
        require(label(stage) and stage not in versions[group],k+" 同主体造型需唯一 stage")
        versions[group].add(stage)
        if "parent" in a:
            require(a["parent"] in assets and identity(assets[a["parent"]])==group,k+" 派生混用了别人的母图")
    if wf.get("continuity_version"):
        for group,items in versions.items():
            if len(items)>1:
                refs={ref for r in story.get("entity_states",{}).values() if identity(r)==group
                      for v in r["stages"].values() for ref in v.get("refs",[])}
                require(all(k in refs for k,a in assets.items() if identity(a)==group),
                        group[1]+" 多版本须回到 story.entity_states 登记各阶段参考")
    states(story,assets)
    for r in story.get("entity_states",{}).values():
        for v in r["stages"].values():
            for ref in v.get("refs",[]):
                require(v["cue"] in assets[ref]["design"],ref+" 设计未写阶段特征 "+v["cue"])


def match_refs(story, row, refs, assets, *, final=None):
    # Check the first appearance at the head, the last change at the tail.
    # A written cue never excuses an attachment from a different stage.
    attached=defaultdict(set)
    for ref in refs & assets.keys():
        if assets[ref]["role"] in ("character","prop"):
            attached[identity(assets[ref])].add(ref)
    events={b["id"]:b for b in story["spine"]["beats"]}
    checked=set()
    links = row.get("story_beats", [])
    for link in reversed(links) if final is not None else links:
        event=events[link["id"]]
        wanted=defaultdict(set)
        for ref in event.get("need",{}):
            if ref in assets:
                wanted[identity(assets[ref])].add(ref)
        for field, state in (final or {}).get(event["id"], {}).items():
            if state["refs"] or state["end_refs"]:
                group = identity(story["entity_states"][field])
                wanted[group] = set(state["end_refs"])
        for group,names in wanted.items():
            if group in checked or not attached.get(group):
                continue
            require(attached[group]<=names, event["id"]+" 错用同名角色或道具的其他阶段 "+group[1])
            checked.add(group)
    for group in attached.keys()-checked:
        require(not any(identity(r)==group for r in story.get("entity_states",{}).values()),
                group[1]+" 已挂参考却未核对出场状态")


def match_middle(story,row,middle,assets,states_by_id):
    # Not yet timed to beats. Find each version at or beyond the last reachable change.
    rules=story["entity_states"]
    tracked={identity(r) for r in rules.values() if any(v.get("refs") for v in r["stages"].values())}
    path=defaultdict(list)
    for link in row.get("story_beats",[]):
        for k,s in states_by_id.get(link["id"],{}).items():
            if s["refs"] or s["end_refs"]:
                path[identity(rules[k])].extend((s["refs"],s["end_refs"]))
    cursor=defaultdict(int)
    for time,refs in sorted(middle):
        for ref in refs:
            if ref not in assets or assets[ref]["role"] not in ("character","prop"):
                continue
            group=identity(assets[ref])
            if group in tracked:
                index=next((i for i in range(cursor[group],len(path[group])) if ref in path[group][i]),None)
                require(index is not None,f"{time} 秒中间帧 {ref} 与 {group[1]} 造型顺序不符")
                cursor[group]=index


def stage_checks(story,key):
    return {"阶段."+field:v["cue"] for field,r in story.get("entity_states",{}).items()
            for v in r["stages"].values() if key in v.get("refs",[])}


def review_packet(packet,cues,dec,records,row,wf,states_by_id):
    story=dec["story"]
    subjects={row["subject"]} if row.get("role")=="character" else set()
    ids={i["id"] for i in row.get("story_beats",[])}
    needed=set(row.get("refs",[]))
    if row.get("target"):
        # Keyframes inherit their own actual portrait inputs, not the entire cast.
        subjects.update(a["subject"] for k, a in dec["design"]["assets"].items()
                        if k in needed and a["role"] == "character" and not layout_only(row, k))
    for b in story["spine"]["beats"]:
        if b["id"] in ids:
            subjects.update(b.get("business",{}))
            needed.update(b.get("need",{}))
            for v in states_by_id.get(b["id"],{}).values():
                if not v["hidden"]:
                    needed.update(v["end_refs"])
    if subjects:
        packet["identity_refs"]={k:dict(subject=a["subject"],stage=a.get("stage","base"),
            path=records[k]["path"],sha256=records[k]["sha256"])
            for k,a in dec["design"]["assets"].items() if a["role"]=="character"
            and a["subject"] in subjects and records[k]["phase"]=="approved"
            and (a.get("stage","base")=="base" or k in needed or k==row.get("parent"))}
        for who,anchor in wf.get("carry_in",{}).get("anchors",{}).items():
            if who in subjects and not any(v["sha256"]==anchor["sha256"] and v["subject"]==who
                                          for v in packet["identity_refs"].values()):
                packet["identity_refs"]["上集."+who]=dict(anchor,subject=who,stage="base")
        if wf.get("continuity_version",0)>=2 and packet["identity_refs"]:
            packet["instructions"]+=" 按 identity_refs 逐版本交 identity_seen，写明原图哈希、对应拍与实见。按需用 inspect_media 的 cast_check 比对局部。"
            packet["identity_checks"]={}
            for key,ref in packet["identity_refs"].items():
                matches=[]
                for b in story["spine"]["beats"]:
                    if b["id"] not in ids or ref["subject"] not in b.get("business",{}):
                        continue
                    if (ref["stage"]=="base" or key in b.get("need",{}) or
                            any(key in v["end_refs"] and not v["hidden"] for v in states_by_id.get(b["id"],{}).values())):
                        matches.append(b["id"])
                if matches or not ids:
                    packet["identity_checks"][key]=dict(sha256=ref["sha256"],events=matches)
        if wf.get("continuity_version") and ids:
            visible={i["id"]:i.get("visible_look",{}) for i in row["story_beats"]}
            for who in subjects:
                full=story["context"]["people"][who]["look"]
                cue=full
                if any(who in local for local in visible.values()):
                    cue="；".join(b["id"]+"看"+visible[b["id"]].get(who,full)
                        for b in story["spine"]["beats"] if b["id"] in ids and who in b.get("business",{}))
                cues["身份."+who]=cue
        packet["instructions"]+=" 对照 identity_refs 和适用的 carry_in.anchors 看原件，逐人核身份与当期版本，不能只比前镜。"
    checks={k:states_by_id[k] for k in ids if k in states_by_id}
    if checks:
        packet["state_checks"]=checks
        packet["instructions"]+=" 按 state_checks 逐项填 story_seen[拍].states，核侧别、损伤、功能和持有。"


def compiled(story,row,body):
    if not story.get("entity_states"):
        return
    import storylink
    beats={b["id"]:b for b in story["spine"]["beats"]}
    groups=defaultdict(list)
    for item in row.get("story_beats",[]):
        beat=beats[item["id"]]
        if "screen" in item:
            beat=dict(beat,proof=item["screen"]["proof"])
        groups[storylink.limits(body,item)].append(beat)
    cast=story.get("context",{}).get("people",{})
    # A later shot may add an action for somebody absent from its beat list.
    # Inherit only that person's state on the same story lane, never require new cues.
    state=story["spine"]["world"].copy()
    openings={events[0]["id"]:None for events in groups.values()}
    for b in story["spine"]["beats"]:
        if b["id"] in openings:
            openings[b["id"]]=state.copy()
        state.update(b.get("change",{}))
    for (left,right),events in groups.items():
        text=body[left:right]
        for field,r in story["entity_states"].items():
            local=[b for b in events if field in lane_rules(story,b.get("lane"))]
            active=[b for b in local if field in b.get("expect",{})]
            if not active:
                if local and r["role"]=="character" and len(local)==len(events):
                    start=openings[events[0]["id"]][field]
                    require(not entity.forbidden(text,r["stages"][start],r["subject"],cast,named_only=True),
                            field+" 正文新增受限动作")
                continue
            stage=active[0]["expect"][field]
            start=0
            for b in active:
                end=b.get("change",{}).get(field,stage)
                if stage!=end:
                    pos=text.find(b["proof"],start)
                    require(pos>=0,b["id"]+" 变化证据未进入对应镜")
                    cue=r["stages"][end]["cue"]
                    require(cue in b["proof"],b["id"]+" 缺阶段变化依据 "+cue)
                    split=pos+b["proof"].index(cue)
                    check_terms(field,r,stage,text[start:split],cast)
                    stage,start=end,split
            check_terms(field,r,stage,text[start:],cast)


def check_terms(field,rule,stage,text,cast):
    actor=rule["subject"] if rule["role"]=="character" else None
    require(not entity.forbidden(text,rule["stages"][stage],actor,cast),field+" 正文出现受限动作")
    for alt,info in rule["stages"].items():
        require(alt==stage or info["cue"] not in text,field+" 正文混入其他阶段 "+alt)


def evidence(required,seen,observe):
    for event,fields in required.items():
        got=seen[event].get("states")
        require(isinstance(got,dict) and got.keys()==fields.keys(),event+" 缺逐项状态实见 states")
        for key,target in fields.items():
            item=got[key]
            observe(item,["start","end","seen"])
            require(item["start"]==target["start"] and item["end"]==target["end"],event+" 实片阶段不符 "+key)
            require(item["seen"].strip() not in (target["cue"],target["hidden"],seen[event]["seen"]),
                    event+" 需独立观察部位、侧别、动作或遮挡 "+key)
            if target["start"]!=target["end"]:
                observe(item,["cause"])


@lru_cache(maxsize=512)
def _file_digest(hash_file,path,stamp):
    return hash_file(path)


def verified_hash(d,path,fresh):
    if fresh:
        return d.sha(path)
    st=path.stat()
    stamp=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    return _file_digest(d.sha,path,stamp)


def verify_lineage(d,base,folder,prior,fresh=True):
    seen={base,folder}
    while prior:
        name=prior.get("project")
        require(label(name) and ID.fullmatch(name),"上游集名无效")
        ancestor=(base.parent/name).resolve()
        require(ancestor.parent==base.parent and ancestor not in seen,"跨集继承有循环或越界")
        seen.add(ancestor)
        db=d.read(d.local(ancestor,"director.json"))
        cur=db.get("current",{})
        require(cur.get("phase")=="approved" and not db.get("changed") and
                cur.get("sha256")==prior.get("version") and
                verified_hash(d,d.local(ancestor,cur["path"]),fresh)==cur["sha256"],
                name+" 上游集版本已变，先从受影响的最早一集重新确认")
        prior=db["workflow"].get("carry_in")


def episode(d,base,name,fresh=True):
    require(label(name) and ID.fullmatch(name),"上一集须为同目录工程名")
    folder=(base.parent/name).resolve()
    require(folder.parent==base.parent and folder!=base,"上一集工程路径无效")
    db=d.read(d.local(folder,"director.json"))
    cur=db.get("current",{})
    require(cur.get("phase")=="approved" and not db.get("changed"),"上一集尚未终验或文件变更")
    require(verified_hash(d,d.local(folder,cur["path"]),fresh)==cur["sha256"],"上一集终版已变")
    wf=db["workflow"]
    story=wf["decisions"]["story"]
    prior=wf.get("carry_in",{})
    verify_lineage(d,base,folder,prior,fresh)
    cast=deepcopy(prior.get("cast",{}))
    ends=deepcopy(prior.get("ends",{}))
    for who,p in story["context"].get("people",{}).items():
        if p.get("look"):
            cast[who]=p["look"]
    anchors=deepcopy(prior.get("anchors",{}))
    for who,anchor in anchors.items():
        origin=(base.parent/anchor["project"]).resolve()
        require(origin.parent==base.parent and origin!=base and
                verified_hash(d,d.local(origin,anchor["path"]),fresh)==anchor["sha256"],who+" 原身份母图已变")
    for k,a in wf["decisions"]["design"]["assets"].items():
        if a["role"]=="character" and a.get("stage","base")=="base":
            rec=db["records"][k]
            require(rec["phase"]=="approved" and verified_hash(d,d.local(folder,rec["path"]),fresh)==rec["sha256"],
                    k+" 上集身份母图已变")
            anchors.setdefault(a["subject"],dict(project=name,key=k,sha256=rec["sha256"],path=rec["path"]))
    carry=lane_rules(story,story.get("spine",{}).get("carry_lane"))
    for row in states(story).values():
        for field,v in row.items():
            if field not in carry:
                continue
            r=story["entity_states"][field]
            ends[field]=dict(role=r["role"],subject=r["subject"],stage=v["end"],
                             facts={k:x for k,x in r["stages"][v["end"]].items() if k!="refs"})
    return dict(project=name,version=cur["sha256"],cast=cast,ends=ends,anchors=anchors)


def inherit(wf,story):
    prior=wf.get("carry_in")
    if not prior:
        return
    people=story["context"].get("people",{})
    for who in prior["cast"].keys() & people.keys():
        require(prior["cast"][who]==people[who].get("look"),who+" 跨集身份特征改变")
    rules=lane_rules(story,story.get("spine",{}).get("carry_lane"))
    present=set(people) | {v["subject"] for v in rules.values()}
    present.update(p for b in story.get("spine",{}).get("beats",[]) for p in b.get("props",[]))
    for field,last in prior["ends"].items():
        if last["subject"] not in present and field not in rules:
            continue
        r=rules.get(field)
        stage=last["stage"]
        require(r and identity(r)==identity(last) and story["spine"]["world"].get(field)==stage,
                field+" 缺上集末态 "+stage)
        facts={k:v for k,v in r["stages"].get(stage,{}).items() if k!="refs"}
        require(facts==last["facts"],field+" 上集状态含义改变，转变须在本集交代")
