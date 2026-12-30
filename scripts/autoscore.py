"""Match chart metadata with permitted local recordings. Never fetch audio."""
import project_io
import argparse
from copy import deepcopy
import json
from pathlib import Path
from roughcut import label, number, require, span, plan
import musictrends


def overlaps(a,b):
    return min(a[1],b[1])-max(a[0],b[0])>1e-6


def tags(v):
    require(isinstance(v,list) and v and all(map(label,v)),"需要情绪或用途标签")
    return {musictrends.key(t) for t in v}


def seconds(xs):
    return [number(x) for x in xs]


def layout(edit):
    rows,total,_,_,_,duck=plan(edit,Path.cwd(),False)
    return rows,total,duck[1]


def shift_cut(edit,request,beats,locked):
    """Only retime a straight cut inside two specified silent B-roll handles."""
    rows,_,speech=layout(edit)
    shots=edit["clips"]
    idx=next((i for i,c in enumerate(shots[:-1]) if c["id"]==request["left"]),None)
    require(idx is not None,"未找到可移动的剪点")
    left,right=shots[idx:idx+2]
    cut=rows[idx]["dst_out"]
    lo,hi=span(request["range"])
    require(lo<=cut<=hi and right["id"]==request["right"],"剪点或镜次已变")
    if (any(c.get("gain",1)!=0 or c.get("audio_shift") or c.get("protect") or c.get("events")
            or c.get("enter_state") or c.get("leave_state") for c in (left,right))
            or rows[idx+1]["overlap"] or "rhythm" in edit or edit.get("lines")
            or any(r["overlap"] or r["shift"] for r in rows)):
        return "保留调度、同期声或既有时码"
    for new in sorted((v for v in beats if lo<=v<=hi),key=lambda v:abs(v-cut)):
        delta=new-cut
        if abs(delta)<1e-6:
            return "已对齐"
        if any(overlaps(sorted((new,cut)),w) for w in speech+locked):
            continue
        # No extension beyond the explicitly verified source handles.
        a,b=span(request["left_usable"])
        c,d=span(request["right_usable"])
        if not (a<=left["src"][0]<left["src"][1]+delta<=b and
                c<=right["src"][0]+delta<right["src"][1]<=d):
            continue
        trial=deepcopy(edit)
        trial["clips"][idx]["src"][1]+=delta
        trial["clips"][idx+1]["src"][0]+=delta
        try:
            layout(trial)
        except ValueError:
            continue
        edit.update(trial)
        return dict(before=cut,after=new)
    return "保留原剪点"


def candidate(track,part,scene,voices,charts,preferred,trend_mode="prefer"):
    start,end=span(scene["window"])
    length=end-start
    x,y=span(part["src"])
    focus=scene.get("hit")
    require(y<=number(track["seconds"])+1e-6,"乐段超出音源")
    target=tags(scene["tags"])
    traits=tags(part["tags"])
    if (not target.intersection(traits) or traits.intersection(map(musictrends.key,scene.get("avoid",[])))
            or not set(map(musictrends.key,scene.get("must",[])))<=traits):
        return None
    if focus is not None:
        offset=number(focus)-start
        require(0<=offset<length,"卡点超出音乐窗口")
        if part.get("hit") is None:
            return None
        x0=number(part["hit"])-offset
    else:
        x0=x
    x1=x0+length
    if abs(x0-x)<1e-7:
        x0=x
        x1=x+length
    if x0<x-1e-6 or x1>y+1e-6 or x0<0:
        return None
    vocal=part.get("kind")
    require(vocal in ("instrumental","singing","spoken"),"须明确纯音乐、演唱或念白")
    if vocal!="instrumental":
        if vocal not in scene.get("allow",["singing"]) or part.get("meaning_ok") is not True:
            return None
        intervals=part.get("words",[[x,y]])
        require(isinstance(intervals,list) and intervals,"人声区间不完整")
        for r in intervals:
            a,b=span(r)
            require(x<=a<b<=y,"唱词超出声明乐段")
            if overlaps([x0,x1],r):
                if a<x0-1e-6 or b>x1+1e-6:
                    return None
                if any(overlaps([start+a-x0-.15,start+b-x0+.2],v) for v in voices):
                    return None
    shape=scene.get("shape","any")
    require(shape in ("any","rise","fall","steady"),"未知能量走势")
    if shape!="any" and part.get("shape")!=shape:
        return None
    beats=sorted(start+v-x0 for v in seconds(part.get("beats",[])) if x0<=v<x1)
    if focus is not None and not part.get("estimated"):
        beats=sorted(set(beats+[focus]))
    accents=seconds(scene.get("accents",[]))
    require(all(start<=p<end for p in accents),"次卡点超出范围")
    fit=sum(any(abs(b-p)<=.08 for b in beats) for p in accents)/max(len(accents),1)
    relevant = [d for d in charts if not preferred or d["chart"] in preferred]
    bonus,evidence=musictrends.popularity(track,relevant,[d["chart"] for d in relevant])
    if trend_mode=="only" and not evidence:
        return None
    if trend_mode=="off":
        bonus,evidence=0,[]
    # A verified chart match can outweigh a secondary accent, never a failed
    # lyric, permission, duration, primary hit or must-have test.
    elif evidence:
        bonus+=12
    mood=80*len(target & traits)/len(target)
    score=round(mood+fit*14+bonus,3)
    return dict(asset=track["asset"],title=track["title"],artist=track["artist"],kind=vocal,
                src=[x0,x1],at=start,match=score,scene_fit=round(mood,2),accents=round(fit,3),
                trend=bonus,evidence=evidence,beats=beats,rights=track["rights"],estimated=bool(part.get("estimated")))


def arrangement(report,brief):
    """Optimize intended continuity over qualifying windows. Keep silence and hard scene resets."""
    cost=number(brief.get("switch_cost",6))
    require(0<=cost<=20,"换曲代价超界")
    path=[]
    state=[]
    for row,scene in zip(report,brief["scenes"]):
        opts=row["options"]
        if not opts or scene.get("reset") or (path and row["window"][0]-path[-1][0]["window"][1]>.001):
            finish_path(path,state)
            path,state=[],[]
        if not opts:
            continue
        # Collapse by recording for a cheap best-switch alternative.
        previous={}
        for i,(value,_) in enumerate(state):
            asset=path[-1][0]["options"][i]["asset"]
            if asset not in previous or value>previous[asset][0]:
                previous[asset]=(value,i)
        best=max(previous.values(),default=(0,None))
        nxt=[]
        for c in opts:
            value,back=best
            if state:
                value-=cost
                keep=previous.get(c["asset"])
                if keep and keep[0]>=value:
                    value,back=keep
            nxt.append((value+c["match"],back))
        state=nxt
        path.append((row,state))
    finish_path(path,state)


def finish_path(path,state):
    if not state:
        return
    idx=max(range(len(state)),key=lambda i:state[i][0])
    for row,states in reversed(path):
        best=row["options"][idx]
        row["local_rank"]=idx+1
        row["options"]=[best]+[v for v in row["options"] if v is not best][:2]
        idx=states[idx][1]


def propose(edit,brief,library,snapshot=None,now=None):
    require(not edit.get("video_only") and edit.get("music_mode","auto") in ("auto","existing","mixed"),
            "保留无配乐、纯画面或指定路线")
    require("music" not in edit and not edit.get("score"),"保留已有母带和乐段")
    require(brief.get("requested") is True and label(brief.get("use")),"需指定配乐和用途")
    rows,total,speech=layout(edit)
    prior_warnings=(snapshot or {}).get("warnings",[])
    snapshot=musictrends.refresh([],snapshot,now=now)
    snapshot["warnings"]+=prior_warnings
    charts=snapshot["charts"]
    preferred=brief.get("charts",[])
    trend_mode=brief.get("trend_mode","prefer")
    require(trend_mode in ("prefer","only","off"),"trend_mode 选 prefer、only 或 off")
    quiet=list(map(span,edit.get("no_score",[])))
    locked=list(map(span,brief.get("lock",[])))+quiet
    trial=deepcopy(edit)
    trial["score"]=[]
    trial.setdefault("duck_db",10)
    # Preserve untouched sound when no cue qualifies.
    seen=set()
    report=[]
    choices=[]
    for t in library:
        require(all(label(t.get(k)) for k in ("asset","artist","title")) and t["asset"] not in seen,
                "曲库缺曲目版本信息或重复编号")
        seen.add(t["asset"])
    last=0
    require(isinstance(brief.get("scenes"),list) and brief["scenes"],"缺配乐窗口")
    for n,scene in enumerate(brief["scenes"],1):
        start,end=span(scene["window"])
        require(last<=start and end<=total+1e-6,"配乐窗口须按序且不可相叠")
        last=end
        row=dict(window=[start,end],options=[])
        if "hit" in scene:
            row["hit"]=number(scene["hit"])
            require(start<=row["hit"]<end,"卡点超出音乐窗口")
        report.append(row)
        if any(overlaps([start,end],p) for p in quiet):
            row["note"]="保留静默，请另选入点"
            continue
        for t in library:
            if not (t.get("origin","existing")=="existing" and t.get("authorized") is True
                    and t.get("cleared") is True and label(t.get("rights"))
                    and isinstance(t.get("uses"),list) and brief["use"] in t["uses"]):
                continue
            if scene.get("only") and t["asset"]!=scene["only"]:
                continue
            for part in t.get("parts",[]):
                c=candidate(t,part,scene,speech,charts,preferred,trend_mode)
                if c:
                    row["options"].append(c)
        row["options"].sort(key=lambda v:(-v["match"],v["asset"],v["src"]))
        if not row["options"]:
            row["note"]="没有匹配的授权在榜版本，保持原声" if trend_mode=="only" else "无符合条件的授权乐段，保持原声"
            continue
    arrangement(report,brief)
    for n,(row,scene) in enumerate(zip(report,brief["scenes"]),1):
        if not row["options"]:
            continue
        start,end=row["window"]
        best=row["options"][0]
        choices.extend(best["beats"])
        fade=min(.35,(end-start)/4)
        item=dict(id=f"bgm_{n}",asset=best["asset"],at=start,src=best["src"],origin="existing",
                  rights=best["rights"],cleared=True,verified=False,gain=number(scene.get("gain",.18)),
                  fade=scene.get("fade",[fade,fade]))
        trial["score"].append(item)
    for left,right in zip(trial["score"],trial["score"][1:]):
        if (left["asset"]==right["asset"] and abs(left["src"][1]-right["src"][0])<1e-6
                and abs(left["at"]+left["src"][1]-left["src"][0]-right["at"])<1e-6
                and left["gain"]==right["gain"]):
            i,j=(int(q["id"].split("_")[1])-1 for q in (left,right))
            if not any("fade" in brief["scenes"][k] for k in (i,j)) and not brief["scenes"][j].get("reset"):
                left["fade"][1]=right["fade"][0]=0
    if speech and trial["score"]:
        require(number(trial["duck_db"])>0,"存在对白而自动压低被关闭，请核对混音意图")
    # Bind only to local files already declared by the caller. No URI resolution.
    for it in trial["score"]:
        it["file"]=next((t.get("file") or t["asset"]) for t in library if t["asset"]==it["asset"])
        require("://" not in it["file"] and not it["file"].startswith(("//",chr(92)*2)),"只绑定已授权本地文件")
    cuts=[]
    f=number(edit.get("fps",25))
    beat_grid=[round(b*f)/f for b in choices]
    for q in brief.get("flex",[]):
        cuts.append(shift_cut(trial,q,beat_grid,locked))
    layout(trial)
    return dict(edit=trial if trial["score"] else deepcopy(edit),review=report,duck_windows=speech,
                shortlist=[dict(chart=d["chart"],at=d["at"],source=d["source"],top=d["rows"][:5])
                           for d in charts if trend_mode!="off" and (not preferred or d["chart"] in preferred)],
                adjustments=cuts,warnings=snapshot["warnings"],pending=True)


def project_plan(source,brief,library,snapshot=None):
    import director
    from production_plan import timeline
    require(not brief.get("flex"),"正式工程按原镜次锁定，灵活剪点请先在独立粗剪中排演")
    data,_,_=director.compile_plan(source,director.routes(source))
    for t in library:
        job=data["jobs"].get(t["asset"],{})
        require(not t.get("file") or t["file"]==job.get("file"),"乐段标注与工程素材路径不同")
        require(job.get("kind")=="music" and "file" in job,"须绑定工程中已有的本地音乐素材")
    result=propose(timeline(data,None),brief,library,snapshot)
    revised=deepcopy(source)
    if result["edit"].get("score"):
        revised["edit"]["score"]=[{k:v for k,v in it.items() if k not in ("file","verified")}
                                   for it in result["edit"]["score"]]
        revised["edit"].setdefault("duck_db",10)
        director.compile_plan(revised,director.routes(revised))
    result["edit"]=revised["edit"]
    return result


def analyze(base,brief,tracks):
    """Use existing local material only. Peaks are audition suggestions, not verified beats."""
    import musicprobe
    from roughcut import probe
    for t in tracks:
        if t.get("analyze") is not True:
            continue
        require(t.get("origin","existing")=="existing" and t.get("authorized") is True
                and t.get("cleared") is True and label(t.get("rights"))
                and brief["use"] in t["uses"] and t["kind"]=="instrumental","自动扫段限确认可用的本地纯音乐")
        require(not Path(t["file"]).is_absolute() and ":" not in t["file"] and
                not t["file"].startswith(("/",chr(92))),"只读本曲库相对文件")
        p=(base/t["file"]).resolve()
        require(p.is_relative_to(base) and p.is_file(),"本地曲库缺文件")
        t["seconds"]=probe(p,"audio")[0]
        t["parts"]=[]
        for scene in brief["scenes"]:
            a,b=span(scene["window"])
            shape=scene.get("shape","any")
            offset=scene["hit"]-a if "hit" in scene else None
            for w in musicprobe.audition(p,b-a,offset,shape)["windows"]:
                values=w["quarter_dbfs"]
                delta=values[-1]-values[0]
                actual="rise" if delta>=3 else "fall" if delta<=-3 else "steady"
                t["parts"].append(dict(src=w["src"],hit=w["hit"],estimated=True,shape=actual,kind="instrumental",
                                       tags=t["tags"],attacks=w["attacks"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--trends",type=Path)
    parser.add_argument("--draft",type=Path)
    parser.add_argument("--refresh",nargs="+",choices=list(musictrends.SOURCES))
    opts=parser.parse_args()
    def load(file):
        return project_io.read(file)
    req=load(opts.input)
    if opts.trends:
        req["snapshot"]=load(opts.trends)
    if opts.refresh:
        original=req["source"]["edit"] if "source" in req else req["edit"]
        require(req["brief"].get("requested") is True and not original.get("video_only")
                and original.get("music_mode","auto") in ("auto","existing","mixed")
                and "music" not in original and not original.get("score"),"锁定配乐，不刷新")
        req["snapshot"]=musictrends.refresh(opts.refresh,req.get("snapshot"))
    fn=project_plan if "source" in req else propose
    if fn==propose:
        if any(t.get("analyze") for t in req["library"]):
            require(req["brief"].get("requested") is True and not req["edit"].get("video_only")
                    and req["edit"].get("music_mode","auto") in ("auto","mixed","existing")
                    and not req["edit"].get("score") and "music" not in req["edit"],"无配乐或已有母带，不扫曲")
            analyze(opts.input.resolve().parent,req["brief"],req["library"])
    result=fn(**req)
    if opts.draft:
        require(opts.draft.resolve().parent==opts.input.resolve().parent,"预剪文件须保留工程相对路径")
        with opts.draft.open("x",encoding="utf-8") as out:
            json.dump(result["edit"],out,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False,indent=2))
