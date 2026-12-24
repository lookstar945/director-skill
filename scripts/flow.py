"""Trace declared audience requirements to model-facing text and actual edit windows.
No auto-approval. The source plan never receives derived inspection fields.
"""
from roughcut import require, label, span


def expand(text, data):
    for token,value in data.get("design",{}).items():
        text=text.replace("{{design:"+token+"}}",value)
    if "{{look}}" in text:
        text=text.replace("{{look}}",data["look"])
    return text


def cue(rule,data):
    if "cue" not in rule and "shot" in rule:
        proofs=[b["proof"] for b in data.get("shotmap",{}).get("source",[])
                if b.get("shot")==rule["shot"] and "proof" in b]
        if len(proofs)==1:
            return proofs[0]
    return expand(rule.get("cue",""),data)


def prepare(data, bodies, performance):
    """Called on the compiler's private copy after provider formatting."""
    rules=data["flow"]
    jobs=data["jobs"]
    require(isinstance(rules,dict) and rules,"flow 需要至少一个可复核的目标")
    shots={s["id"]:s for s in data.get("shotmap",{}).get("shots",[])}
    for title,r in rules.items():
        require(label(title) and isinstance(r,dict) and set(r)<={
            "job","keep","change","shot","beat","inputs","cue","track","mark","src","reference","stage"},
            "flow 目标为空或字段无效 "+str(title))
        job=r.get("job")
        require(job in jobs and all(label(r.get(k)) for k in ("keep","change"))
                and r["keep"]!=r["change"],title+" 缺任务、保留要求或允许变化")
        j=jobs[job]
        imported="file" in j
        track=r.get("track","picture")
        require(track in {"video":("picture","native"),"voice":("voice",),"music":("music",)}.get(j["kind"],()),
                title+" 轨道与任务不符")
        require(track!="native" or imported or j["native"],title+" 任务未开启同期声")
        inputs=r.get("inputs",[])
        require(isinstance(inputs,list) and all(label(x) for x in inputs)
                and len(inputs)==len(set(inputs)),title+" 输入素材须为不重复的任务名")
        # Dependency/wait_for alone does not transport any reference to a model.
        carried=set()
        todo=list(j["refs"].values())
        while todo:
            key=todo.pop()
            if key not in carried:
                carried.add(key)
                todo.extend(jobs[key]["refs"].values())
        require(set(inputs)<=carried,title+" 参考素材未沿附件传入 "+str(sorted(set(inputs)-carried)))
        if imported:
            require("cue" not in r and "shot" not in r and "beat" not in r,
                    title+" 已有媒体用 src 记录证据，不填生成正文或计划拍号")
        else:
            phrase=cue(r,data)
            require(label(phrase) and phrase in j["prompt"],title+" 最终提交正文未保留指定内容")
            if "beat" in r:
                require(phrase in performance.get(job,""),title+" 表演证据未落在逐镜正文")
        if "shot" in r:
            s=r["shot"]
            require(s in shots and shots[s]["job"]==job and cue(r,data) in bodies[s],
                    title+" 内容未落在指定镜头 "+str(s))
        if "beat" in r:
            require(type(r["beat"]) is int and 1<=r["beat"]<=len(j.get("beats",[])),
                    title+" 表演拍号无效")
        if "src" in r:
            span(r["src"])
        if "reference" in r:
            ref=r["reference"]
            require(isinstance(ref,dict) and set(ref)=={"file","sha256","src"},title+" 参考信息不完整")
            span(ref["src"])
        if "edit" not in data:
            continue
        require(label(r.get("mark")),title+" 剪辑阶段需要 rhythm 标记")
        log=data.setdefault("inspection",{})
        targets=log.setdefault("targets",[])
        mapping=log.setdefault("conform",{})
        q={k:r[k] for k in ("keep","change","mark","reference") if k in r}
        require(isinstance(targets,list) and isinstance(mapping,dict)
                and (title not in mapping or mapping[title]==q),title+" 与原有审片规则冲突")
        if title not in targets:
            targets.append(title)
        mapping[title]=q


def check_windows(data,table):
    import blocking
    blocking.windows(data,table)
    for title,r in data["flow"].items():
        entry=table[title]
        key=r["job"]
        require((entry["asset"],entry["track"])==(key,r.get("track","picture")),
                title+" 标记指向其他素材或轨道")
        a,b=entry["src"]
        def inside(pair,why):
            x,y=span(pair)
            require(x-1e-6<=a and b<=y+1e-6,title+" 标记偏离"+why)
        if "src" in r:
            inside(r["src"],"指定源区间")
        if "beat" in r:
            bounds=data["edit"].get("observed_spans",{}).get(key,data["jobs"][key]["spans"])
            inside(bounds[r["beat"]-1],"对应表演拍")
        if "shot" in r:
            use=data["inspection"].get("uses",{}).get(r["shot"],{})
            require(use.get("clip")==entry["clip"],title+" 镜头未采用或错接剪辑段")
            inside(use["src"],"镜头实测采用区间")
        # Bind final notes to the upstream choice as well as the delivered file.
        entry["origin"]=dict(r,**({"cue":cue(r,data)} if cue(r,data) else {}))


def trace(data,doc):
    import conform
    table=conform.resolve(data) if "edit" in data else {}
    results={}
    for title,rule in data["flow"].items():
        entry=table.get(title,{})
        item=entry.get("origin",rule)
        out={k:v for k,v in item.items() if k!="reference"}
        if cue(rule,data):
            out["cue"]=cue(rule,data)
        out.update({k:entry[k] for k in ("clip","track","src","at") if k in entry})
        out["basis"]=[k for k in ("shot","beat","src") if k in rule] or ["mark" if entry else "job"]
        if "reference" in rule:
            out["reference_src"]=rule["reference"]["src"]
        out["media"]=doc.get("records",{}).get(rule["job"],{}).get("phase","planned")
        out["film"]=doc.get("current",{}).get("phase","未合成") if entry else "待剪辑"
        results[title]=out
    return results
