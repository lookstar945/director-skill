"""Metric continuity in a declared set. Coordinates in metres, UV from top left."""
import math
from spacecheck import vec,intersects
from roughcut import require,number,label


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def delta(a,b):
    return [x-y for x,y in zip(a,b)]


def unit(v):
    size=math.hypot(*v)
    require(size>1e-7,"机位重合或画面上方向与视线平行，正俯拍请指定水平 up")
    return [x/size for x in v]


def cross(a,b):
    x,y,z=a
    u,v,w=b
    return [y*w-z*v,z*u-x*w,x*v-y*u]


def camera(at,aim,angle,aspect,ortho,up):
    forward=unit(delta(aim,at))
    right=unit(cross(forward,vec(up)))
    top=cross(right,forward)
    if ortho is None:
        require(5<=number(angle)<=160,"水平视角限 5–160 度")
        f=.5/math.tan(math.radians(angle/2))
    else:
        require(angle is None and number(ortho)>0,"正交取景宽度应为正，不同时填水平视角")
        f=1/ortho

    def origin(p):
        if ortho is None:
            return at
        depth=dot(delta(p,at),forward)
        return [x-depth*y for x,y in zip(p,forward)]

    def project(p):
        v=delta(p,at)
        depth=dot(v,forward)
        if depth<=1e-6:
            return None
        k=f if ortho else f/depth
        return [.5+k*dot(v,right),.5-k*aspect*dot(v,top)]

    def ray(uv):
        u,v=vec(uv,2)
        require(0<=u<=1 and 0<=v<=1,"实测位置须落在画框中")
        offset=[((u-.5)*x+(.5-v)*y/aspect)/f for x,y in zip(right,top)]
        if ortho:
            return [x+y for x,y in zip(at,offset)],forward
        return at,unit([x+y for x,y in zip(forward,offset)])
    project.right=right
    project.origin=origin
    project.ray=ray
    return project


def bind(plan,docs):
    """Expand the same physical geometry in every board, even after a cutaway."""
    import shotmap
    from framing import track
    spec=shotmap.resolve(plan)
    layouts=spec["layouts"]
    shots={s["id"]:s for s in spec["shots"]}
    lookup={c["name"]:doc for doc in docs for c in doc["shots"]}
    require(isinstance(layouts,dict) and layouts and set(layouts)<={s["scene"] for s in shots.values()},
            "空间布局未匹配分镜")
    for s in shots.values():
        if s["scene"] in layouts:
            require(s["id"] in lookup,s["id"]+" 缺同场预演")
    last={}
    expanded=[]
    ids={name:i for i,name in enumerate(shots)}
    require(all(d.get("shots") and all(c["name"] in ids for c in d["shots"]) for d in docs),
            "预演必须匹配分镜号")
    for doc in sorted(docs,key=lambda d:ids[d["shots"][0]["name"]]):
        require("environment" not in doc and "air_phases" not in doc,"分镜不得自行覆盖共享环境")
        run=[shots[c["name"]] for c in doc["shots"]]
        scene,lane=run[0]["scene"],run[0]["lane"]
        if scene not in layouts:
            expanded.append(doc)
            continue
        require(all((s["scene"],s["lane"])==(scene,lane) for s in run),"同一预演不能跨场跨线")
        layout=layouts[scene]
        fixed=layout["points"]
        require(fixed and not doc.get("boxes") and not set(fixed)&set(doc.get("points",{})),
                scene+" 不可在分镜里重建固定点或遮挡体")
        for p in fixed.values():
            vec(p)
        points={**fixed,**doc.get("points",{})}
        walkers=layout.get("walkers",[])
        require(set(walkers)<=doc.get("points",{}).keys(),scene+" 缺人物或物件轨迹")
        end=doc["shots"][-1]["end"]
        for key in walkers:
            path=track(points[key],0,end)
            token=scene,lane,key
            if token in last and math.dist(last[token],path(0))>1e-6:
                reason=run[0].get("relocate",{}).get(key)
                require(label(reason) and reason in plan["jobs"][run[0]["job"]]["prompt"],
                        key+" 回场位置跳变，缺重新定位依据")
            last[token]=path(end)
        rule=spec.get("scene_states",{}).get(scene)
        boxes=layout.get("boxes",[])
        for box in boxes:
            if "stages" in box:
                require(rule and box["stages"] and set(box["stages"])<=rule["stages"].keys(),
                        box["name"]+" 未知场景阶段")
        phases=[]
        start=0
        for shot,cam in zip(run,doc["shots"]):
            finish=cam["end"]
            key=rule["key"] if rule else None
            a=shot.get("before",{}).get(key)
            b=shot.get("after",{}).get(key,a)
            phases.append([start,a])
            if a!=b:
                require("switch" in cam,shot["id"]+" 缺形变落点 switch")
                t=start+number(cam["switch"])
                require(start<t<finish and abs(round(t*doc["fps"])-t*doc["fps"])<1e-6,
                        shot["id"]+" 形变落点须在镜内采样格")
                phases.append([t,b])
            else:
                require("switch" not in cam,shot["id"]+" 没有对应的场景形变")
            start=finish
        extra={}
        if "environment" in layout:
            import atmosphere
            extra=atmosphere.prepare(layout["environment"],run,doc,set(fixed)|set(walkers))
        else:
            require(not any("air" in b or "air_proof" in b for b in doc["beats"]),"缺环境配置")
        expanded.append(dict(doc,**extra,points=points,boxes=boxes,phases=phases,walkers=walkers,
                             fixed=list(fixed)))
    return expanded


def survey(doc,frames):
    """Reconstruct a fixed point from the widest pair. Reproject into every view."""
    results=[]
    for name,rule in doc.get("survey",{}).items():
        estimate=rule.get("estimate",False)
        require(type(estimate) is bool and (name not in doc["points"] if estimate else name in doc.get("fixed",[])),
                name+" 估算新点需新名称，复核只用于固定地标")
        tol=None if estimate else number(rule["meters"])
        err=number(rule["uv_error"])
        require((estimate or tol>0) and 0<err<1,"需正的世界误差和画框误差")
        rays=[]
        for obs in rule["views"]:
            t=number(obs["at"])*doc["fps"]
            require(0<=t<len(frames) and abs(t-round(t))<1e-6,"测量须在预演采样格内")
            f=frames[round(t)]
            require(obs["shot"]==f["shot"] and (estimate or not f["blocked"][name]),name+" 观察镜号不符或地标被挡")
            screen=camera(f["at"],f["aim"],f["angle"],doc["format"][0]/doc["format"][1],
                          f["ortho"],f["up"])
            o,d=screen.ray(obs["uv"])
            rays.append((o,d,screen,obs["uv"],f))
        require(len({o["shot"] for o in rule["views"]})>=2,name+" 需要两个不同机位的镜头")
        det,i,j=max((1-dot(r[1],s[1])**2,i,j) for i,r in enumerate(rays)
                    for j,s in enumerate(rays[:i]))
        require(det>=math.sin(math.radians(3))**2,name+" 视线近乎共线，无法可靠定位")
        a,u=rays[i][:2]
        b,v=rays[j][:2]
        w=delta(b,a)
        c=dot(u,v)
        t=(dot(w,u)-c*dot(w,v))/det
        s=c*t-dot(w,v)
        xyz=[(x+y+t*dx+s*dy)/2 for x,y,dx,dy in zip(a,b,u,v)]
        dist=None if estimate else math.dist(xyz,doc["points"][name])
        errors=[]
        for _,_,screen,uv,frame in rays:
            p=screen(xyz)
            require(p is not None,name+" 推算点位于机位后方")
            errors.append(math.dist(uv,p))
            for box in doc.get("boxes",[]):
                if box.get("follow")==name:
                    continue
                if "stages" not in box or frame["stage"] in box["stages"]:
                    if "follow" in box:
                        box=dict(box,base=frame["moving"][box["name"]])
                    require(not intersects(screen.origin(xyz),xyz,box),name+" 推算点被"+box["name"]+"遮挡")
        require(max(errors)<=err,f"{name} 多视角不一致，最大画框偏差 {max(errors):.4f}")
        if not estimate:
            require(dist<=tol,f"{name} 偏离原布局 {dist:.3f} m")
        results.append(dict(point=name,xyz=xyz,meters=dist,max_uv=max(errors),views=len(rays),
                            estimate=estimate))
    return results
