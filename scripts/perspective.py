"""Camera paths and projected scale of world-space segments. Offline, no media inference."""
import math
from spacecheck import vec
from roughcut import label, require, number

EPS=1e-7


def orbit(spec,start,end):
    require(set(spec)=={"center","radius","azimuth","height"},"环绕需 center、radius、azimuth、height")
    cx,cy=vec(spec["center"],2)
    radius=number(spec["radius"])
    require(radius>0,"环绕半径应为正")
    a,b=vec(spec["azimuth"],2)
    z,h=vec(spec["height"],2)
    def sample(t):
        u=(t-start)/(end-start)
        theta=math.radians(a+(b-a)*u)
        return [cx+radius*math.sin(theta),cy-radius*math.cos(theta),z+(h-z)*u]
    return sample


def rulers(doc,points,book):
    result={}
    for name,r in doc.get("rulers",{}).items():
        require(label(name) and isinstance(r,dict) and set(r)<={"base","size","meters","tip","direction"},
                "标尺名称或字段无效")
        base=r["base"]
        require(base in doc["points"],name+" 缺基点")
        require(("size" in r)!=("meters" in r),name+" 选择工程尺寸或独立米数")
        if "size" in r:
            require(book and r["size"] in book["sizes"],name+" 缺共同尺寸")
            unit=book["unit"]
            factor={"米":1,"厘米":.01,"毫米":.001,"m":1,"cm":.01,"mm":.001}.get(unit)
            if factor is None:
                factor=number(doc.get("unit_meters"))
            require(factor>0,"需指定一个自定义单位的米数")
            length=number(book["sizes"][r["size"]])*factor
        else:
            length=number(r["meters"])
        require(length>0,name+" 长度非正")
        if "tip" in r:
            tip=r["tip"]
            require("direction" not in r and tip in doc["points"] and tip!=base,name+" 末端无效")
        else:
            tip=name+"·端"
            require(tip not in points,name+" 末端重名")
            v=vec(r.get("direction",[0,0,1]))
            norm=math.hypot(*v)
            require(norm>EPS,name+" 方向无效")
            delta=[length*x/norm for x in v]
            points[tip]=lambda t,p=points[base],offset=delta:[x+y for x,y in zip(p(t),offset)]
        result[name]=(base,tip,length)
    return result


def parse(beat,lines):
    comparisons=beat.get("compare",[])
    require(isinstance(comparisons,list),"compare 需为数组")
    for c in comparisons:
        require(isinstance(c,dict) and set(c)<={"a","b","bounds","axis","gap","min_span"}
                and c["a"]!=c["b"] and c["a"] in lines and c["b"] in lines,"投影对照标尺无效")
        require(c.get("axis","y") in ("x","y","length"),"投影轴无效")
        lo,hi=c["bounds"]
        require(0<=number(lo) and (hi is None or number(hi)>=lo),"画面比例上下限无效")
        require(0<=number(c.get("gap",0))<=1 and number(c.get("min_span",0))>=0,"投影间隔或最小占幅无效")


def observe(beat,lines,world,uv,blocked,aspect,safe,errors,results):
    for c in beat.get("compare",[]):
        a,b=c["a"],c["b"]
        why=beat["name"]+" "+a+"/"+b
        axis=c.get("axis","y")
        view=[]
        for name in (a,b):
            start,tip,length=lines[name]
            if not math.isclose(math.dist(world[start],world[tip]),length,rel_tol=1e-5,abs_tol=EPS):
                errors.append(why+" "+name+" 两端真实距离改变，检查点位或形态")
            p,q=uv[start],uv[tip]
            if any(u is None or not (safe[0]<=u[0]<=safe[2] and safe[1]<=u[1]<=safe[3]) for u in (p,q)):
                errors.append(why+" "+name+" 端点越界，不能对比全长")
                continue
            if blocked[start] or blocked[tip]:
                errors.append(why+" "+name+" 端点被挡")
                continue
            dx,dy=abs(q[0]-p[0]),abs(q[1]-p[1])
            extent={"x":dx,"y":dy,"length":math.hypot(dx*aspect,dy)}[axis]
            if extent<EPS or extent+EPS<c.get("min_span",0):
                errors.append(why+" "+name+" 投影太短")
            view.append((extent,(p[0]+q[0])/2))
        if len(view)!=2 or min(x[0] for x in view)<EPS:
            continue
        actual=view[0][0]/view[1][0]
        truth=lines[a][2]/lines[b][2]
        lo,hi=c["bounds"]
        gap=abs(view[1][1]-view[0][1])
        if actual<lo-EPS or (hi is not None and actual>hi+EPS):
            errors.append(why+" 投影比例超出设定区间")
        if gap+EPS<c.get("gap",0):
            errors.append(why+" 画面横向间距不足")
        results.append(dict(a=a,b=b,world=truth,screen=actual,span=[x[0] for x in view],
                            bounds=c["bounds"],gap=gap,axis=axis))


def summary(report):
    stats={}
    for f in report["frames"]:
        for s in f.get("projection",[]):
            key=(f["shot"],s["a"],s["b"],s["axis"])
            value=s["screen"]
            row=stats.setdefault(key,dict(shot=key[0],a=key[1],b=key[2],axis=key[3],
                                         world=s["world"],low=value,high=value,min_gap=s["gap"]))
            row["low"]=min(row["low"],value)
            row["high"]=max(row["high"],value)
            row["min_gap"]=min(row["min_gap"],s["gap"])
    positions=[]
    if report.get("layout"):
        prev=None
        for frame in report["frames"]:
            air=frame.get("environment",{})
            key=frame["shot"],frame["stage"],air.get("state"),air.get("facts")
            if key==prev:
                continue
            prev=key
            visible={name:[round(x,4) for x in p] for name,p in frame["uv"].items()
                     if p and all(0<=x<=1 for x in p) and not frame["blocked"][name]}
            positions.append(dict(**({"environment":air} if air else {}),shot=key[0],stage=key[1],at=frame["t"],visible=visible,
                                  blocked={k:v for k,v in frame["blocked"].items() if v}))
    return dict(title=report["title"],samples=len(report["frames"]),issues=report["issues"],
                **({"positions":positions} if positions else {}),
                comparisons=list(stats.values()),**({"survey":report["survey"]} if report.get("survey") else {}))


def boards(plan):
    docs=plan["previs"]
    require(isinstance(docs,list) and docs,"previs 需为非空场次列表")
    if "layouts" in plan.get("shotmap",{}):
        import multiview
        docs=multiview.bind(plan,docs)
    for doc in docs:
        require(("air_phases" in doc and "environment" in doc and "layouts" in plan.get("shotmap",{}))
                or ("air_phases" not in doc and "environment" not in doc and
                    not any("air" in b or "air_proof" in b for b in doc["beats"]) and
                    not any("env_switch" in cam for cam in doc["shots"])),"环境检查必须绑定共享布局")
        require("dimensions" not in doc,"工程排练沿用顶层 dimensions")
        yield dict(doc,dimensions=plan.get("dimensions"))


def rehearse(plan,doc,history):
    """Carry axis sides only within the same declared layout and timeline."""
    from framing import simulate
    spec=plan.get("shotmap",{})
    sides=None
    if spec.get("layouts"):
        first=next(s for s in spec["shots"] if s["id"]==doc["shots"][0]["name"])
        if first["scene"] in spec["layouts"]:
            sides=history.setdefault((first["scene"],first["lane"]),{})
    return simulate(doc,sides=sides)


def audit(data,bodies):
    """Bind a scene to an uninterrupted timed shot range and declared editorial intent."""
    history={}
    spec=data.get("shotmap",{})
    shots=spec.get("shots",[])
    ids=[s["id"] for s in shots]
    summaries=[]
    used=set()
    for doc in boards(data):
        seq=[s["name"] for s in doc["shots"]]
        require(seq and seq[0] in ids,"机位预演需要对应 shotmap 镜号")
        i=ids.index(seq[0])
        run=shots[i:i+len(seq)]
        require(seq==ids[i:i+len(seq)] and len({(s["lane"],s["scene"]) for s in run})==1,
                "预演须与同场连续镜号一致")
        require(not used.intersection(seq),"同一镜头不能绑定多个正式机位方案")
        used.update(seq)
        if data.get("edit"):
            w,h=data["edit"].get("size",[1280,720])
            x,y=vec(doc["format"],2)
            require(math.isclose(x*h,y*w,rel_tol=1e-6),"预演画幅与剪辑画幅不一致")
        link=doc.get("link")
        if link is not None:
            require(link in spec.get("scale_links",{}),"预演关联的尺度交接不存在")
            chain=spec["scale_links"][link]
            require(set(seq)==set(chain["steps"]),"预演遗漏尺度交接镜头")
        start=0
        for shot,cam in zip(run,doc["shots"]):
            sid=shot["id"]
            end=start+shot["seconds"]
            require(math.isclose(end,cam["end"],abs_tol=1e-6),sid+" 机位切换时间与分镜不符")
            require(label(cam.get("cue")) and cam["cue"] in bodies[sid] and
                    cam["cue"] in data["jobs"][shot["job"]]["prompt"],sid+" 预演机位未落到本镜提交正文")
            air_cursor=0
            for beat in sorted(doc["beats"],key=lambda b:b["span"][0]):
                if "air_proof" in beat and start<=beat["span"][0]<end:
                    proof=beat["air_proof"]
                    offset=bodies[sid].find(proof,air_cursor)
                    require(offset>=0,sid+" 环境证据缺失或顺序错误")
                    air_cursor=offset+len(proof)
                    require(beat["span"][1]<=end and label(proof) and proof in bodies[sid] and
                            proof in data["jobs"][shot["job"]]["prompt"],sid+" 环境证据未落到对应镜内")
                if "layout_proof" in beat and start<=beat["span"][0]<end:
                    proof=beat["layout_proof"]
                    require(beat["span"][1]<=end and label(proof) and proof in bodies[sid] and
                            proof in data["jobs"][shot["job"]]["prompt"],sid+" 空间关系证据未落到对应镜内")
            if link is not None:
                step=chain["steps"][sid]
                if step["mode"]!="pause":
                    checks=[b for b in doc["beats"] if b.get("compare") and
                            start<=b["span"][0]<b["span"][1]<=end and b.get("proof")==step["proof"]]
                    require(checks,sid+" 缺镜内尺度证据的投影窗口")
                    if "pair" in chain:
                        pair=data["dimensions"]["pairs"][chain["pair"]]
                        def matches(c):
                            return [doc["rulers"][c[k]].get("size") for k in ("a","b")]==[pair["a"],pair["b"]]
                        require(any(any(matches(c) for c in b["compare"]) or
                                    (label(b.get("detail")) and b["detail"] in step["proof"]) for b in checks),
                                sid+" 尺寸对象不符，局部接力须指定可见细节")
            start=end
        report=summary(rehearse(data,doc,history))
        if report["issues"]:
            r=report["issues"][0]
            raise ValueError(f'机位预演 {r["shot"]} {r["from"]:g}–{r["to"]:g}s {r["reason"]}')
        summaries.append(report)
    return summaries
