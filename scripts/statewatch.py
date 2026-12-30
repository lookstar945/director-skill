"""Two-state visual triage on a reviewed interval. Never auto-approve a take."""
from roughcut import require,label,number

W,H=160,90
SIZE=W*H*3


def patch(frame,box):
    x,y,w,h=map(number,box)
    require(0<=x<x+w<=1.000001 and 0<=y<y+h<=1.000001 and w*W>=6 and h*H>=6,
            "状态框须在画面内且至少覆盖 6×6 个采样点")
    # Grid means preserve approximate structure and colour, unlike a global average.
    out=[]
    for j in range(6):
        for i in range(6):
            cells=[3*(min(H-1,int((y+(j+dy)*h/6)*H))*W+min(W-1,int((x+(i+dx)*w/6)*W)))
                   for dy in (.25,.75) for dx in (.25,.75)]
            out.extend(sum(frame[k+c] for k in cells)/4 for c in range(3))
    return out


def distance(a,b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)


def registered(pr,key):
    from director import local,sha
    require(pr is not None and pr.jobs.get(key,{}).get("kind")=="image","需要工程内的对照图片")
    rec=pr.records[key]
    require(rec["phase"]=="approved","对照图片尚未验收")
    path=local(pr.base,rec["path"])
    require(sha(path)==rec["sha256"],"对照图片已变化")
    return path,rec["sha256"]


def verify(pr,checks):
    for item in checks.values():
        require(item["status"]=="consistent","状态异常，先复核并重新取证")
        for ref in item["anchors"].values():
            if "job" in ref:
                require(registered(pr,ref["job"])[1]==ref["sha256"],"对照版本已变")


def classify(trace):
    require(trace,"空取样无法判定状态")
    bad=[r for r in trace if r["match"]!="new"]
    if not bad:
        return "consistent",[]
    runs=[]
    for r in bad:
        if not runs or runs[-1]["end"]+1!=r["n"] or runs[-1]["why"]!=r["match"]:
            runs.append(dict(start=r["n"],first=r["pts"],why=r["match"]))
        runs[-1].update(end=r["n"],last=r["pts"])
    return ("old_like" if any(r["why"]=="old" and r["end"]>r["start"] for r in runs)
            else "uncertain"),runs


def run(path,window,times,cuts,tracks,guards,pr):
    from framepick import decode
    from visualfix import brightness
    require(isinstance(guards,dict) and 1<=len(guards)<=6 and len(times)<=720,
            "一次比对 1–6 处，采用段至多 720 帧")
    pts,raw=decode(path,window,None,(W,H),721,rgb=True)
    require(pts==times and len(raw)==SIZE*len(times),"彩色帧时间不匹配")
    frames=memoryview(raw)
    def crop(n,box):
        return patch(frames[n*SIZE:(n+1)*SIZE],box)
    results,ids,start={},set(),0
    for name,g in guards.items():
        require(label(name) and ("track" in g)!=("box" in g),"状态检查须选一个跟踪对象或固定框")
        require(label(g.get("state",name)),"状态键不能为空")
        begin=number(g["start"])
        require(window[0]<=begin<=times[-1],"检查起点在取证区间外")
        first=next(i for i,t in enumerate(times) if t>=begin)
        require(first+1<len(times),"变化后至少留两帧")
        start=max(start,first)
        ids.add(first)
        tr=None
        if "track" in g:
            require(g["track"] in tracks,"跟踪对象未登记")
            tr=tracks[g["track"]]["trace"]
        refs,anchors={},{}
        for k in ("old","new"):
            ref=g[k]
            require(("n" in ref)!=("job" in ref),"对照须指定帧号或已验收图片")
            if "n" in ref:
                n=ref["n"]
                require(type(n) is int and 0<=n<len(times),"对照帧号越界")
                refs[k]=crop(n,ref["box"])
                anchors[k]=dict(n=n,pts=times[n],box=ref["box"])
                ids.add(n)
            else:
                img,digest=registered(pr,ref["job"])
                _,buf=decode(img,(0,1),None,(W,H),1,rgb=True)
                require(len(buf)==SIZE and registered(pr,ref["job"])[1]==digest,"对照图解码或版本异常")
                refs[k]=patch(buf,ref["box"])
                anchors[k]=dict(job=ref["job"],sha256=digest,box=ref["box"])
        gap=distance(refs["old"],refs["new"])
        require(gap>=10,"两种状态区分不足，换对照框或人工复核")
        trace=[]
        for i in range(first,len(times)):
            row=dict(n=i,pts=times[i])
            if tr is None and any(first<c<=i for c in cuts):
                row.update(match="cut")
            elif tr is not None and tr[i]["status"] not in ("anchor","follow"):
                row.update(match="lost")
            else:
                box=tr[i]["box"] if tr is not None else g["box"]
                a=crop(i,box)
                old,new=(distance(a,refs[k]) for k in ("old","new"))
                mode="unknown"
                if min(old,new)<=min(36,.55*gap) and abs(old-new)>=max(4,.18*gap):
                    mode="old" if old<new else "new"
                if mode!="new" and brightness(a,refs["new"]):
                    row["brightness_shift"]=True
                row.update(match=mode,old=round(old,2),new=round(new,2))
            trace.append(row)
        status,runs=classify(trace)
        for r in runs[:2]+[r for r in runs if r["why"]=="old"][:1]:
            ids.update((max(0,r["start"]-1),r["start"],r["end"]))
        results[name]=dict(status=status,anchors=anchors,start=times[first],gap=round(gap,2),
                           runs=runs[:5],count=len(runs),trace=trace,
                           **{k:g[k] for k in ("box","track","state") if k in g})
    return results,start,ids


def review_page(report,checks):
    """Offline source frames and a compact map of every checked sample."""
    from html import escape
    page=["""<!doctype html><html lang="zh-CN"><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' file:">
<title>回片状态复核</title><style>
body{background:#111c20;color:#e1edea;font:16px/1.65 system-ui;max-width:1100px;margin:4vw auto;padding:0 4vw}
h1,h2{color:#ffdaa3;font-weight:500}h1{font-size:26px}h2{font-size:20px}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:16px}
figure{margin:0;background:#1c3036;border-radius:10px;overflow:hidden}img{width:100%;display:block}
figcaption{padding:10px;font-size:14px}small,a{color:#a6d0d1}div{display:flex;height:28px;margin:12px 0}i{flex:1}
article{position:relative}b{position:absolute;border:2px solid #ffd084;pointer-events:none;box-sizing:border-box}
</style><main><small>回片复核　/　源片秒数</small>"""]
    modes={"new":"接近新态","old":"接近旧态","cut":"切镜待重标","lost":"跟踪中断","unknown":"无法判断"}
    colors={"new":"#66c1af","old":"#f08169","cut":"#8ca1ae","lost":"#8ca1ae","unknown":"#edbf72"}
    page.append("<h1>"+("有候选帧，需目视复核" if report["status"]=="review" else "暂停继承，检查异常区间")+"</h1>")
    from visualfix import panel
    page.append(panel(report))
    page.append("绿为接近新态，红为接近旧态，黄为无法判断，灰为切镜或跟踪中断。每格对应一帧。")
    for name,item in checks.items():
        page.append("<h2>"+escape(name)+"　"+str(item["start"])+" 秒起</h2><div>")
        for row in item["trace"]:
            m=row["match"]
            page.append(f'<i style="background:{colors[m]}" title="{row["pts"]} s　{modes[m]}"></i>')
        page.append("</div>")
        for r in item["runs"]:
            page.append(f'<p>{r["first"]} – {r["last"]} 秒　{modes[r["why"]]}</p>')
        page.append("<section>")
        samples={r["n"]:r for r in item["trace"]}
        for pic in report["frames"]:
            n=pic["n"]
            notes=[]
            box=None
            for key,ref in item["anchors"].items():
                if ref.get("n")==n:
                    notes.append("旧态对照" if key=="old" else "新态对照")
                    box=ref["box"]
            if n in samples:
                mode=samples[n]["match"]
                notes.append(modes[mode])
                if mode not in ("lost","cut"):
                    box=item.get("box") or pic["tracks"][item["track"]]["box"]
            if pic["rank"]:
                notes.append("候选 "+str(pic["rank"]))
            mark=""
            if box:
                x,y,w,h=box
                mark=f'<b style="left:{100*x}%;top:{100*y}%;width:{100*w}%;height:{100*h}%"></b>'
            src=pic["file"]
            page.append(f'<figure><article><a href="{src}"><img alt="原帧 {n}" src="{src}"></a>{mark}</article>'
                        f'<figcaption>{pic["pts"]} s　{" · ".join(notes)}</figcaption></figure>')
        page.append("</section>")
    return "".join(page)+'<p><a href="guards.json">逐帧记录</a>　<a href="frames.json">来源与版本</a></p></main></html>'
