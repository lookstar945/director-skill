"""Local, read-only continuity triage. Suggestions never authorize a frame or an edit."""

ACTIONS={
    "cut":"疑似切镜。分开镜位，在新角度重标同一处，再看反打是否接得上。",
    "lost":"跟踪中断。检查遮挡或出画，在重新看清的位置补标，勿沿用旧坐标。",
    "unknown":"局部无法判定。查遮挡、反光和运动模糊，换一个同角度的可见部位。",
    "light":"局部亮度整体偏移。先比对阴影、闪光与相邻材质，勿仅凭亮度判定复原。",
    "early":"检查起点仍像旧态。先核对变化真正完成的时刻，保留变化过程。",
    "absent":"未见稳定新态。核对对照框，确认变化是否真的发生。",
    "flash":"仅一帧接近旧态。逐帧查闪烁，不能据此认定复原。",
    "return":"新态后连续接近旧态。核对形状是否复原，确认后只修异常段。",
    "interrupted":"中断后接近旧态。重建可见证据，再判断是否复原。",
    "short":"新态证据过短。复查变化落点和后续停留。",
}


def brightness(a,b):
    # A neutral additive shift over a textured patch is ambiguous, never a pass.
    delta=[x-y for x,y in zip(a,b)]
    shift=sum(delta)/len(delta)
    detail=sum(max(b[i::3])-min(b[i::3]) for i in range(3))/3
    return detail>=24 and abs(shift)>=12 and sum(abs(d-shift) for d in delta)/len(delta)<=.22*abs(shift)


def diagnose(item):
    trace=item["trace"]
    issues=[]
    i=0
    while i<len(trace):
        mode=trace[i]["match"]
        j=i+1
        while j<len(trace) and trace[j]["match"]==mode:
            j+=1
        if mode!="new":
            reason=mode
            if mode=="old":
                if j==i+1:
                    reason="flash"
                elif not i:
                    reason="early" if any(r["match"]=="new" for r in trace[j:]) else "absent"
                elif trace[i-1]["match"]!="new":
                    reason="interrupted"
                elif i<2 or trace[i-2]["match"]!="new":
                    reason="short"
                else:
                    reason="return"
            if all(r.get("brightness_shift") for r in trace[i:j]):
                reason="light"
            d=dict(reason=reason,action=ACTIONS[reason],first=trace[i]["pts"],last=trace[j-1]["pts"],
                   n=trace[i]["n"],end=trace[j-1]["n"])
            if j<len(trace) and trace[j]["match"]=="new":
                d["next_new"]=trace[j]["pts"]
            issues.append(d)
        i=j
    return issues


def scope(pr,source,failed):
    import handoffplan
    def effect(roots):
        changed=set(roots)
        for k in pr.order:
            if pr.graph[k]&changed:
                changed.add(k)
        return dict(affected=[k for k in pr.order if k in changed],
                    recheck=handoffplan.recheck(pr.data,changed))
    spec=pr.data.get("shotmap",{})
    tasks={k:j["_capture"]["states"] for k,j in pr.jobs.items()
           if j.get("_capture",{}).get("source")==source}
    targets=sorted(k for k,states in tasks.items() if failed.intersection(states))
    out=dict(if_source_replaced=effect([source]),targets=targets,
             unmapped=sorted(failed.difference(*(set(s) for s in tasks.values()))))
    if targets and not out["unmapped"]:
        impact=effect(targets)
        out.update(if_assets_replaced=impact,
                   siblings=sorted(set(tasks)-set(impact["affected"])-set(impact["recheck"])))
    notes={}
    for k in targets:
        edit=spec["capture"][k]["derive"]
        notes[k]=dict(keep=edit["keep"],change=edit["change"],states=tasks[k])
    out["drafts"]=notes
    return out


def triage(rows,checks,tracking,project=None,source=None):
    from framepick import choose
    from pointtrack import safe_ids
    findings={}
    extra=set()
    for name,item in checks.items():
        issues=diagnose(item)
        if not issues:
            continue
        first=issues[0]
        focus=next((x for x in issues if x["reason"]=="return"),first)
        for issue in (first,focus):
            extra.update((max(0,issue["n"]-1),issue["n"],issue["end"]))
            if "next_new" in issue:
                extra.add(issue["end"]+1)
        findings[name]=dict(first=first,focus=focus,count=len(issues))
    result=dict(findings=findings,review_only=True)
    if not findings:
        return result,extra
    stop=min(x["first"]["n"] for x in findings.values())
    start=max(x["trace"][0]["n"] for x in checks.values())
    if project is not None and source is not None:
        failed={checks[k].get("state",k) for k in findings}
        result["scope"]=scope(project,source,failed)
        shots=project.data.get("shotmap",{}).get("shots",[])
        result["protected"]=[s["id"] for s in shots if s.get("job",s["id"])==source
                             and "state_window" in s and float(s["state_window"][1])>rows[stop]["pts"]]
    if stop-start<3:
        result["hold"]="首次异常前没有至少三帧共同新态，保留原段重新取证。"
    elif any(ref.get("n",-1)>=stop for v in checks.values() for ref in v["anchors"].values()):
        result["hold"]="对照帧在异常段内或之后，先重选可靠对照。"
    else:
        # Re-score only the uncontaminated prefix, including the next-frame motion test.
        cuts,ranked=choose(rows[:stop])
        prefix={k:dict(trace=v["trace"][:stop]) for k,v in tracking.items()}
        ids=safe_ids(prefix,[n for n in ranked if n>max(start,cuts[-1] if cuts else -1)])
        if ids:
            extra.update(ids)
            result["preview"]=[dict(n=i,pts=rows[i]["pts"]) for i in ids]
        else:
            result["hold"]="异常前无清晰且跟踪连续的备选帧，换取证位置。"
    return result,extra


def panel(report):
    from html import escape
    result=report.get("repair",{})
    if not result.get("findings"):
        return ""
    lines=["<h2>先看这里</h2>"]
    pics={p["n"]:p for p in report.get("frames",[])}
    for name,item in result["findings"].items():
        a,b=item["first"],item["focus"]
        for v in ([a,b] if a!=b else [a]):
            note=f'{v["first"]}–{v["last"]} 秒　{v["action"]}'
            if "next_new" in v:
                note+=f' {v["next_new"]} 秒又接近新态，异常仍须复核。'
            lines.append("<p>"+escape(name)+"　"+note+"</p>")
        samples=[(b["n"]-1,"前一帧"),(b["n"],"异常起点")]
        if "next_new" in b:
            samples.append((b["end"]+1,"再现新态"))
        elif b["end"]>b["n"]:
            samples.append((b["end"],"异常区间末帧"))
        if pics:
            lines.append("<section>")
            for n,caption in samples:
                if n in pics:
                    src=pics[n]["file"]
                    lines.append(f'<figure><a href="{src}"><img alt="{caption}" src="{src}"></a>'
                                 f'<figcaption>{pics[n]["pts"]} 秒 · {caption}</figcaption></figure>')
            lines.append("</section>")
    if result.get("protected"):
        lines.append("<p>涉及关键动作窗口，不能按异常点直接截断。"+escape("、".join(result["protected"]))+"</p>")
    if "preview" in result:
        lines.append("<p>异常前备选，仅供比对。原段仍暂停继承，未剪片、未提交。</p><section>")
        for opt in result["preview"]:
            pic=pics[opt["n"]]
            src=pic["file"]
            lines.append(f'<figure><a href="{src}"><img alt="备选" src="{src}"></a>'
                         f'<figcaption>{pic["pts"]} 秒 · 查看原帧</figcaption></figure>')
        lines.append("</section>")
    else:
        lines.append("<p>"+result["hold"]+"</p>")
    impact=result.get("scope",{})
    for key,title in (("if_assets_replaced","只换对应派生素材"),("if_source_replaced","重做来源镜头")):
        if key in impact:
            row=impact[key]
            lines.append("<p>"+title+"可能影响　"+escape("、".join(row["affected"]))+
                         ("　另复核 "+escape("、".join(row["recheck"])) if row["recheck"] else "")+"</p>")
    if impact.get("siblings"):
        lines.append("<p>仅换派生素材时可保留　"+escape("、".join(impact["siblings"]))+"</p>")
    if impact.get("unmapped"):
        lines.append("<p>未对应派生任务，暂不缩小范围　"+escape("、".join(impact["unmapped"]))+"</p>")
    for k,note in impact.get("drafts",{}).items():
        lines.append("<p>"+escape(f'{k}　保留{note["keep"]}，核对{note["change"]}。')+"</p>")
    return "".join(lines)+"<h2>逐帧证据</h2>"
