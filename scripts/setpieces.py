"""Optional checks on selected visual beats. Creative decisions stay in the screenplay."""
import json
from pathlib import Path

import flow
from roughcut import label, number, require, span
from production_plan import digest


def prepare(data,bodies):
    book=data["moments"]
    require(isinstance(book,dict) and book,"moments 需要已选名场面")
    rules=data.get("flow",{})
    shots={s["id"]:s for s in data.get("shotmap",{}).get("shots",[])}
    for title,m in book.items():
        require(label(title) and isinstance(m,dict) and
                set(m)<={"choice","rule","path","peak","min_read","fallback","unbroken"} and
                all(label(m.get(f)) for f in ("choice","rule","fallback")),str(title)+" 缺人物选择、场面规律或简化拍法")
        path=m.get("path")
        require(isinstance(path,list) and len(path)>=2 and all(label(t) and t in rules for t in path)
                and len(path)==len(set(path)) and m.get("peak") in path,title+" 需引用已登记且不重复的画面证据和主画面")
        read=m.get("min_read",{})
        require(isinstance(read,dict) and set(read)<=set(path),title+" 读清时间未对应本场")
        last={}
        totals={}
        for name in path:
            r=rules[name]
            require(r.get("track","picture")=="picture",name+" 须有画面依据，声音另走原声或配音核对")
            sid=r.get("shot")
            if "file" in data["jobs"][r["job"]]:
                require("src" in r and "edit" in data,name+" 已有片段须指定采用证据区间")
                a,b=span(r["src"])
                duration=b-a
            else:
                require(sid in bodies,name+" 需把关键动作落到指定分镜")
                text=flow.cue(r,data)
                body=bodies[sid]
                require(body.count(text)==1,name+" 请用能唯一定位本镜动作的短句")
                pos=body.index(text)
                require(pos>=last.get(sid,0),title+" 同镜动作次序或证据重叠有误")
                last[sid]=pos+len(text)
                duration=shots[sid]["seconds"]
            if name in read:
                require(0<number(read[name])<=duration+1e-6,name+" 读清时间超出可用镜长或无效")
                if sid is not None:
                    totals[sid]=totals.get(sid,0)+read[name]
                    require(totals[sid]<=duration+1e-6,sid+" 同镜连续证据的读清时间之和超长")
        pairs=m.get("unbroken",[])
        require(isinstance(pairs,list),title+" 连续范围须列起止证据")
        for pair in pairs:
            require(isinstance(pair,list) and len(pair)==2 and all(x in path for x in pair)
                    and path.index(pair[0])<path.index(pair[1]),title+" 连续范围次序无效")
            seq=path[path.index(pair[0]):path.index(pair[1])+1]
            require(len({(rules[t]["job"],rules[t].get("shot")) for t in seq})==1,
                    title+" 指定不可切开的动作跨了镜头或素材")


def timeline(data,table):
    for title,m in data["moments"].items():
        prev=None
        for name in m["path"]:
            item=table[name]
            a,b=item["at"]
            require(prev is None or a>=prev-1e-6,title+" 先后证据重叠或成片次序颠倒")
            require(b-a+1e-6>=m.get("min_read",{}).get(name,0),name+" 成片留给关键画面的时间不足")
            prev=b
        for left,right in m.get("unbroken",[]):
            path=m["path"]
            seq=path[path.index(left):path.index(right)+1]
            require(len({table[t]["clip"] for t in seq})==1,title+" 成片切断了连续动作")
        stamp=digest([title,m,[(n,table[n]["at"]) for n in m["path"]]])
        for name in m["path"]:
            table[name].setdefault("moment_basis",{})[title]=stamp


def report(data,trace):
    seen={}
    rows=[]
    for title,m in data["moments"].items():
        peak=m["peak"]
        evidence=trace[peak].get("cue") or trace[peak]["keep"]
        path=[dict(id=n,shot=trace[n].get("shot"),cue=trace[n].get("cue") or trace[n]["keep"],
                   at=trace[n].get("at"),min_read=m.get("min_read",{}).get(n)) for n in m["path"]]
        rows.append(dict(title=title,peak=peak,image=evidence,choice=m["choice"],rule=m["rule"],
                         fallback=m["fallback"],path=path,repeat_of=seen.get(evidence),media_verified=False))
        seen.setdefault(evidence,title)
    return rows


def library():
    return json.loads((Path(__file__).resolve().parents[1]/"assets/setpieces.json").read_bytes())


def example(key,plain=False):
    """Compile an offline rehearsal from the same phrases shown on the creative board."""
    card=library()[key]
    text=["【整体设定】",card["setup"],"【逐镜演绎】"]
    clock=0
    shots,beats,goals,marks,uses,reads=[],[],{},{},{},{}
    for i,s in enumerate(card["shots"],1):
        stop=clock+s["seconds"]
        sid=f"S{i}"
        body=s["start"]+s["image"]+s["end"]
        text.append(f"镜{i}｜{clock:g}–{stop:g}秒 "+body)
        shots.append(dict(id=sid,job="scene",lane="当下",scene=card["title"],seconds=s["seconds"],
                          start=s["start"],end=s["end"]))
        beats.append(dict(action=s["seconds"]-.25,hold=.25))
        uses[sid]=dict(clip="take",src=[clock,stop],reason="预排，按回片实测重标")
        name=s["id"]
        goals[name]=dict(job="scene",shot=sid,beat=i,mark=name,cue=s["image"],
                         keep=s["image"],change="可调整景别与节奏，保留动作关系")
        marks[name]=dict(clip="take",track="picture",src=[round(clock+v,5) for v in s["window"]])
        reads[name]=s["read"]
        for part in s.get("protect",[]):
            t=part["id"]
            goals[t]=dict(goals[name],mark=t,cue=part["cue"],keep=part["cue"])
            marks[t]=dict(clip="take",track="picture",src=[round(clock+v,5) for v in part["window"]])
            reads[t]=part["read"]
        clock=stop
    m={k:card[k] for k in ("choice","rule","peak","fallback")}
    sequence=sorted(goals,key=lambda k:marks[k]["src"])
    m.update(path=sequence,min_read=reads)
    if "unbroken" in card:
        m["unbroken"]=card["unbroken"]
    return dict(version=1,brief=card["choice"],moments={card["title"]:m},flow=goals,
                adapters={"demo":dict(driver="agent",kind="video",mode="text",native=True,model="offline",
                                      max_seconds=45,prompt_format="plain" if plain else "standard")},
                jobs={"scene":dict(kind="video",route="demo",seconds=clock,handles=[0,0],native=True,
                                   beats=beats,prompt="\n".join(text))},
                shotmap=dict(world={"当下":{}},shots=shots),inspection=dict(uses=uses,require_uses=True),
                edit=dict(target=clock,size=card["size"],fps=24,music_mode="off",
                          story=sequence.copy(),clips=[dict(id="take",asset="scene",src=[0,clock],
                          lane="当下",events=[[k,*marks[k]["src"]] for k in sequence])],
                          rhythm=dict(marks=marks)))


if __name__=="__main__":
    import argparse,director
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key",nargs="?",choices=list(library()))
    parser.add_argument("--plain",action="store_true")
    parser.add_argument("--plan",action="store_true")
    args=parser.parse_args()
    if args.key:
        plan=example(args.key,args.plain)
        prompt=director.execute("plan",plan=plan)["scene"]["request"]["prompt"]
        print(json.dumps(plan,ensure_ascii=False,indent=2) if args.plan else prompt)
    else:
        for k,c in library().items():
            print(k,c["title"])
