"""Read-only checks of corresponding regions. No face recognition or auto-approval."""
from math import sqrt
from statistics import fmean

import framepick
from roughcut import label, number, require

W,H,N=640,360,12


def evidence(checks,result,observe,states=None):
    seen=result.get("identity_seen")
    require(isinstance(seen,dict) and seen.keys()==checks.keys(),"按对照原件逐一交 identity_seen")
    for key,target in checks.items():
        item=seen[key]
        observe(item,["seen","limit"])
        require(target["sha256"]==item.get("sha256"),key+" 身份对照版本错误")
        require(item["seen"].strip()!=item["limit"].strip(),key+" 区分实见和可验范围")
        if target["events"]:
            event=item.get("event")
            require(event in target["events"],key+" 身份对照落错拍")
            from roughcut import span
            a,b=span(result["story_seen"][event]["span"])
            require(a<=number(item.get("at"))<b,key+" 身份对照时间不在实测拍内")
    for event,fields in (states or {}).items():
        for field,rule in fields.items():
            if rule["start"]==rule["end"]:
                continue
            def times(refs):
                return [seen[k]["at"] for k in refs if k in seen and seen[k].get("event")==event]
            before=times(rule["refs"])
            after=times(rule["end_refs"])
            require(not before or not after or max(before)<min(after),field+" 前后版本实见次序倒置")


def region(raw,box):
    require(len(raw)==W*H*3 and isinstance(box,list) and len(box)==4,"缺可读画面或归一化局部框")
    x,y,w,h=map(number,box)
    require(0<=x<x+w<=1.000001 and 0<=y<y+h<=1.000001 and w*W>=2*N and h*H>=2*N,
            "局部框越界或过小，改看原片")
    # Pool 4x4 samples per cell. Preserve spatial order, compare colour separately.
    cells=[]
    for j in range(N):
        for i in range(N):
            ix=[min(W-1,int(W*(x+w*(i+(u+.5)/4)/N))) for u in range(4)]
            iy=[min(H-1,int(H*(y+h*(j+(v+.5)/4)/N))) for v in range(4)]
            indices=[3*(a+b*W) for a in ix for b in iy]
            cells.append([fmean(raw[k+c] for k in indices) for c in range(3)])
    rgb=[fmean(c) for c in zip(*cells)]
    gray=[.213*r+.715*g+.072*b for r,g,b in cells]
    mean=fmean(gray)
    contrast=sqrt(fmean((v-mean)**2 for v in gray))
    norm=[(v-mean)/max(contrast,1) for v in gray]
    return dict(norm=norm,rgb=rgb,luma=mean,contrast=contrast)


def compare(a,b):
    # Heuristics for sorting observations, not probabilities or identity thresholds.
    warn=[]
    aligned=flipped=None
    if min(a["contrast"],b["contrast"])<6:
        warn.append("纹理不足，结构不可判")
    else:
        x,y=a["norm"],b["norm"]
        aligned=round(fmean(u*v for u,v in zip(x,y)),3)
        flipped=round(fmean(v*x[(i//N)*N+N-1-i%N] for i,v in enumerate(y)),3)
        if flipped>aligned+.18 and flipped>.45:
            warn.append("横向反转更接近，查侧别和反打")
        if aligned<.45:
            warn.append("结构差异，查角度、遮挡、错位或变形")
    if abs(a["luma"]-b["luma"])>=30:
        warn.append("明暗偏移")
    if min(a["luma"],b["luma"])<22 or max(a["luma"],b["luma"])>235:
        warn.append("过暗或过亮，细节可信度低")
    rgb=[round(v-u,1) for u,v in zip(a["rgb"],b["rgb"])]
    if max(rgb)-min(rgb)>30:
        warn.append("色彩偏移，核衣料和光源")
    return dict(structure=aligned,mirrored=flipped,rgb_delta=rgb,review=warn)


def inspect(pr,key,spec):
    from director import local,sha
    require(isinstance(spec,dict) and label(spec.get("subject")),"需要同一主体名称")
    require(spec.keys()<={"subject","against","reference_box","other","other_box","samples"} and
            ("other" in spec)==("other_box" in spec),"局部对照参数错误")
    who=spec["subject"]
    paths={}
    def media(k,ref=False):
        require(label(k) and k in pr.jobs,"缺工程任务 "+str(k))
        job,rec=pr.jobs[k],pr.records[k]
        require((not ref or k not in pr.watch_wait) and rec["phase"] in (("approved",) if ref else ("approved","review")),
                k+" 对照未验或来源待核")
        require(job["kind"] in ("image","video") and (not ref or job["kind"]=="image"),"对照须为已验图")
        if ref or job.get("role") in ("character","prop"):
            require(job.get("role") in ("character","prop") and job.get("subject")==who,k+" 同主体对照不符")
        path=local(pr.base,rec["path"])
        require(path.is_file() and sha(path)==rec["sha256"],k+" 文件版本已变")
        paths[k]=path
        return job,rec

    def read(k,box,at=0):
        pts,raw=framepick.decode(paths[k],(at,at+1),None,(W,H),1,rgb=True)
        require(pts and at-.001<=pts[0]<at+1,k+" 未读到请求位置的画面")
        return pts[0],region(raw,box)

    job,rec=media(key)
    samples=spec.get("samples")
    video=job["kind"]=="video"
    require(isinstance(samples,list) and 1<=len(samples)<=(12 if video else 1),"单次视频最多 12 点，静图只选一处")
    anchors={}
    descriptors={}
    for field,box in (("against","reference_box"),("other","other_box")):
        if field=="other" and field not in spec:
            continue
        k=spec.get(field)
        require(k!=key,"不能拿待查任务自身当母图")
        j,r=media(k,True)
        require(all(a["role"]==j["role"] and a["sha256"]!=r["sha256"] for a in anchors.values()),
                "两张对照需同类不同版本")
        if job.get("role") in ("character","prop"):
            require(j["role"]==job["role"],"对照类型不符")
        anchors[field]=dict(job=k,role=j["role"],stage=j.get("stage","base"),
                            sha256=r["sha256"],box=spec.get(box))
        _,descriptors[field]=read(k,spec.get(box))
    results=[]
    for item in samples:
        require(isinstance(item,dict) and ("at" in item)==video,"视频给出源秒 at，静图不填")
        t=number(item.get("at",0))
        require(0<=t and (not video or t<rec["duration"]),"源秒越界")
        pos,desc=read(key,item.get("box"),t)
        require(not results or pos>results[-1]["pts"],"时间重复或倒序，需不同实帧")
        scores={tag:compare(a,desc) for tag,a in descriptors.items()}
        notes=[]
        if video and pos-t>.12:
            notes.append("实帧离请求位置较远")
        if "other" in scores:
            a,b=scores["against"]["structure"],scores["other"]["structure"]
            if a is not None and b is not None and b>a+.15:
                notes.append("更接近另一版，查误用或状态回退")
        results.append(dict(at=t,pts=pos,box=item["box"],scores=scores,review=notes))
    require(all(sha(p)==pr.records[k]["sha256"] for k,p in paths.items()),"分析期间原件变化")
    return dict(job=key,subject=who,sha256=rec["sha256"],anchors=anchors,samples=results,
                decision="仅供逐帧复看，未判定身份、磨损位置或通过验收")
