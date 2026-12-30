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


def weapons(title, spec, points):
    """Optional, local to one motion timeline. Check declared grips and source events."""
    require(isinstance(spec, dict) and spec and spec.keys() <= {"grips","shots"},
            title+" 兵器排演字段错误")
    grips, shots = spec.get("grips", {}), spec.get("shots", {})
    require(isinstance(grips, dict) and isinstance(shots, dict) and (grips or shots),
            title+" 缺握持或发射目标")
    hands, final, events = {}, {}, {}
    def owners(names):
        require(isinstance(names,list) and all(label(x) and x.strip()==x for x in names)
                and len(set(names))==len(names),title+" 握持者需逐手唯一")
        return set(names)
    def exclusive():
        occupied=set()
        for group in hands.values():
            require(occupied.isdisjoint(group),title+" 同一只手重复占用")
            occupied.update(group)
    for prop, pair in grips.items():
        require(label(prop) and isinstance(pair,list) and len(pair)==2,title+" 缺握持初末态")
        hands[prop],final[prop]=map(owners,pair)
    exclusive()
    for tag,result in shots.items():
        require(label(tag) and result in ("hit","miss","unseen"),title+" 发射结果无效")
        events[tag]={}
    used = set()
    for p in points:
        if "grip" in p or "pulse" in p:
            require(p["cue"] not in used,title+" 兵器动作重复借用同一依据")
            used.add(p["cue"])
        if "grip" in p:
            g=p["grip"]
            require(isinstance(g,list) and len(g)==2 and label(g[0]) and g[0] in hands,
                    title+" 换手未指定已登记的兵器")
            prop=g[0]
            old,new=hands[prop],owners(g[1])
            require(old!=new,title+" 握持没有变化")
            require(not old or not new or old & new,title+" 换手缺共持或脱手")
            hands[prop]=new
            exclusive()
        if "pulse" not in p:
            continue
        item=p["pulse"]
        require(isinstance(item,list) and len(item)==2 and label(item[0]) and item[0] in events
                and item[1] in ("emit","recoil","hit","miss","echo","tail"),
                title+" 发射编号或事件无效")
        tag,phase=item
        log=events[tag]
        require(phase=="emit" or "emit" in log,title+" 释放前已出现反馈 "+tag)
        require(phase not in log or phase=="echo",title+" 重复发射或反馈 "+tag)
        require(phase not in ("hit","miss") or phase==shots[tag],title+" 命中与落空冲突 "+tag)
        if phase=="echo":
            require(p["at"]>log["emit"],title+" 回声须晚于声源")
        log[phase]=p["at"]
    require(hands==final,title+" 握持末态与下一镜预期不符")
    for tag,log in events.items():
        require("emit" in log and (shots[tag]=="unseen" or shots[tag] in log),
                title+" 缺发射或落点 "+tag)


def field(title, spec, points):
    """Replay named world states. Simultaneous cues all see the previous instant."""
    from itertools import groupby
    def name(v):
        return label(v) and v.strip()==v
    def mapping(d):
        return isinstance(d,dict) and d and all(name(k) and name(v) for k,v in d.items())
    require(isinstance(spec,dict) and {"start","end"} <= spec.keys() <= {"start","end","exclusive"}
            and mapping(spec["start"]) and mapping(spec["end"])
            and spec["start"].keys()==spec["end"].keys(),title+" 调度初末态须逐项对应")
    state=spec["start"].copy()
    slots=spec.get("exclusive",[])
    require(isinstance(slots,list) and all(map(name,slots)) and len(set(slots))==len(slots),
            title+" 独占位置无效")
    def check_slots():
        for slot in slots:
            require(list(state.values()).count(slot)<=1,title+" 重复占位 "+slot)
    check_slots()
    used=set()
    moved=False
    for at,group in groupby(points,key=lambda p:number(p["at"])):
        changes={}
        for p in group:
            if not ("move" in p or "needs" in p):
                continue
            msg=title+" "+str(at)+"s "+p["cue"]
            require(p["cue"] not in used,msg+" 重复借用调度依据")
            used.add(p["cue"])
            if "needs" in p:
                require(mapping(p["needs"]),msg+" 调度前提无效")
                for k,v in p["needs"].items():
                    require(state.get(k)==v,msg+" 前提未成立 "+k+" 应为 "+v+" 实为 "+str(state.get(k)))
            if "move" in p:
                delta=p["move"]
                require(isinstance(delta,dict) and delta,msg+" 缺调度变化")
                for k,pair in delta.items():
                    require(k in state and isinstance(pair,list) and len(pair)==2 and
                            all(map(name,pair)) and pair[0]!=pair[1],msg+" 调度对象或变化无效 "+str(k))
                    require(k not in changes,msg+" 同时重复移动 "+k)
                    require(state[k]==pair[0],msg+" 起点不接上拍 "+k+" 应为 "+state[k])
                    changes[k]=pair[1]
        if changes:
            moved=True
            state.update(changes)
            check_slots()
    require(moved,title+" 调度无变化")
    for k,v in spec["end"].items():
        require(state[k]==v,title+" 调度末态不符 "+k+" 应为 "+v+" 实为 "+state[k])


def motion(title, rule, job, data, shot_body=None):
    """Check declared pose cues on the planned source clock, never pixel content."""
    import promptcheck
    from flow import cue
    points = rule["stage"]["motion"]
    require(isinstance(points, list) and len(points) >= 2 and
            job.get("kind") == "video" and "file" not in job and
            rule.get("track", "picture") == "picture", title+" 动作排演需要视频正文和至少两个动作点")
    text = job["prompt"].split("【逐镜演绎】")[-1].split("【全局约束】")[0]
    text = promptcheck.timed_action(text,job["seconds"])
    ranges = list(promptcheck.RANGE.finditer(text))
    require(ranges, title+" 动作排演需要镜头起止时间")
    bounds = [(0, number(job["seconds"]))]
    if "beat" in rule:
        bounds.append(span(job["spans"][rule["beat"]-1]))
    if "src" in rule:
        bounds.append(span(rule["src"]))
    start, end = max(x for x,y in bounds), min(y for x,y in bounds)
    # Time is independent of prose order for simultaneous actions.
    active = {}
    last, cursor, floor = -1, 0, 0
    fields = {"at","cue","open","close"}
    if "weapons" in rule["stage"]:
        fields.update(("grip","pulse"))
    if "field" in rule["stage"]:
        fields.update(("move","needs"))
    anchors = []
    for p in points:
        require(isinstance(p, dict) and {"at","cue"} <= p.keys() <= fields,
                title+" 动作点字段有误")
        t, phrase = number(p["at"]), p["cue"]
        require(label(phrase) and start <= t < end and t >= last, title+" 动作点越界或时间倒置")
        require(text.count(phrase)==1 and (shot_body is None or phrase in shot_body),
                title+" 逐镜动作缺失、重复或错镜 "+phrase)
        pos = text.index(phrase)
        if t != last:
            floor = cursor
        require(pos >= floor, title+" 动作正文因果倒置 "+phrase)
        cursor = max(cursor, pos+len(phrase))
        last = t
        require(any(float(m[1]) <= t < float(m[2]) and
                    m.end() <= pos and pos+len(phrase) <= (ranges[i+1].start() if i+1<len(ranges) else len(text))
                    for i,m in enumerate(ranges)), title+" 动作未落在对应镜时 "+phrase)
        anchors.append(phrase)
        if "close" in p:
            k = p["close"]
            require(label(k) and k in active and active[k] < t, title+" 复原或分离缺少在先动作")
            del active[k]
        if "open" in p:
            k = p["open"]
            require(label(k) and k not in active, title+" 临时动作重复开始")
            active[k] = t
    require(not active, title+" 临时动作未收束 "+str(list(active)))
    require(cue(rule,data) in anchors, title+" 核心动作未登记到时间线上")
    if {"rhythm","continuous"} & rule["stage"].keys():
        import rhythm
        rhythm.check(title,rule["stage"],ranges)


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
                "route","art","acting","effect","motion","weapons","field","rhythm","continuous"},k+" 排演字段无效")
        job=data["jobs"][r["job"]]
        phrase=cue(r,data)
        body=bodies[r["shot"]] if "shot" in r else job.get("prompt","")
        if {"rhythm","continuous"} & cfg.keys():
            require("motion" in cfg,k+" 节奏排演需要镜内动作点")
        if "motion" in cfg:
            motion(k, r, job, data, body if "shot" in r else None)
        if "field" in cfg:
            require("motion" in cfg,k+" 多线调度需要镜内动作点")
            field(k,cfg["field"],cfg["motion"])
        if "weapons" in cfg:
            require("motion" in cfg,k+" 兵器排演需要镜内动作点")
            weapons(k,cfg["weapons"],cfg["motion"])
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
            if "field" in cfg:
                edge=cfg["field"]["start" if name=="enter" else "end"]
                for key in pose["state"].keys() & edge.keys():
                    require(pose["state"][key]==edge[key],k+" 调度与接缝不符 "+name+" "+key)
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
