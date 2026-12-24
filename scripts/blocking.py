"""Optional tests for risky flow goals. Reads declarations, never infers intent from pixels."""
from roughcut import label, number, require, span


def vector(seq,n=2):
    require(isinstance(seq,list) and len(seq)==n,"坐标维度错误")
    return tuple(map(number,seq))


def intersects(start,end,box):
    """Segment against the open interior. Edge contact is allowed."""
    low,high=0.,1.
    for a,b,left,right in zip(start,end,box[:2],box[2:]):
        if a==b:
            if not left<a<right:
                return False
            continue
        t,u=(left-a)/(b-a),(right-a)/(b-a)
        low=max(low,min(t,u))
        high=min(high,max(t,u))
    return low<high


def lift(p,title):
    # Local side view, y up, axis-aligned rigid bodies, translational motion only.
    require(isinstance(p,dict) and set(p)=={"unit","size","path","load","obstacles","rise","overlap","proof"}
            and label(p["unit"]) and label(p["proof"]),title+" 托举截面参数不全")
    w,h=vector(p["size"])
    rise,need=number(p["rise"]),number(p["overlap"])
    require(min(w,h,rise,need)>0,title+" 尺寸、升程和搭接必须为正")
    def rect(r):
        x,y,u,v=vector(r,4)
        require(x<u and y<v,title+" 矩形边界无效")
        return x,y,u,v
    require(isinstance(p["path"],list) and len(p["path"])>=2 and isinstance(p["obstacles"],list),
            title+" 缺进入路径或障碍列表")
    steps=[vector(q) for q in p["path"]]
    A,B,C,D=load=rect(p["load"])
    x,y=steps[-1]
    require(steps[-1]!=steps[-2] and abs(y+h-B)<=1e-7 and steps[-2][1]<y,
            title+" 须从下方接实承力面")
    require(min(x+w,C)-max(x,A)+1e-7>=need,title+" 搭接不足，不能用交叠证明承力")
    # Snap tiny floating point roundoff to the contact plane.
    y=B-h
    steps[-1]=(x,y)
    walls=[rect(r) for r in p["obstacles"]]
    for i,(a,b,c,d) in enumerate(walls+[load]):
        expanded=(a-w,b-h,c,d)
        for j,(s,t) in enumerate(zip(steps,steps[1:])):
            require(not intersects(s,t,expanded),f"{title} 进入段{j+1}穿过障碍或承力物{i+1}")
        if i<len(walls):
            require(not intersects((x,y),(x,y+rise),expanded) and
                    not intersects((A,B),(A,B+rise),(a-(C-A),b-(D-B),c,d)),
                    title+" 共同上升路径受阻 "+str(i+1))


def check(data,bodies,profiles):
    from flow import cue
    rules=data["flow"]
    order={s["id"]:i for i,s in enumerate(data.get("shotmap",{}).get("shots",[]))}
    bounds={}
    elapsed={}
    for shot in data.get("shotmap",{}).get("shots",[]):
        start=elapsed.get(shot["job"],0)
        end=elapsed[shot["job"]]=start+shot["seconds"]
        bounds[shot["id"]]=(start,end)
    for k,r in rules.items():
        if "stage" not in r:
            continue
        cfg=r["stage"]
        require(isinstance(cfg,dict) and cfg and set(cfg)<={"lift","enter","exit","after","read",
                "route","art","acting","effect"},k+" 排演字段无效")
        job=data["jobs"][r["job"]]
        phrase=cue(r,data)
        body=bodies[r["shot"]] if "shot" in r else job.get("prompt","")
        if {"acting","effect"} & cfg.keys():
            require("shot" in r,k+" 动作顺序需限定同镜，跨镜请用 after")
        def visible(s):
            require(label(s) and s in body,k+" 逐镜正文缺依据 "+str(s))
        if "lift" in cfg:
            lift(cfg["lift"],k)
            require(cfg["lift"]["proof"] in phrase,k+" 承力动作缺本拍依据")
        if "exit" in cfg or "enter" in cfg:
            require("shot" in r,k+" 动作接缝须指定镜头")
        for name in ("exit","enter"):
            if name not in cfg:
                continue
            pose=cfg[name]
            keys={"space","state","velocity","proof"}
            require(isinstance(pose,dict) and set(pose)==(keys if name=="exit" else keys|{"from","tolerance"})
                    and label(pose["space"]) and isinstance(pose["state"],dict) and pose["state"]
                    and all(label(a) and label(b) for a,b in pose["state"].items()),k+" 交接状态不全")
            v=vector(pose["velocity"])
            visible(pose["proof"])
            if name=="exit":
                continue
            src=pose["from"]
            require(label(src) and src in rules and rules[src].get("shot") in order
                    and order[rules[src]["shot"]]+1==order[r["shot"]],k+" 必须接相邻镜头")
            prev=rules[src].get("stage",{})
            old=prev.get("exit") if isinstance(prev,dict) else None
            require(isinstance(old,dict) and old.get("space")==pose["space"],k+" 缺同坐标系的出镜依据")
            require(old.get("state")==pose["state"],k+" 接入时物件、人物或残留状态变化")
            tol=number(pose["tolerance"])
            require(tol>=0 and all(abs(a-b)<=tol for a,b in zip(v,vector(old.get("velocity")))),
                    k+" 接入速度或方向跳变")
        if "route" in cfg:
            q=cfg["route"]
            require(isinstance(q,dict) and q and set(q)<={"mode","model","direct","native"}
                    and "route" in job and job["kind"]=="video",k+" 入口约束无效")
            if "direct" in q:
                refs=q["direct"]
                require(isinstance(refs,dict) and refs and all(label(a) and label(b) and job["refs"].get(a)==b
                        for a,b in refs.items()),k+" 所需参考未直接进入指定槽位")
            for key,actual in (("model",profiles[job["route"]]["model"]),("mode",job["mode"]),("native",job["native"])):
                require(key not in q or (type(q[key])==type(actual) and q[key]==actual),
                        k+" 更换入口后需重排 "+key)
        if "art" in cfg:
            art=cfg["art"]
            require(isinstance(art,dict) and art,k+" 缺造型依据")
            for token,detail in art.items():
                require(label(detail) and detail in data.get("design",{}).get(token,""),k+" 造型细节偏离设定 "+token)
                visible(detail)
        for name,keys in (("acting",("stimulus","response")),("effect",("source","receiver","tail"))):
            if name not in cfg:
                continue
            chain=cfg[name]
            require(isinstance(chain,dict) and set(chain)==set(keys),k+" 缺关键动作环节 "+name)
            end=0
            for key in keys:
                line=chain[key]
                visible(line)
                require(body.count(line)==1 and body.index(line)>=end,k+" 动作依据不唯一或顺序倒置 "+key)
                end=body.index(line)+len(line)
        if "after" in cfg:
            q=cfg["after"]
            require(isinstance(q,dict) and set(q)=={"goal","gap"} and label(q["goal"]) and q["goal"] in rules
                    and q["goal"]!=k and isinstance(q["gap"],list) and len(q["gap"])==2 and
                    0<=number(q["gap"][0])<=number(q["gap"][1]),k+" 接收时间或前因无效")
        if "read" in cfg:
            minimum=number(cfg["read"])
            require(minimum>0,k+" 缺正数读清时间")
            if "edit" not in data:
                spans=[]
                if job.get("seconds") is not None:
                    spans.append((0,number(job["seconds"])))
                if "shot" in r:
                    spans.append(bounds[r["shot"]])
                if "src" in r:
                    spans.append(span(r["src"]))
                if "beat" in r:
                    spans.append(span(job["spans"][r["beat"]-1]))
                require(spans and min(b for a,b in spans)-max(a for a,b in spans)+1e-6>=minimum,
                        k+" 表演时间不足")


    # An unedited plan can have no final timing yet, but a dependency cycle is impossible.
    done=set()
    for title in rules:
        chain=set()
        cur=title
        while cur is not None and cur not in done:
            require(cur not in chain,title+" 反应因果循环")
            chain.add(cur)
            cur=rules[cur].get("stage",{}).get("after",{}).get("goal")
        done.update(chain)


def windows(data,table):
    for k,r in data["flow"].items():
        cfg=r.get("stage",{})
        if not cfg:
            continue
        a,b=table[k]["at"]
        require(b-a+1e-6>=cfg.get("read",0),k+" 成片采用不足以读清")
        if "after" in cfg:
            q=cfg["after"]
            gap=a-table[q["goal"]]["at"][1]
            lo,hi=q["gap"]
            require(lo-1e-6<=gap<=hi+1e-6,k+" 成片过早或过迟接收 "+q["goal"])
        if "enter" in cfg:
            require(table[cfg["enter"]["from"]]["at"][1]<=a+1e-6,k+" 成片接缝倒序或重叠")
