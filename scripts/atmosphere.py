"""Direct paths and flat-ground proxies for preproduction, in world metres."""
import math
from roughcut import require, label, number
from spacecheck import vec, intersects
from multiview import dot, delta, unit


def dependencies(jobs,spec,handoffs=None):
    owners={s["key"] for s in spec.get("scene_states",{}).values()}
    keys={}
    for scene,layout in spec["layouts"].items():
        if "environment" in layout:
            key=layout["environment"]["key"]
            require(label(key) and key not in owners,"环境须有独立状态键")
            owners.add(key)
            keys[scene]=key
    latest={}
    for shot in spec["shots"]:
        scene,job=shot["scene"],shot["job"]
        token=shot["lane"],scene
        updates=shot.get("after",{})
        require(all(s==scene or k not in updates for s,k in keys.items()),"跨场改写环境")
        if scene not in keys:
            continue
        k=keys[scene]
        prior=latest.get(token)
        if prior and prior!=job:
            jobs[job]["wait_for"]=sorted(set(jobs[job].get("wait_for",[]))|{prior})
            if handoffs is not None:
                row=dict(source=prior,target=job,key=k,stage=shot.get("before",{}).get(k),
                         options=[],visible=True,kind="environment")
                if row not in handoffs:
                    handoffs.append(row)
        if k in updates and updates[k]!=shot.get("before",{}).get(k):
            latest[token]=job


def prepare(e, run, doc, points):
    key=e["key"]
    lights,sounds=e.get("lights",{}),e.get("sounds",{})
    sources=set(lights)|set(sounds)
    require(label(key) and sources and not set(lights)&set(sounds) and
            all(label(k) and "." not in k for k in sources),"光源和声源须独立命名")
    if sounds:
        require(e.get("listener") in points,"缺听点")
    for s in sounds.values():
        require(s.get("at") in points,"声源位置无效")
    for light in lights.values():
        targets=light.get("receivers")
        require(isinstance(targets,list) and targets and set(targets)<=points
                and label(light.get("color")),"缺受光点或光色")
        require(("at" in light)!=("toward" in light),"光源位置和方向二选一")
        if "at" in light:
            require(light["at"] in points,"灯位须登记为固定点或连续轨迹")
        else:
            require(vec(light["toward"])[2]>0 and "pool" not in light,"远光须指向上空，不计算远光倒影")
        if "pool" in light:
            x,y,u,v=vec(light["pool"],4)
            require(x<u and y<v,"积水边界错误")
    for name,s in e["states"].items():
        require(label(name) and label(s.get("weather")) and label(s.get("bed"))
                and isinstance(s["active"],list) and set(s["active"])<=sources
                and vec(s["wind"])[2]==0,"环境状态须声明天气、水平风、底声和有效源")
    phases=[]
    start=0
    for shot,cam in zip(run,doc["shots"]):
        a=shot.get("before",{}).get(key)
        b=shot.get("after",{}).get(key,a)
        require(a in e["states"] and b in e["states"],shot["id"]+" 缺环境阶段")
        phases.append((start,a))
        if a!=b:
            t=start+number(cam.get("env_switch"))
            require(start<t<cam["end"] and abs(round(t*doc["fps"])-t*doc["fps"])<1e-6
                    and label(shot.get("cause")),shot["id"]+" 环境变化缺镜内落点或成因")
            phases.append((t,b))
        else:
            require("env_switch" not in cam,"环境没有变化")
        start=cam["end"]
    for beat in doc["beats"]:
        require(isinstance(beat.get("air"),dict) and beat["air"] and label(beat.get("air_proof")),
                "每个环境节拍须有检查项与正文证据")
        lo,hi=beat["span"]
        require(not any(lo<t<hi for t,_ in phases),"环境节拍须在换镜或环境变化处拆分")
    return dict(environment=e,air_phases=phases)


def extend(p,d,k):
    return [x+y*k for x,y in zip(p,d)]


def reflection(p,pool,screen,obstruct):
    mirror=[p[0],p[1],-p[2]]
    eye=screen.origin(mirror)
    if min(eye[2],p[2])<=0:
        return "无交点"
    patch=extend(eye,delta(mirror,eye),eye[2]/(eye[2]+p[2]))
    a,b,c,d=pool
    if not (a<=patch[0]<=c and b<=patch[1]<=d):
        return "水外"
    uv=screen(patch)
    if not uv or not all(0<=x<=1 for x in uv):
        return "画外"
    return "遮挡" if obstruct(eye,patch) or obstruct(patch,p) else "可见"


def sample(doc,t,screen,world,boxes):
    e=doc["environment"]
    state=next(v for begin,v in reversed(doc["air_phases"]) if begin<=t+1e-8)
    s=e["states"][state]
    def side(dx):
        return "画右" if dx>1e-6 else "画左" if dx< -1e-6 else "无横移"
    def blocked(a,b,*skip):
        return any(box.get("follow","") not in skip and intersects(a,b,box) for box in boxes)
    facts={"天气":s["weather"],"底声":s["bed"],"风向":side(dot(s["wind"],screen.right))}
    paths=[]
    for k,v in e.get("sounds",{}).items():
        if k not in s["active"]:
            facts[k]="停止"
            continue
        a,b=world[v["at"]],world[e["listener"]]
        hit=blocked(a,b,v["at"],e["listener"])
        facts[k]="隔挡" if hit else "直达"
        paths.append([a,b,"声",hit])
    for k,v in e.get("lights",{}).items():
        on=k in s["active"]
        src=v.get("at","")
        facts[k+".光色"]=v["color"] if on else "熄灭"
        if "pool" in v:
            facts[k+".倒影"]=reflection(world[src],v["pool"],screen,
                lambda a,b:blocked(a,b,src)) if on else "熄灭"
        for target in v["receivers"]:
            key=k+"."+target
            facts[key+".影向"]="无直投"
            if not on:
                facts[key]="熄灭"
                continue
            a=world[target]
            d=delta(world[src],a) if src else unit(v["toward"])
            require(math.hypot(*d)>1e-6,"光源与受光点重合")
            b=world[src] if src else extend(a,d,1e6)
            hit=blocked(a,b,target,src)
            facts[key]="遮挡" if hit else "直射"
            paths.append([a,world[src] if src else extend(a,d,2),"光",hit])
            if hit or d[2]<=1e-6 or a[2]<=0:
                continue
            end=extend(a,d,-a[2]/d[2])
            foot,tip=screen([*a[:2],0]),screen(end)
            facts[key+".影向"]=("截断" if blocked(a,end,target) else
                              side(tip[0]-foot[0]) if foot and tip else "不可投影")
    return dict(state=state,facts=facts,paths=paths)


def check(beat,env,errors):
    for k,v in beat["air"].items():
        require(k in env["facts"] and label(v),"未知环境检查项或值无效 "+k)
        actual=env["facts"][k]
        if actual!=v:
            errors.append(k+" 预期"+v+"，实算"+actual)
