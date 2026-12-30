"""Offline continuity evidence. Never approve a frame based on pixel scores."""
import json
import os
import re
import statistics
import subprocess
from pathlib import Path
import project_io
from promptcheck import entry_slots
from roughcut import require,span,probe,number,label

W,H=96,54


def decode(path,window,output,scale=(W,H),limit=2401,rgb=False):
    a,b=window
    filters=f"setpts=PTS-STARTPTS,trim=start={a}:end={b},"
    cmd=[os.environ.get("CINE_FFMPEG") or "ffmpeg","-nostdin","-hide_banner",
         "-protocol_whitelist","file,pipe","-i",str(path),"-map","0:v:0","-an","-sn"]
    if output is None:
        cmd+=["-vf",filters+f"scale={scale[0]}:{scale[1]},format={'rgb24' if rgb else 'gray'},showinfo","-vsync","0",
              "-frames:v",str(limit),"-f","rawvideo","pipe:1"]
    else:
        folder,ids=output
        select="+".join(f"eq(n\\,{i})" for i in ids)
        cmd+=["-vf",filters+"select='"+select+"',showinfo","-vsync","0",
              "-frames:v",str(len(ids)),str(folder/"%02d.png")]
    p=subprocess.run(cmd,capture_output=True,timeout=150)
    require(p.returncode==0,"视频解码失败，请检查实片与 FFmpeg")
    times=list(map(float,re.findall(rb"Parsed_showinfo[^\n]*?\bpts_time:\s*([-+eE.\d]+)",p.stderr)))
    return times,p.stdout


def measure(raw,times):
    size=W*H
    require(3<=len(times)<=2400 and len(raw)==len(times)*size,"需 3 至 2400 个可读帧，请调整区间")
    rows=[]
    prev=None
    for n,t in enumerate(times):
        frame=raw[n*size:(n+1)*size]
        mean=sum(frame)/size
        edges=sum(abs(x-y) for x,y in zip(frame,frame[1:]))+sum(abs(x-y) for x,y in zip(frame,frame[W:]))
        delta=0 if prev is None else sum(abs(x-y) for x,y in zip(frame,prev))/size
        rows.append(dict(n=n,pts=t,light=round(mean,2),detail=round(edges/(2*size),3),delta=round(delta,3)))
        prev=frame
    return rows


def choose(rows):
    cuts=[]
    end=len(rows)-1
    for i,r in enumerate(rows[1:],1):
        around=[v["delta"] for v in rows[max(1,i-5):i]+rows[i+1:i+6]]
        if r["delta"]>=18 and r["delta"]>3*max(1,statistics.median(around)):
            cuts.append(i)
    start=cuts[-1] if cuts else 0
    choices=[]
    for i in range(start+1,end):
        r=rows[i]
        if not (10<r["light"]<246 and r["detail"]>1):
            continue
        motion=max(r["delta"],rows[i+1]["delta"])
        if motion>30 or rows[-1]["pts"]-r["pts"]>1.0:
            continue
        score=r["detail"]/(1+motion/10)/(1+rows[-1]["pts"]-r["pts"])
        choices.append((score,i))
    choices.sort(reverse=True)
    ranked=[]
    for _,i in choices:
        if all(abs(rows[k]["pts"]-rows[i]["pts"])>=.12 for k in ranked):
            ranked.append(i)
        if len(ranked)==3:
            break
    return cuts,ranked


def changes(raw,rows,cuts,regions):
    """Screen-space differences only. Never carry a crop across a cut."""
    size=W*H
    result={}
    require(isinstance(regions,dict) and len(regions)<=12,"请按画面区域标注，最多十二处")
    for name,box in regions.items():
        x,y,w,h=map(number,box)
        require(label(name) and 0<=x<x+w<=1 and 0<=y<y+h<=1 and w*W>=2 and h*H>=2,
                "区域用归一化左上角和宽高，至少两个采样点")
        indices=[r*W+c for r in range(int(y*H),int((y+h)*H))
                 for c in range(int(x*W),int((x+w)*W))]
        # Coordinates only track the first camera setup.
        stop=cuts[0] if cuts else len(rows)
        delta=[sum(abs(raw[n*size+i]-raw[i]) for i in indices)/len(indices) for n in range(stop)]
        peak=max(range(stop),key=delta.__getitem__)
        result[name]=dict(box=box,peak=rows[peak]["pts"],frame=peak,peak_delta=round(delta[peak],2),
                          last_delta=round(delta[-1],2),stop=rows[stop-1]["pts"],
                          reframe_required=bool(cuts))
    return result


def scan(path,folder,window,regions=None,tracks=None,guards=None,project=None,source=None,auto=False):
    from director import sha,write
    a,b=span(window)
    require(b-a<=20 and b<=probe(path,"video")[0]+.001,"请圈定采用段内不超过 20 秒的源秒区间")
    checksum=sha(path)
    times,raw=decode(path,(a,b),None)
    rows=measure(raw,times)
    cuts,ranked=choose(rows)
    tracking={}
    milestones=set()
    if tracks is not None:
        import pointtrack
        tracking=pointtrack.run(path,(a,b),times,cuts,tracks)
        ranked=pointtrack.safe_ids(tracking,ranked)
        for item in tracking.values():
            events=item["events"]
            for event in events[:3]+events[-2:]:
                milestones.add(event["n"])
                if event["n"]:
                    milestones.add(event["n"]-1)
    if auto:
        import watch
        require(project is not None and source and tracks is None and guards is None,"自动找框须用工程视频单独检查")
        scout,extra=watch.scout(path,(a,b),times,cuts,project,source)
        milestones.update(extra)
        ranked=[]
    checks={}
    if guards is not None:
        import statewatch
        checks,start,extra=statewatch.run(path,(a,b),times,cuts,tracking,guards,project)
        import visualfix
        repair,preview=visualfix.triage(rows,checks,tracking,project,source)
        milestones.update(preview)
        milestones.update(extra)
        ranked=[n for n in ranked if n>=start and all(v["status"]=="consistent" for v in checks.values())]
    end=len(rows)-1
    peak=max(range(1,len(rows)),key=lambda i:rows[i]["delta"])
    regions=changes(raw,rows,cuts,regions or {})
    ids=sorted({0,peak-1,peak,end,*ranked,*milestones,*(v["frame"] for v in regions.values()),
                *([cuts[-1]-1,cuts[-1]] if cuts else [])})
    with project_io.publish_directory(folder) as folder:
        folder.mkdir(parents=True,exist_ok=False)
        selected,_=decode(path,(a,b),(folder,ids))
        require(selected==[times[i] for i in ids] and checksum==sha(path),"提取帧或源文件版本已变")
        images=[]
        for seq,i in enumerate(ids,1):
            f=folder/f"{seq:02d}.png"
            images.append(dict(rows[i],file=f.name,sha256=sha(f),
                               rank=ranked.index(i)+1 if i in ranked else None))
        report=dict(regions=regions,window=[a,b],sha256=checksum,frames=images,cut_candidates=[times[i] for i in cuts],
                    peak=times[peak],needs_visual_review=True,
                    status="review" if ranked else "no_candidate")
        if tracking:
            write(folder/"tracks.json",tracking)
            report["tracking"]={k:dict(final=v["final"],events=v["events"][:6],count=len(v["events"]))
                                for k,v in tracking.items()}
            for image in images:
                image["tracks"]={k:v["trace"][image["n"]] for k,v in tracking.items()}
        if auto:
            report.update(watch=scout,review_page="review.html",status="watch_only")
            (folder/"review.html").write_text(watch.page(report),encoding="utf8")
        if checks:
            if repair["findings"]:
                report["repair"]=repair
            write(folder/"guards.json",checks)
            for opt in repair.get("preview",[]):
                opt["file"]=next(f["file"] for f in images if f["n"]==opt["n"])
            (folder/"review.html").write_text(statewatch.review_page(report,checks),encoding="utf8")
            report["review_page"]="review.html"
            report["guards"]={k:{f:v for f,v in item.items() if f!="trace"} for k,item in checks.items()}
        write(folder/"frames.json",report)
    return report


def derive_asset(pr,plan,target,frame,settings,note):
    """Draft a missing planned stage, never edit the approved parent or place an order."""
    from director import local
    require(isinstance(settings,dict),"派生设置须含母图、入口、保留项和变化项")
    job=plan["jobs"][target]
    parent=settings["parent"]
    base=plan["jobs"][parent]
    view=settings.get("view")
    angle=job.get("role")=="frame"
    if angle:
        require(job["kind"]==base["kind"]=="image" and base.get("role") in ("scene","frame")
                and label(view) and label(settings.get("landmarks")),
                "换机位需场景或起幅母图、目标视角与固定地标")
    else:
        require("view" not in settings and "landmarks" not in settings,"新视角请派生 frame，保留原母版")
        require(job["kind"]=="image" and job.get("role") in ("prop","character","scene")
                and base.get("role")==job["role"] and base.get("subject")==job["subject"]
                and label(job.get("stage")) and job["stage"]!=base.get("stage","base"),
                "仅为同一主体的另一阶段派生")
    require(pr.records[parent]["phase"]=="approved","请先验收母图")
    require("file" in job and not local(pr.base,job["file"]).exists(),"仅替换尚无实物的待制阶段占位图")
    require(not job.get("refs") and not job.get("parent"),"不可覆盖原有派生输入")
    route=settings["route"]
    require(plan.get("adapters",{}).get(route,{}).get("driver")=="agent","只拟定本机宿主生图任务")
    keep,change=settings["keep"],settings["change"]
    require(label(keep) and label(change) and keep!=change,"须区分不变特征与本次改变")
    if angle:
        prompt=(f"根据@图片1的固定空间重建一张实景起幅。保留{keep}。"
                f"@图片2是变化后的实帧，实见{note}。按此保留{change}。"
                f"机位与画幅为{view}。地标关系为{settings['landmarks']}。"
                "按场内方位重投影，不镜像复制旧构图。不保留过渡闪光、残影及无关遮挡。")
        job.pop("file")
        job.update(reason="composition",refs={"@图片1":parent,"@图片2":frame},route=route,prompt=prompt)
        return
    prompt=(f"以@图片1中的{job['subject']}为唯一母版。保留{keep}。"
            f"@图片2为实拍状态证据，观察到{note}。仅更新{change}。"
            "沿用母版的视图、构图和尺度，不引入证据帧中的其他主体、遮挡和瞬时光效。")
    job.pop("file")
    job.update(parent=parent,refs={"@图片1":parent,"@图片2":frame},reason="continuity",
               route=route,prompt=prompt)
    if job["role"]=="scene":
        job["custom_layout"]=True


def propose(pr,key,path,request):
    return batch(pr,key,path,[request],single=True)


def batch(pr,key,path,requests,single=False):
    """Draft several slots and views atomically. No revisions, uploads or orders."""
    from copy import deepcopy
    from impact import compare
    common=None
    if isinstance(requests,dict):
        tasks=pr.source.get("shotmap",{}).get("capture",{})
        wanted=requests.get("targets",[k for k,v in tasks.items() if v["source"]==key])
        require(isinstance(wanted,list) and wanted and all(label(t) and t in tasks and
                tasks[t]["source"]==key for t in wanted),"未指定有效的同源派生目标")
        require(not set(requests)-{"folder","file","targets","observed","states","uncertain"},
                "批量实帧参数无效")
        actual=requests.get("states")
        expect={}
        expanded=[]
        for target in wanted:
            expected=pr.jobs[target]["_capture"]["states"]
            expect.update(expected)
            expanded.append(dict(requests,target=target,states=expected,derive=tasks[target]["derive"]))
        require(actual==expect,"实测阶段与预定派生不符，请保留原稿并校正")
        common=expect
        requests=expanded
    require(isinstance(requests,list) and requests,"须列待派生素材或候选槽位")
    plan=deepcopy(pr.source)
    taken=set()
    rows=[]
    for request in requests:
        require(isinstance(request,dict) and label(request.get("target")),"缺目标任务")
        token=(request["target"],request.get("slot"))
        require((token[1] is None or label(token[1])) and token not in taken,"同一交接位置重复")
        taken.add(token)
        rows.append(_apply(pr,key,path,request,plan,common))
    diff=compare(pr.db,plan)
    require(not diff["in_flight"] and not diff["approved_at_risk"],"拟稿影响已通过或在途任务")
    out=dict(revision=pr.db["revision"],plan=plan,impact=diff,submitted=False)
    if single:
        out.update(frame=rows[0]["frame"],action=rows[0]["action"])
    else:
        out.update(action="batch",changes=rows)
    return out


def _apply(pr,key,path,request,plan,common):
    """Bind only the reviewed frame to one existing slot in a new plan draft."""
    from director import sha,local,read,digest
    require(isinstance(request,dict),"use_frame 需要所选帧与目标槽位")
    require(key not in getattr(pr,"watch_wait",{}),"视觉复核尚未解决，暂停继承")
    require(pr.records[key]["phase"]=="approved" and not pr.db.get("changed"),"请先复核来源视频")
    folder=local(pr.base,request["folder"])
    require(folder.parent==pr.media,"只接受本工程抽帧目录")
    report=read(local(pr.base,str((folder/"frames.json").relative_to(pr.base))))
    require(report["sha256"]==sha(path)==pr.records[key]["sha256"],"原片已变，请重新提取")
    if report.get("guards"):
        import statewatch
        statewatch.verify(pr,report["guards"])
    frame=next((r for r in report["frames"] if r["file"]==request["file"]),None)
    require(frame and frame["rank"] is not None,"只能使用最后镜段候选，必要时重设采用区间")
    image=local(pr.base,str((folder/frame["file"]).relative_to(pr.base)))
    require(image.parent==folder and sha(image)==frame["sha256"],"候选图片已变")
    target,slot=request["target"],request.get("slot")
    derive="derive" in request
    require(not derive or slot is None,"派生阶段与直接换帧不能混用")
    phase=pr.records[target]["phase"]
    # A missing local placeholder may already have been probed by a zero-submit run.
    require(target!=key and (phase=="pending" or (derive and phase=="failed" and
            "file" in pr.source["jobs"][target])),"只为待拍的下一条拟稿")
    job=plan["jobs"][target]
    captures=plan.get("shotmap",{}).get("capture",{})
    if target in captures:
        require(derive and captures[target]["source"]==key and
                captures[target]["derive"]==request["derive"],"派生来源或方案与预定不符")
        del captures[target]
    if derive:
        old=target
    else:
        require(job["kind"]=="video" and label(slot) and slot.startswith("@图片") and slot in job.get("refs",{}),"须指定已有视频图槽")
        require(slot in entry_slots(job,pr.jobs[target]["mode"]),"前镜结果只能作为起幅")
        old=job["refs"][slot]
        require(plan["jobs"][old].get("role")=="frame","仅换实景帧，禁止直接覆盖人物、道具或场景母图")
    require(not request.get("uncertain"),"关键状态仍不确定，请补看近景或另拟参考")
    note=request.get("observed")
    require(label(note),"需要实际画面依据")
    new="frame_"+frame["sha256"][:16]
    provenance={"observed":note,"states":common or request.get("states",{}),"pts":frame["pts"],
                "source":report["sha256"],"job":key,"guards":report.get("guards"),"tracks":frame.get("tracks")}
    previous=plan["jobs"].get(new,{}).get("frame_origin",{})
    if previous and any(previous.get(k)!=v for k,v in provenance.items()):
        new+="_"+digest(provenance)[:12]
    existing=plan["jobs"].get(new)
    if existing is not None:
        prev=existing.get("frame_origin",{})
        require(all(prev.get(k)==v for k,v in provenance.items()) and prev.get("image")==frame["sha256"]
                and prev.get("source")==report["sha256"] and local(pr.base,existing["file"]).is_file()
                and sha(local(pr.base,existing["file"]))==frame["sha256"],"帧已登记或来源变化，请核对后复用")
    if derive:
        derive_asset(pr,plan,target,new,request["derive"],note)
    else:
        job["refs"][slot]=new
    ledger=plan.get("shotmap",{})
    matched={}
    for group in ("scene_states","entity_states"):
        for field,rule in ledger.get(group,{}).items():
            for stage,entry in rule["stages"].items():
                if old in entry.get("refs",[]):
                    matched[rule.get("key",field)]=stage
                    if not derive and new not in entry["refs"]:
                        entry["refs"].append(new)
    require(request.get("states",{})==matched,"观察阶段与拟替换帧不符或缺项，先核实实际状态")
    origin=dict(job=key,source=report["sha256"],image=frame["sha256"],pts=frame["pts"],
                observed=note,states=common or matched)
    if report.get("guards"):
        origin["guards"]=report["guards"]
    if frame.get("tracks"):
        origin["tracks"]=frame["tracks"]
    if existing is None:
        plan["jobs"][new]=dict(kind="image",role="frame",file=str(image.relative_to(pr.base)),
                               wait_for=[key],frame_origin=origin)
    if derive and job.get("role")=="frame":
        require(matched,"换机位派生须先登记当前阶段的 frame")
        parent=plan["jobs"][request["derive"]["parent"]]
        scenes={name for name,rule in ledger.get("scene_states",{}).items() if rule["key"] in matched}
        require(parent["role"]!="scene" or parent["subject"] in scenes,"派生机位与场景母图不符")
    if matched and getattr(pr,"data",{}).get("_handoffs"):
        sources={e["source"] for e in pr.data["_handoffs"] if old in e["options"]
                 and (derive or target==e["target"])}
        require(not sources or key in sources,"实帧来源不属于该变化")
    return dict(target=target,slot=slot,frame=new,action="derive_asset" if derive else "bind_frame")


def verify(pr,job,path):
    from director import local,sha
    origin=job["frame_origin"]
    if origin.get("guards"):
        import statewatch
        statewatch.verify(pr,origin["guards"])
    source=pr.records[origin["job"]]
    require(source["phase"]=="approved" and source["sha256"]==origin["source"] and
            sha(local(pr.base,source["path"]))==origin["source"] and
            sha(path)==origin["image"],"回片或继承帧已变，请重新抽帧")


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("start",type=float)
    parser.add_argument("end",type=float)
    parser.add_argument("--guards",type=Path)
    args=parser.parse_args()
    result=scan(args.movie,args.output,[args.start,args.end],guards=project_io.read(args.guards) if args.guards else None)
    print(json.dumps([(x["file"],x["pts"],x["rank"]) for x in result["frames"]]))
