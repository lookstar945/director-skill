"""Sample a proposed camera cut against shared world-space tracks. No media or orders."""
import project_io
import argparse
import bisect
import json
import math
from pathlib import Path
import sys

from spacecheck import vec, intersects, corners
import perspective


def need(condition, message):
    if not condition:
        raise ValueError(message)


def number(x):
    return vec([x], 1)[0]


def track(values, start, end):
    if len(values) == 3 and not isinstance(values[0], list):
        point = vec(values)
        return lambda t: point
    keys = [vec(k, 4) for k in values]
    times = [k[0] for k in keys]
    need(times and times[0] == start and times[-1] == end and
         all(a < b for a,b in zip(times, times[1:])), "轨迹须按秒递增且覆盖完整时段")

    def sample(t):
        i = bisect.bisect_right(times, t)
        if i == len(times):
            return keys[-1][1:]
        a,b = keys[i-1], keys[i]
        u = (t-a[0])/(b[0]-a[0])
        return [x+u*(y-x) for x,y in zip(a[1:],b[1:])]
    return sample


def project(at, aim, angle, aspect, ortho_width=None, up=None):
    from multiview import camera
    return camera(at,aim,angle,aspect,ortho_width,[0,0,1] if up is None else up)


def inside(p, rect=(0,0,1,1)):
    return p is not None and rect[0] <= p[0] <= rect[2] and rect[1] <= p[1] <= rect[3]


def simulate(doc, *, sides=None):
    fps = doc["fps"]
    need(type(fps) is int and 1 <= fps <= 120, "采样率限 1–120")
    width,height = vec(doc["format"],2)
    need(min(width,height) > 0, "画幅须为正")
    safe = vec(doc.get("safe",[0,0,1,1]),4)
    need(0 <= safe[0] < safe[2] <= 1 and 0 <= safe[1] < safe[3] <= 1, "安全框越界")
    shots = doc["shots"]
    need(isinstance(shots,list) and shots and isinstance(doc['points'],dict) and doc['points'] and isinstance(doc['beats'],list) and doc['beats'], "缺机位、观察点或观察要求")

    def frame(t):
        n = number(t)*fps
        need(abs(n-round(n)) < 1e-6, "时间边界需落在采样格上")
        return round(n)

    end = shots[-1]["end"]
    stop = frame(end)
    need(0 < stop <= 36000, "按场拆开，单场至多 36000 个采样点")
    points = {k:track(v,0,end) for k,v in doc["points"].items()}
    need(all(isinstance(k,str) and k.strip() for k in points), "观察点名称为空")
    lines=perspective.rulers(doc,points,doc.get("dimensions"))
    labels=doc.get("labels",{})
    need(isinstance(labels,dict) and all(k in points and isinstance(v,str) and v.strip()
         for k,v in labels.items()),"显示名称需对应有效点位")
    boxes = doc.get("boxes",[])
    phases=doc.get("phases",[])
    need(phases or not any("stages" in box for box in boxes),"阶段遮挡需要绑定场景布局")
    for box in boxes:
        corners(box)
        if "follow" in box:
            need(box["follow"] in points,"移动遮挡物缺定位点")
        need(isinstance(box["name"],str) and box["name"].strip(), "遮挡物缺名")
    need(len(set(b["name"] for b in boxes)) == len(boxes), "遮挡物重名")
    checks = []
    need(isinstance(doc.get('title','镜头排练'),str),'标题须为文字')
    for beat in doc["beats"]:
        a,b = map(frame,vec(beat["span"],2))
        need(0 <= a < b <= stop, "检查时段越界")
        seen = beat.get("show",[])
        hide = beat.get("hide",[])
        perspective.parse(beat,lines)
        for key,wall in beat.get("behind",{}).items():
            need(key in hide and wall in {v["name"] for v in boxes},"指定遮挡须登记隐藏点与遮挡物")
        need(all(isinstance(g,list) for g in (seen,hide)) and (seen+hide or beat.get("compare")) and
             set(seen+hide) <= points.keys() and not set(seen)&set(hide), "可见与隐藏要求无效")
        for left,right,gap in beat.get("order",[]):
            need(left in seen and right in seen and left!=right and 0<=number(gap)<=1, "左右间隔无效")
        for top,bottom,gap in beat.get("above",[]):
            need(top in seen and bottom in seen and top!=bottom and 0<=number(gap)<=1, "上下间隔无效")
        if "contact" in beat:
            x,y,tol = beat["contact"]
            need(x in seen and y in seen and x!=y and number(tol)>=0, "接触要求无效")
        need(isinstance(beat["name"],str) and beat["name"].strip(), "节拍缺名")
        checks.append((a,b,beat))
    axes = {}
    for name,pair in doc.get("axes",{}).items():
        need(isinstance(pair,list) and len(pair)==2 and len(set(pair))==2 and
             set(pair)<=points.keys(), "轴线需两个不同观察点")
        axes[name] = pair
    for values in doc["points"].values():
        if isinstance(values[0],list):
            for keyframe in values:
                frame(keyframe[0])
    for shot in shots:
        need(("at" in shot)!=("orbit" in shot),"机位需 at 或 orbit 二选一")
        for key in (("at","aim") if "at" in shot else ("aim",)):
            if isinstance(shot[key],list) and shot[key] and isinstance(shot[key][0],list):
                for keyframe in shot[key]:
                    frame(keyframe[0])
    last_side = {} if sides is None else sides
    frames,issues,active = [],[],{}
    start = 0
    for shot in shots:
        finish = frame(shot["end"])
        need(finish>start and isinstance(shot["name"],str) and shot["name"].strip(), "镜头顺序或名称无效")
        at=(perspective.orbit(shot["orbit"],start/fps,finish/fps) if "orbit" in shot
            else track(shot["at"],start/fps,finish/fps))
        aim=track(shot["aim"],start/fps,finish/fps)
        ortho=shot.get("ortho_width")
        angle=shot.get("hfov")
        if isinstance(angle,list):
            first,last=vec(angle,2)
            need(5<=first<=160 and 5<=last<=160,"水平视角限 5–160 度")
        axis = shot.get("axis")
        need(axis is None or (axis and axis in axes), "未知轴线")
        for i in range(start,finish):
            t = i/fps
            cam = at(t)
            target = aim(t)
            hfov=first+(last-first)*(i-start)/(finish-start) if isinstance(angle,list) else angle
            up=shot.get("up",[0,0,1])
            screen=project(cam,target,hfov,width/height,ortho,up)
            stage=next((v for begin,v in reversed(phases) if begin<=t+1e-8),None)
            solids=[box for box in boxes if "stages" not in box or stage in box["stages"]]
            projection=[]
            world = {k:v(t) for k,v in points.items()}
            uv = {k:screen(v) for k,v in world.items()}
            moving={}
            silhouettes=[]
            shifts={}
            actual=[]
            for box in solids:
                if "follow" in box:
                    k=box["follow"]
                    shifts[box["name"]]=[x-y for x,y in zip(points[k]((i+1)/fps),world[k])]
                    box=dict(box,base=[x+y for x,y in zip(world[k],box["base"])])
                    moving[box["name"]]=box["base"]
                actual.append(box)
                if phases:
                    polygon=[screen(v) for v in corners(box)]
                    if all(p is not None for p in polygon):
                        silhouettes.append(dict(points=polygon,actor="follow" in box))
            blocked = {k:[box["name"] for box in actual if k!=box.get("follow")
                          and intersects(screen.origin(v),v,box)] for k,v in world.items()}
            errors,notes = [],[]
            for box in actual:
                shift=shifts.get(box["name"],(0,0,0))
                def relative(p):
                    return [x-y for x,y in zip(p,shift)]
                for key in doc.get("walkers",[]):
                    if key!=box.get("follow") and intersects(world[key],relative(points[key]((i+1)/fps)),box):
                        errors.append(key+" 路径穿入"+box["name"])
                if intersects(cam,relative(at((i+1)/fps)),box):
                    errors.append("机位路径穿入"+box["name"])
            if not any(lo<=i<hi for lo,hi,_ in checks):
                errors.append('此时段未设置画面要求')
            if axis is not None:
                a,b = [world[k] for k in axes[axis]]
                dx,dy = b[0]-a[0],b[1]-a[1]
                cross = dx*(cam[1]-a[1])-dy*(cam[0]-a[0])
                if math.hypot(dx,dy)<1e-6:
                    errors.append(axis+" 轴端重合")
                elif abs(cross) > 1e-6:
                    side = cross>0
                    axis_key=(axis,*axes[axis])
                    if last_side.get(axis_key,side)!=side:
                        errors.append(axis+" 换侧，核画内过轴或重建关系")
                    last_side[axis_key]=side
            env=None
            if "environment" in doc:
                import atmosphere
                env=atmosphere.sample(doc,t,screen,world,actual)
            for lo,hi,beat in checks:
                if not lo<=i<hi:
                    continue
                if env:
                    atmosphere.check(beat,env,errors)
                notes.append(beat["name"])
                perspective.observe(beat,lines,world,uv,blocked,width/height,safe,errors,projection)
                for k in beat.get("show",[]):
                    if not inside(uv[k]):
                        errors.append(k+" 出画")
                    elif blocked[k]:
                        errors.append(k+" 被挡于"+"、".join(blocked[k]))
                    elif not inside(uv[k],safe):
                        errors.append(k+" 超出安全框")
                for k in beat.get("hide",[]):
                    if inside(uv[k]) and not blocked[k]:
                        errors.append(k+" 不应入画")
                for key,wall in beat.get("behind",{}).items():
                    if not inside(uv[key]) or wall not in blocked[key]:
                        errors.append(key+" 必须在画框内被"+wall+"遮挡")
                for x,y,gap in beat.get("order",[]):
                    if inside(uv[x]) and inside(uv[y]) and uv[y][0]-uv[x][0]+perspective.EPS < gap:
                        errors.append(x+" 与 "+y+" 左右颠倒或间距不足")
                for top,bottom,gap in beat.get("above",[]):
                    if inside(uv[top]) and inside(uv[bottom]) and uv[bottom][1]-uv[top][1]+perspective.EPS < gap:
                        errors.append(top+" 与 "+bottom+" 上下颠倒或高度差不足")
                if "contact" in beat:
                    x,y,tol = beat["contact"]
                    if math.dist(world[x],world[y]) > tol+1e-8:
                        errors.append(x+" 与 "+y+" 未达到接触距离")
            errors = list(dict.fromkeys(errors))
            for msg in errors:
                if msg not in active:
                    active[msg] = {"shot":shot["name"],"from":t,"reason":msg}
                    issues.append(active[msg])
                active[msg]["to"]=(i+1)/fps
            active = {m:active[m] for m in errors}
            frames.append(dict(**({"environment":env} if env else {}),t=t,shot=shot["name"],at=cam,aim=target,angle=hfov,ortho=ortho,projection=projection,
                               axis=axis,up=up,stage=stage,moving=moving,silhouettes=silhouettes,world=world,uv=uv,blocked=blocked,notes=notes,errors=errors))
        start=finish
        active.clear()
    from multiview import survey
    return dict(layout=bool(phases),basis=doc.get("basis",""),survey=survey(doc,frames),title=doc.get("title","镜头排练"),fps=fps,format=[width,height],safe=safe,
                axes=axes,boxes=boxes,issues=issues,frames=frames,rulers=lines,labels=labels)


def page(reports):
    data=json.dumps(reports,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    return Path(__file__).with_suffix(".html").read_text(encoding="utf8").replace("/*DATA*/",data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files",type=Path,nargs="+")
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    try:
        reports=[]
        for p in args.files:
            raw=project_io.read(p)
            doc=raw.get("plan",raw)
            if "previs" in doc:
                history={}
                reports.extend(perspective.rehearse(doc,b,history) for b in perspective.boards(doc))
            else:
                reports.append(simulate(doc))
        if args.out:
            need(args.out.suffix.lower()==".html","请给新的 HTML 路径")
            html=page(reports)
            args.out.parent.mkdir(parents=True,exist_ok=True)
            with args.out.open("x",encoding="utf8") as f:
                f.write(html)
        print(json.dumps([perspective.summary(r)
                          for r in reports],ensure_ascii=False,indent=2))
        return int(any(r["issues"] for r in reports))
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,OSError,OverflowError) as exc:
        print("输入有误或无法写入",exc,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
