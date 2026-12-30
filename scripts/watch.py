"""Continuity watch lists, local change proposals and version-bound review holds."""
from html import escape
from roughcut import require,label
from production_plan import digest

W,H=160,90
COLS,ROWS=20,10


def checklist(data,source,story=None):
    import shotmap
    spec=shotmap.resolve(data) if "shotmap" in data else {}
    if not spec and "direction" in data:
        spec["shots"]=[dict(id=b["id"],lane=b.get("lane",""),job=b["asset"],cause=b.get("cause"),
                            before=b.get("expect",{}),after=b.get("change",{}))
                       for b in data["direction"].get("beats",[]) if "asset" in b]
    rules=dict(spec.get("entity_states",{}))
    # Add managed beat-level rules even when a separate camera shotmap exists.
    story=story or {}
    extra={k:v for k,v in story.get("entity_states",{}).items() if k not in rules}
    if extra and any(b.get("asset")==source for b in data.get("direction",{}).get("beats",[])):
        rules.update(extra)
        mapped={b["id"]:b["asset"] for b in data.get("direction",{}).get("beats",[])}
        shots=[]
        for s in spec.get("shots",[]):
            row=dict(s)
            for field in ("before","after"):
                row[field]={k:v for k,v in s.get(field,{}).items() if k not in extra}
            shots.append(row)
        for b in story["spine"]["beats"]:
            if b["id"] in mapped:
                shots.append(dict(id=b["id"],job=mapped[b["id"]],lane=b.get("lane",""),
                                  entity_hidden=b.get("entity_hidden",{}),cause=b.get("cause"),
                                  before={k:v for k,v in b.get("expect",{}).items() if k in extra},
                                  after={k:v for k,v in b.get("change",{}).items() if k in extra}))
        spec={**spec,"shots":shots}
    for scene,rule in spec.get("scene_states",{}).items():
        rules[rule["key"]]=dict(rule,subject=scene,role="scene")
    for scene,layout in spec.get("layouts",{}).items():
        env=layout.get("environment")
        if env:
            rules[env["key"]]=dict(stages=env["states"],subject=scene,role="environment")
    items=[]
    edges=data.get("_handoffs",[])
    for shot in spec.get("shots",[]):
        if shot["job"]!=source:
            continue
        before,after=shot.get("before",{}),shot.get("after",{})
        for k in sorted(set(before)|set(after)):
            a=before.get(k)
            b=after.get(k,a)
            rule=rules.get(k,{})
            def cue(stage):
                entry=rule.get("stages",{}).get(stage,{})
                return (entry.get("cue") or stage) if isinstance(entry,dict) else stage
            hidden=bool(k in shot.get("entity_hidden",{}) or
                        (shot.get("scene_hidden") and rule.get("role")=="scene"))
            links=[e for e in edges if e["key"]==k]
            items.append(dict(shot=shot["id"],lane=shot["lane"],state=k,subject=rule.get("subject",k),
                              kind=rule.get("role","other"),before=a,after=b,old=cue(a),new=cue(b),
                              mode="hidden" if hidden else "change" if a!=b else "keep",
                              cause=shot.get("cause") if a!=b else None,window=shot.get("state_window"),
                              incoming=sorted({e["source"] for e in links if e["target"]==source and e["stage"]==a}),
                              outgoing=sorted({e["target"] for e in links if e["source"]==source and e["stage"]==b})))
    return items


def groups(cells):
    todo=set(cells)
    while todo:
        queue=[min(todo)]
        todo.remove(queue[0])
        for x,y in queue:
            for pt in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if pt in todo:
                    todo.remove(pt)
                    queue.append(pt)
        yield queue


def grid(frame):
    # A 20 x 10 scouting grid. Keep RGB so equal-luminance material changes survive.
    cells=[]
    for y in range(0,H,9):
        for x in range(0,W,8):
            indexes=[3*((y+j)*W+x+i) for j in (1,4,7) for i in (1,4,6)]
            cells.append(tuple(sum(frame[n+c] for n in indexes)//9 for c in range(3)))
    return cells


def diff(a,b):
    return (abs(a[0]-b[0])+abs(a[1]-b[1])+abs(a[2]-b[2]))//3


def locate(frames,times,cuts):
    """Find stable local transitions. No label inference or cross-cut correspondence."""
    proposals=[]
    skips=[]
    bounds=[0,*cuts,len(times)]
    for left,right in zip(bounds,bounds[1:]):
        if right-left<5:
            skips.append(dict(pts=times[left],reason="镜段过短"))
            continue
        base=frames[left]
        stable={i for i,p in enumerate(base) if diff(p,frames[left+1][i])<=9}
        seen=set()
        broad=0
        for n in range(left+2,right-2):
            changed={i for i in stable if diff(base[i],frames[n][i])>=26}
            if len(changed)>65 or len(stable)<130:
                broad+=1
                continue
            cells={(i%COLS,i//COLS) for i in changed if i not in seen and
                   max(diff(frames[n][i],frames[k][i]) for k in (n+1,n+2))<=9}
            for group in groups(cells):
                if len(group)<2:
                    continue
                indices=[y*COLS+x for x,y in group]
                xs,ys=zip(*group)
                width,height=max(xs)-min(xs)+1,max(ys)-min(ys)+1
                if width*height>3*len(group):
                    continue
                box=[min(xs)/COLS,min(ys)/ROWS,width/COLS,height/ROWS]
                contrast=sum(diff(base[i],frames[n][i]) for i in indices)/len(group)
                proposals.append(dict(box=box,start=times[n],end=times[right-1],n=n,
                                      old=dict(n=left,box=box),new=dict(n=n+1,box=box),
                                      strength=round(contrast*len(group)**.5,1),to_end=right==len(times)))
                seen.update(indices)
        if broad:
            skips.append(dict(pts=times[left],reason="存在大范围变化或机位移动",frames=broad))
    proposals.sort(key=lambda p:(not p["to_end"],-p["strength"],p["n"]))
    return {"regions":{"R"+str(i+1):v for i,v in enumerate(proposals[:6])},
            "other_regions":max(0,len(proposals)-6),"warnings":skips[:8]}


def scout(path,window,times,cuts,pr,source):
    from framepick import decode
    require(len(times)<=720,"自动找框每次至多 720 帧，请按镜段缩短区间")
    pts,raw=decode(path,window,None,(W,H),721,rgb=True)
    size=W*H*3
    require(pts==times and len(raw)==size*len(times),"自动找框帧时序不一致")
    buf=memoryview(raw)
    scans=locate([grid(buf[i:i+size]) for i in range(0,len(buf),size)],times,cuts)
    ids=set()
    for v in scans["regions"].values():
        ids.update([v["old"]["n"],v["new"]["n"],v["n"]-1,v["n"]])
    for i in cuts[:6]:
        ids.update((i-1,i))
    scans.update(source=source,revision=pr.db["revision"],checks=checklist(pr.data,source,pr.db.get("workflow",{}).get("decisions",{}).get("story")),
                 cuts=len(cuts),review_only=True)
    return scans,ids


def bind(pr,source,request):
    from director import local,read,sha
    require(isinstance(request,dict) and set(request)=={"folder","bind"},"确认时提供 folder 和 bind")
    folder=local(pr.base,request["folder"])
    require(folder.parent==pr.media,"请使用本工程的找框结果")
    file=local(pr.base,str((folder/"frames.json").relative_to(pr.base)))
    report=read(file)
    info=report.get("watch",{})
    require(info.get("source")==source and info.get("revision")==pr.db["revision"]
            and report["sha256"]==pr.records[source]["sha256"] and not pr.db.get("changed"),
            "来源、工程或片段版本已变化，重新找框")
    mapping=request["bind"]
    require(isinstance(mapping,dict) and 1<=len(mapping)<=6 and all(label(v) for v in mapping.values())
            and len(set(mapping.values()))==len(mapping),"每个部位须分配独立区域")
    keys={r["state"] for r in info["checks"] if r["mode"]=="change"}
    guards={}
    for name,rid in mapping.items():
        region=info["regions"].get(rid)
        require(label(name) and (not info["checks"] or name in keys),"请匹配本镜可见的变化项")
        require(region and region["to_end"],"区域不存在或后续有切镜，请按镜位重新取证")
        for n in (region["old"]["n"],region["new"]["n"],region["n"]-1):
            frame=next((p for p in report.get("frames",[]) if p["n"]==n),None)
            require(frame,"找框依据不完整")
            image=local(pr.base,str((folder/frame["file"]).relative_to(pr.base)))
            require(image.parent==folder and image.is_file() and sha(image)==frame["sha256"],
                    "找框原帧已变化，请重做对照")
        guards[name]={k:region[k] for k in ("box","start","old","new")}
    return report["window"],guards


def page(report):
    from statewatch import review_page
    info=report["watch"]
    template=review_page(report,{})
    head=template.split("<h1>")[0]
    lines=[head,"<h1>回片检查清单</h1><p>先看分镜要保留什么，再用原帧确认候选区域。框只代表局部变化，不能直接用于继承。</p>"]
    for item in info["checks"]:
        mode={"change":"变化","keep":"继承","hidden":"遮挡待核"}[item["mode"]]
        text=f'{item["shot"]} · {mode} · {item["state"]}　{item["old"]} → {item["new"]}'
        if item["cause"]:
            text+="　起因 "+str(item["cause"])
        if item["window"]:
            text+="　计划动作 "+str(item["window"][0])+"–"+str(item["window"][1])+" 秒"
        if item["outgoing"]:
            text+="　后镜 "+"、".join(item["outgoing"])
        lines.append("<p>"+escape(text)+"</p>")
    if info["cuts"]:
        lines.append("<p>发现疑似切镜，请分镜位核查。跨切点的框不能直接确认。</p>")
    for warning in info["warnings"]:
        lines.append("<p>"+str(warning["pts"])+" 秒起　"+warning["reason"]+"</p>")
    if not info["regions"]:
        lines.append("<h2>未找到可靠局部变化</h2><p>改用移动跟踪、同角度参考图或逐帧目检。此结果无法证明画面没有变化。</p>")
    pics={p["n"]:p for p in report["frames"]}
    for rid,v in info["regions"].items():
        x,y,w,h=v["box"]
        tag="候选" if v["to_end"] else "切镜前，须分段"
        lines.append(f'<h2>{rid}　{v["start"]} 秒 · {tag}</h2><section>')
        for n,title in ((v["old"]["n"],"镜段开头"),(v["n"]-1,"变化前一帧"),(v["new"]["n"],"变化样本")):
            p=pics[n]
            src=p["file"]
            lines.append(f'<figure><article><a href="{src}"><img src="{src}" alt="{title}"></a>'
                         f'<b style="left:{100*x}%;top:{100*y}%;width:{100*w}%;height:{100*h}%"></b>'
                         f'</article><figcaption>{p["pts"]} 秒 · {title}</figcaption></figure>')
        lines.append("</section>")
    lines.append("<h2>首尾与切点</h2><section>")
    for p in report["frames"]:
        src=p["file"]
        lines.append(f'<figure><a href="{src}"><img src="{src}" alt="原帧"></a>'
                     f'<figcaption>{p["pts"]} 秒</figcaption></figure>')
    return "".join(lines)+'</section><p><a href="frames.json">查看时间与检查项</a></p></main></html>'

    

def held(pr):
    # Include soft shared-frame seams without serializing clean parallel shots.
    return waiting(pr.records,pr.data,pr.graph,pr.order)


def waiting(records,data,graph,order):
    roots={k for k,r in records.items() if r.get("watch_hold") and k in graph}
    if not roots:
        return {}
    shared=data.get("shotmap",{}).get("shared_frames",{})
    result={k:{k} for k in roots}
    changed=True
    while changed:
        changed=False
        for k in order:
            parents=set(graph[k])
            if k in shared:
                parents.add(shared[k]["source"])
            causes=set().union(*(result.get(t,set()) for t in parents))
            if not causes<=result.get(k,set()):
                result.setdefault(k,set()).update(causes)
                changed=True
    return {k:sorted(v) for k,v in result.items()}


def output_affected(pr):
    jobs=set(pr.source.get("deliver",[]))
    jobs.update(c["asset"] for c in pr.source.get("edit",{}).get("clips",[]))
    return sorted(jobs.intersection(pr.watch_wait))


def pause(pr,key,report,folder):
    from director import reopen_review
    r=pr.records[key]
    require(r["phase"] in ("review","approved"),"只对待审或已验收回片登记疑点")
    prior=r.get("watch_hold",{})
    issues=dict(prior.get("issues",{}))
    for name,item in report["repair"]["findings"].items():
        issues[folder+"/"+name]=dict(state=report["guards"][name].get("state",name),
                          first=item["first"]["first"],reason=item["first"]["reason"],focus=item["focus"],folder=folder)
    hold=dict(id=digest([key,r["sha256"],folder,issues]),issues=issues,sha256=r["sha256"])
    r.update(watch_hold=hold,phase="review")
    r.pop("observed_states",None)
    pr.watch_wait=held(pr)
    if "current" in pr.db and output_affected(pr):
        reopen_review(pr.db["current"])
    pr.save("watch-hold",key)
    return hold


def window(pr,key):
    ranges=[c["src"] for c in pr.source.get("edit",{}).get("clips",[]) if c["asset"]==key and "src" in c]
    require(len(ranges)<=1,"同片多次采用，请用 handoff 指明本次源秒范围")
    return ranges[0] if ranges else [0,pr.records[key]["duration"]]
