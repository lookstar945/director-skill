"""Ordered transformation cues for generated shots. No media submission."""
import argparse
import json
import math
from pathlib import Path
from roughcut import label, require


def title(name, i):
    return f"{name} · {i}"


def prepare(data, bodies):
    events=data["transforms"]
    require(isinstance(events,dict) and events and bodies,"transforms 需要变化事件和 shotmap")
    jobs={s["id"]:s["job"] for s in data["shotmap"]["shots"]}
    order={k:i for i,k in enumerate(jobs)}
    limits={s["id"]:s["seconds"] for s in data["shotmap"]["shots"]}
    rules=data.setdefault("flow",{})
    require(isinstance(rules,dict),"flow 格式错误")
    for name,event in events.items():
        require(label(name) and isinstance(event,dict) and set(event)<={"stages","fixed","paths"},
                "变化事件字段无效")
        steps=event.get("stages")
        require(isinstance(steps,list) and len(steps)>=4,name+" 需要原态、过渡、落定和结果")
        prev=None
        spent={}
        beats={}
        cursor=0
        for i,row in enumerate(steps,1):
            key=title(name,i)
            require(isinstance(row,dict) and set(row)<={"shot","proof","first","beat","mark","carry","min_read"},
                    key+" 变化阶段字段无效")
            sid=row.get("shot")
            cue=row.get("proof")
            require(label(sid) and sid in bodies and label(cue),key+" 缺镜头或可见变化")
            job=jobs[sid]
            if "fixed" in event:
                fixed=event["fixed"]
                require(label(fixed) and fixed in data["jobs"][job]["prompt"],key+" 缺固定条件")
            if prev!=sid:
                require(prev is None or order[prev]<order[sid],key+" 镜头倒序")
                cursor=0
            at=bodies[sid].find(cue,cursor)
            require(at>=0,key+" 正文漏掉变化或次序错位")
            if "first" in row:
                phrase=row["first"]
                require(label(phrase) and phrase in cue and
                        all(phrase not in bodies[s] for s in list(jobs)[order[steps[0]["shot"]]:order[sid]]) and
                        phrase not in bodies[sid][:at],key+" 首次出现的状态提前或遗漏")
            if "carry" in row or (prev and jobs[prev]!=job):
                carry=row.get("carry")
                require(i>1 and label(carry) and carry in steps[i-2]["proof"] and carry in cue,
                        key+" 分段缺共同交接状态")
            if "min_read" in row:
                seconds=row["min_read"]
                require(type(seconds) in (int,float) and math.isfinite(seconds) and seconds>0,key+" 可读时间无效")
                spent[sid]=spent.get(sid,0)+seconds
                require(spent[sid]<=limits[sid]+1e-6,key+" 读清时间超过镜长")
            require(key not in rules,key+" 与已有检查项重名")
            rules[key]=dict(job=job,shot=sid,cue=cue,mark=row.get("mark",key),
                            keep=cue,change="允许非关键细节变化，保持可追踪的来路和先后")
            if "beat" in row:
                beat=row["beat"]
                require(type(beat) is int and beat>=beats.get(job,1),key+" 变化拍号倒序或无效")
                beats[job]=beat
                rules[key]["beat"]=beat
            prev,cursor=sid,at+len(cue)
        paths=event.get("paths")
        require(isinstance(paths,dict) and paths,name+" 缺部件或地标轨迹")
        for part,trace in paths.items():
            require(label(part) and isinstance(trace,list) and len(trace)==len(steps),name+" 轨迹长度不符")
            require(label(trace[0]) and label(trace[-1]) and any(label(x) for x in trace[1:-1]),
                    name+" 轨迹需要起点、中途和终点")
            for row,x in zip(steps,trace):
                require(x is None or (label(x) and x in row["proof"]),name+" 轨迹没有落在对应变化中 "+part)


def timeline(data, table):
    from production_plan import digest
    for name,event in data["transforms"].items():
        stamp=digest([name,event])
        last=0
        for i,row in enumerate(event["stages"],1):
            key=title(name,i)
            a,b=table[key]["at"]
            require(a>=last-1e-6,key+" 变化倒序或复核时段重叠")
            require(b-a+1e-6>=row.get("min_read",0),key+" 变化不够读清")
            table[key]["transform_basis"]=stamp
            last=b


def library():
    return json.loads((Path(__file__).resolve().parents[1]/"assets/transformations.json").read_text(encoding="utf8"))


def example(key, plain=False):
    d=library()[key]
    rows=d["phases"]
    name=d["name"]
    marks,stages,beats={},[],[]
    clock=0
    for n,(duration,text,point) in enumerate(rows,1):
        marks[title(name,n)]=dict(clip="main",track="picture",src=[clock,clock+duration])
        stages.append(dict(shot="S1",proof=text,beat=n,min_read=duration/2))
        if d["first"] in text and not any("first" in r for r in stages):
            stages[-1]["first"]=d["first"]
        beats.append(dict(action=duration-.4,hold=.4))
        clock+=duration
    require(any("first" in r for r in stages),name+" 首现线索无对应拍")
    setup=d["setup"]
    prompt=f"【整体设定】\n{setup}\n【逐镜演绎】\n镜1｜0–{clock}秒 " + "".join(t for _,t,_ in rows)
    return dict(version=1,brief=d["goal"],
        adapters={"demo":dict(driver="agent",kind="video",mode="text",native=True,model="offline",
                              max_seconds=45,prompt_format="plain" if plain else "standard")},
        jobs={"take":dict(kind="video",route="demo",native=True,seconds=clock,handles=[0,0],beats=beats,prompt=prompt)},
        shotmap=dict(world={"主线":{}},shots=[dict(id="S1",job="take",lane="主线",scene="现场",
                       seconds=clock,start=rows[0][1][:6],end=rows[-1][1][-6:])]),
        transforms={name:dict(stages=stages,paths={"辨认线索":[pt for _,_,pt in rows]},fixed=setup)},
        edit=dict(target=clock,size=[1280,720],fps=24,music_mode="off",story=["变化"],
                  clips=[dict(id="main",asset="take",src=[0,clock],lane="主线",events=[["变化",0,clock]])],
                  rhythm=dict(marks=marks)),
        inspection=dict(uses={"S1":dict(clip="main",src=[0,clock],reason="示范预排，实物待核")},require_uses=True))


def main():
    import director
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("key",nargs="?",choices=list(library()))
    cli.add_argument("--plain",action="store_true")
    cli.add_argument("--plan",action="store_true")
    args=cli.parse_args()
    if not args.key:
        for k,d in library().items():
            print(k,d["name"])
        return
    plan=example(args.key,args.plain)
    data,_,_=director.compile_plan(plan,director.routes(plan))
    print(json.dumps(plan,ensure_ascii=False,indent=2) if args.plan else data["jobs"]["take"]["prompt"])


if __name__=="__main__":
    main()
