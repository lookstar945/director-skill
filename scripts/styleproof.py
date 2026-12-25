"""Read-only side-by-side evidence. Never nominate style samples for inheritance."""
from html import escape
from project_io import publish_directory
from roughcut import label,require,span,number
import framepick


def select(rows,cuts,at):
    last=len(rows)-1
    labels={}
    def mark(n,why):
        labels.setdefault(n,[]).append(why)
    mark(0,"入镜")
    mark(last//2,"中段")
    mark(last,"出镜")
    if at is not None:
        n=min(range(len(rows)),key=lambda k:abs(rows[k]["pts"]-at))
        mark(n,"指定时刻附近")
    else:
        possible=[i for i in range(1,last) if i not in cuts and i-1 not in cuts and i+1 not in cuts]
        if possible:
            n=max(possible,key=lambda i:rows[i]["delta"])
            mark(n,"画面变化较大")
        else:
            return labels
    if n>0 and n not in cuts:
        mark(n-1,"前一帧")
    if n<last and n+1 not in cuts:
        mark(n+1,"后一帧")
    return labels


def sample(pr,key,dest,window,at,previous):
    from director import local,sha
    import watch
    job=pr.jobs[key]
    rec=pr.records[key]
    require(job["kind"] in ("video","image") and rec.get("phase") in ("approved","review"),
            key+" 缺待审或已验收画面")
    if previous:
        require(rec["phase"]=="approved" and key not in pr.watch_wait,key+" 参考尚未通过或有待核疑点")
    path=local(pr.base,rec["path"])
    require(sha(path)==rec["sha256"],key+" 画面版本已变")
    dest.mkdir(parents=True,exist_ok=False)
    if job["kind"]=="image":
        require(window is None and at is None,"静帧不填时码")
        bounds=[0,1]
        times=[0.]
        tags={0:["参考图"]}
        cuts=[]
    else:
        bounds=list(span(window if window is not None else watch.window(pr,key)))
        a,b=bounds
        require(b-a<=20 and b<=rec["duration"]+.001,"选择实际源片内至多 20 秒")
        if at is not None:
            require(a<=number(at)<b,"指定时刻须在采用区间内")
        times,raw=framepick.decode(path,bounds,None)
        rows=framepick.measure(raw,times)
        cuts,_=framepick.choose(rows)
        tags=select(rows,cuts,at)
    ids=sorted(tags)
    pts,_=framepick.decode(path,bounds,(dest,ids))
    require(pts==[times[i] for i in ids] and sha(path)==rec["sha256"],"抽帧版本或时码变化")
    frames=[]
    for index,n in enumerate(ids,1):
        img=dest/f"{index:02d}.png"
        frames.append(dict(file=dest.name+"/"+img.name,pts=times[n],labels=tags[n],sha256=sha(img)))
    return dict(job=key,sha256=rec["sha256"],frames=frames,cuts=[times[n] for n in cuts],
                window=bounds if job["kind"]=="video" else None,phase=rec["phase"],
                style=pr.data.get("_style_review",{}).get(key,{}))


def page(report):
    lines=['''<!doctype html><html lang="zh-CN"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' file:">
<title>画风与动态复核</title><style>
body{max-width:1200px;background:#111b20;color:#e7eeee;font:16px/1.7 system-ui;margin:3em auto;padding:0 4vw}
h1,h2,strong{color:#ffcf93}small,a{color:#abdad8}section{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr))}
figure{margin:0;background:#203036;border-radius:8px;overflow:hidden}img{width:100%;display:block}figcaption{padding:8px}p{overflow-wrap:anywhere}
</style><h1>画风与动态复核</h1><p>按源秒抽样，点开看原帧。帧差可能来自运镜、闪光或遮挡。切点两侧分开看，不能凭这几帧判定全片稳定。</p>''']
    for side,title in (("previous","参照"),("current","本镜")):
        if side not in report:
            continue
        part=report[side]
        style=part["style"]
        lines.append("<h2>"+title+"　"+escape(part["job"])+"　"+escape(str(style.get("media") or ""))+"</h2>")
        if style.get("locks"):
            lines.append("<p>保留　"+escape("　".join(style["locks"].values()))+"</p>")
        if "shift" in style:
            lines.append("<p>预定切换　"+escape(style["shift"]["cue"]+"　"+style["shift"]["why"])+"</p>")
        if "motion" in style:
            lines.append("<p>"+escape(style["motion"])+"</p><strong>"+escape(style["review"])+"</strong>")
        if part["cuts"]:
            lines.append("<p>疑似切镜　"+escape(str(part["cuts"][:12]))+" 秒</p>")
        lines.append("<section>")
        for frame in part["frames"]:
            src=frame["file"]
            labeltext=" · ".join(frame["labels"])
            lines.append(f'<figure><a href="{src}"><img src="{src}" alt="{labeltext}"></a>'
                         f'<figcaption>{frame["pts"]} 秒　{labeltext}</figcaption></figure>')
        lines.append("</section>")
    return "".join(lines)+'<p>复看原片，核对转头和受光、比例与接触、笔触或材质、特效退去后的恢复。未见的部分记为待核。</p><a href="style.json">源片与版本</a></html>'


def inspect(pr,key,folder,opts):
    from director import write
    require(isinstance(opts,dict) and set(opts)<={"src","at","against","ref_src","ref_at"},
            "画风复核只接收 src、at、against、ref_src、ref_at")
    require(not pr.db.get("changed"),"来源变化，先核版本")
    prior=opts.get("against")
    require(prior is None or (label(prior) and prior!=key and prior in pr.jobs),"需指定本工程另一份参考")
    require(prior or not set(opts)&{"ref_src","ref_at"},"缺对照素材")
    destination=folder
    with publish_directory(destination) as folder:
        result=dict(review_only=True,media_verified=False)
        if prior:
            result["previous"]=sample(pr,prior,folder/"before",opts.get("ref_src"),opts.get("ref_at"),True)
        result["current"]=sample(pr,key,folder/"after",opts.get("src"),opts.get("at"),False)
        write(folder/"style.json",result)
        (folder/"review.html").write_text(page(result),encoding="utf8")
    return dict(index=str(destination/"review.html"),**result)

