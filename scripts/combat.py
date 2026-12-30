"""Optional rehearsal and final-cut checks over existing ensemble exchanges."""
import argparse
import json
from pathlib import Path
from ensemble import PHASES
from roughcut import require, label, number, span

EPS=1e-6


def title(tag,phase):
    return tag+" · "+phase


def sequence(data,tag,kind):
    phases=PHASES[kind]
    if data["shotmap"]["impacts"][tag]["outcome"]=="redirect":
        return phases[:-1]+("via","result")
    return phases


def events(data):
    book=data["combat"]
    require(isinstance(book,dict) and set(book)=={"initial","chains"},"combat 需要 initial、chains")
    chains=book["chains"]
    require(isinstance(chains,dict) and chains and isinstance(book["initial"],dict),"交锋表或初态无效")
    sm=data.get("shotmap",{})
    require(chains.keys()<=sm.get("impacts",{}).keys(),"交锋缺 shotmap.impacts 落点")
    for shot in sm["shots"]:
        names=set(shot.get("before",{}))|set(shot.get("after",{}))
        require(not names.intersection(book["initial"]),shot["id"]+" 同一状态不可在镜间和攻防重复登记")
    offsets={}
    clock=0
    found=set()
    for shot in sm.get("shots",[]):
        job=shot["job"]
        base=offsets.get(job,0)
        scheduled=list(shot.get("ensemble",{}).get("events",[]))
        for e in list(scheduled):
            if e["type"] not in PHASES or e["id"] not in chains:
                continue
            tag=e["id"]
            impact=sm["impacts"][tag]
            if impact["outcome"]!="redirect" or e["phase"] not in ("meet","result"):
                continue
            if "via_shot" in impact:
                if impact["via_shot"]!=shot["id"]:
                    continue
            elif e["phase"]!="result":
                continue
            if any(x.get("id")==tag and x.get("phase")=="via" for x in scheduled):
                continue
            require(isinstance(chains[tag],dict) and isinstance(chains[tag].get("via"),dict)
                    and "at" in chains[tag]["via"],tag+" 改道缺独立在途时间")
            left,right=span(chains[tag]["via"]["at"])
            require(right<=shot["seconds"]+EPS,tag+" 改道越镜")
            scheduled.append(dict(id=tag,type=e["type"],phase="via",proof=impact["via"],at=[left,right]))
        for e in scheduled:
            if e["type"] not in PHASES or e["id"] not in chains:
                continue
            tag,phase=e["id"],e["phase"]
            rules=chains[tag]
            require(isinstance(rules,dict) and set(rules)==set(sequence(data,tag,e["type"])),tag+" 漏拍或多填攻防阶段")
            rule=rules[phase]
            require(isinstance(rule,dict) and set(rule)-({"at"} if phase=="via" else set())<={"state","beat","mark","min_read","after","clearance","stage"},
                    tag+" 复核项无效")
            found.add(tag)
            a,z=e["at"]
            yield shot,e,rule,[base+a,base+z],[clock+a,clock+z]
        offsets[job]=base+shot["seconds"]
        clock+=shot["seconds"]
    require(found==chains.keys(),"交锋未绑定群戏事件")


def audit(data, table=None, bodies=None):
    from production_plan import digest
    plan=list(events(data))
    state=data["combat"]["initial"].copy()
    require(all(label(k) and label(v) for k,v in state.items()),"交锋初态应为具体物件或动作状态")
    rows=[]
    links={}
    if table is not None:
        stamp=digest([data["combat"],data.get("dimensions"),[(s["id"],e) for s,e,*_ in plan],data["shotmap"]["impacts"]])
    for shot,e,r,src,at in sorted(plan,key=lambda item:item[-1]):
        tag,phase=e["id"],e["phase"]
        key=title(tag,phase)
        sid,job=shot["id"],shot["job"]
        text=e["proof"]
        read=number(r.get("min_read",0))
        require(read>=0,key+" 读清时间不能为负")
        if table is None:
            for field in ("source","occlusion","response","light","cost"):
                if field in e:
                    require(e[field] in text,key+" 本拍依据没有包含 "+field)
            if "clearance" in r:
                pair=r["clearance"]
                book=data.get("dimensions",{}).get("pairs",{})
                require(label(pair) and pair in book,key+" 缺进入路径的尺寸对")
                low=book[pair].get("gap",[None])[0]
                require(low is not None and number(low)>=0,key+" 进入路径需声明非负净余量")
                require(data["design"]["尺度_"+pair] in text,key+" 本拍缺进入路径的尺度依据")
            rules=data.setdefault("flow",{})
            require(isinstance(rules,dict) and key not in rules,key+" 重复复核项")
            item=rules[key]=dict(job=job,shot=sid,mark=r.get("mark",key),cue=text,
                keep=text,change="允许背景细节变化，保留相对位置、承力者和动作结果")
            if "stage" in r:
                item["stage"]=r["stage"]
            if "beat" in r:
                n=r["beat"]
                spans=data["jobs"][job]["spans"]
                require(type(n) is int and 1<=n<=len(spans),key+" 拍号无效")
                a,b=spans[n-1]
                require(abs(a-src[0])<=EPS and abs(b-src[1])<=EPS,key+" 登记窗口与表演拍不符")
                item["beat"]=n
            else:
                item["src"]=src
        else:
            at=table[key]["at"]
            table[key]["combat_basis"]=stamp
        require(at[1]-at[0]+EPS>=read,key+" 动作不够读清")
        links[tag,phase]=(at,text,sid)
        rows.append((at,key,e,r,sid))
    last={}
    last_source={}
    for (a,b),key,e,r,sid in sorted(rows,key=lambda row:row[0]):
        seq=sequence(data,e["id"],e["type"])
        n=seq.index(e["phase"])
        if n:
            require(links[e["id"],seq[n-1]][0][1]<=a+EPS,key+" 接触或后果提前")
        if "after" in r:
            dep=r["after"]
            require(isinstance(dep,list) and len(dep)==3 and all(map(label,dep)) and
                    tuple(dep[:2]) in links,key+" 缺前招依据")
            when,prior,old=links[tuple(dep[:2])]
            require(when[1]<=a+EPS,key+" 前招尚未落定")
            require(dep[2] in prior and dep[2] in e["proof"],key+" 失去接招线索")
            if bodies is not None and old==sid:
                require(bodies[sid].index(prior)+len(prior)<=bodies[sid].index(e["proof"]),key+" 正文倒置前因")
        changes=r.get("state",{})
        require(isinstance(changes,dict),key+" 状态须按名称记录")
        for thing,change in changes.items():
            require(thing in state and isinstance(change,list) and len(change)==3 and
                    all(map(label,change)),key+" 缺初态或变化依据 "+str(thing))
            before,after,evidence=change
            require(evidence in e["proof"],key+" 状态变化未落在本拍 "+thing)
            require(last.get(thing,0)<=a+EPS,key+" 重叠占用 "+thing)
            require(state[thing]==before,key+" 未承接 "+thing+"，上一状态为 "+state[thing])
            if bodies is not None:
                pos=bodies[sid].index(e["proof"])
                require(pos>=last_source.get((thing,sid),0),key+" 正文中的状态交接倒置 "+thing)
                last_source[thing,sid]=pos+len(e["proof"])
            state[thing]=after
            last[thing]=b
    return state


def checkpoints(data,trace):
    """Rehearsal questions, not judgments inferred from pixels."""
    questions={"hit":"接触的是哪一处，短碰后何时分离，持续压制由谁维持",
               "block":"承力面和身体能否区分，支点在哪里，何时卸力",
               "dodge":"预期接点是否确实空出，冲势最后停在哪里",
               "redirect":"同一物体如何改道，何处露出新路径，最后由谁承受",
               "cancel":"双方前缘是否耗尽，已发出的余波是否仍在"}
    rows=[]
    for s,e,r,src,at in sorted(events(data),key=lambda x:x[-1]):
        if e["phase"]!="meet":
            continue
        tag=e["id"]
        rule=data["shotmap"]["impacts"][tag]
        proof=[]
        for step in sequence(data,tag,e["type"]):
            k=title(tag,step)
            v=trace[k]
            point=dict(goal=k,shot=v["shot"],job=v["job"],proof=v["cue"])
            if "at" in v:
                point["planned_cut"]=v["at"]
            if "src" in v:
                point["planned_source"]=v["src"]
            proof.append(point)
        rows.append(dict(id=tag,by=e["by"],to=e["to"],receiver=rule["receiver"],
                         outcome=e["outcome"],question=questions[e["outcome"]],points=proof))
    return rows


def library():
    return json.loads((Path(__file__).resolve().parents[1]/"assets/combat.json").read_text(encoding="utf8"))


def example(key,plain=False,joined=False):
    story=library()[key]
    jobs,shots,impacts,chains,clips,marks,uses={},{},{},{},[],{},{}
    total=0
    for i,rd in enumerate(story["rounds"],1):
        sid,job,clip="S"+str(i),"take"+str(i),"clip"+str(i)
        by,to,tag=rd["by"],rd["to"],rd["id"]
        phases=rd["phases"]
        kind="duel" if len(phases)==3 else "spell"
        chains[tag]={}
        beats=[]
        items=[]
        parts=[]
        clock=0
        for stage in phases:
            duration=stage["seconds"]
            phase=stage["phase"]
            if phase=="result" and "via" in rd:
                parts.append(rd["via"])
                via=[clock,clock+1]
                chains[tag]["via"]=dict(at=via,min_read=.6,beat=len(beats)+1)
                beats.append(dict(action=.85,hold=.15))
                marks[title(tag,"via")]=dict(clip=clip,track="picture",src=via)
                clock+=1
            parts.append(stage["proof"])
            at=[clock,clock+duration]
            evt={k:v for k,v in stage.items() if k not in {"rule","seconds"}}
            evt.update(type=kind,by=by,to=to,id=tag,at=at,props=rd["props"])
            if phase=="meet":
                evt["outcome"]=rd["outcome"]
            items.append(evt)
            chains[tag][phase]=dict(stage["rule"],beat=len(beats)+1)
            beats.append(dict(action=duration-.25,hold=.25))
            marks[title(tag,phase)]=dict(clip=clip,track="picture",src=at)
            clock+=duration
        body="".join(parts)
        prompt=f"【整体设定】\n{rd['setup']}\n【逐镜演绎】\n镜1｜0–{clock}秒 "+body
        jobs[job]=dict(kind="video",route="demo",native=True,seconds=clock,handles=[0,0],beats=beats,prompt=prompt)
        impacts[tag]={k:rd[k] for k in ("outcome","receiver","via") if k in rd}
        business={actor:next(p for p in parts if actor in p) for actor in (by,to)}
        visible=sorted({by,to,rd["receiver"],*rd["props"]}-{"空处","消散"})
        shots[sid]=dict(id=sid,job=job,lane="主线",scene=story["name"],seconds=clock,start=body[:6],
                        end=body[-6:],visible=visible,ensemble=dict(business=business,events=items))
        uses[sid]=dict(clip=clip,src=[0,clock],reason="动作预排，实拍后复核")
        clips.append(dict(id=clip,asset=job,src=[0,clock],lane="主线",events=[[tag,0,clock]]))
        total+=clock
    if joined:
        # One request with real cuts. Never present a switch in angle as a continuous take.
        clock=0
        allbeats=[]
        blocks=[]
        story_events=[]
        for i,shot in enumerate(shots.values(),1):
            sid,job=shot["id"],shot["job"]
            clip=uses[sid]["clip"]
            stop=clock+shot["seconds"]
            data=jobs[job]
            setup,body=data["prompt"].split("【逐镜演绎】")
            setup=story["rounds"][i-1].get("joined_setup", setup.split("【整体设定】")[1].strip())
            body=body.split("秒 ",1)[1]
            blocks.append(f"镜{i}｜{clock:g}–{stop:g}秒 "+setup+body)
            shot["job"]="joined"
            uses[sid].update(clip="whole",src=[clock,stop])
            tag=shot["ensemble"]["events"][0]["id"]
            story_events.append([tag,clock,stop])
            for r in chains[tag].values():
                r["beat"]+=len(allbeats)
            allbeats.extend(data["beats"])
            for m in marks.values():
                if m["clip"]==clip:
                    m.update(clip="whole",src=[v+clock for v in m["src"]])
            clock=stop
        jobs={"joined":dict(kind="video",route="demo",native=True,seconds=total,handles=[0,0],
                            beats=allbeats,prompt="【逐镜演绎】\n"+"\n".join(blocks))}
        clips=[dict(id="whole",asset="joined",src=[0,total],lane="主线",events=story_events)]
    return dict(version=1,brief=story["goal"],jobs=jobs,
        adapters={"demo":dict(driver="agent",kind="video",mode="text",native=True,model="offline",
                              max_seconds=45,prompt_format="plain" if plain else "standard")},
        shotmap=dict(world={"主线":{}},shots=list(shots.values()),impacts=impacts),
        combat=dict(initial=story["initial"],chains=chains),
        edit=dict(target=total,size=[1280,720],fps=24,music_mode="off",story=list(chains),
                  clips=clips,rhythm=dict(marks=marks)),inspection=dict(uses=uses,require_uses=True))


def main():
    import director
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key",nargs="?",choices=list(library()))
    parser.add_argument("--plain",action="store_true")
    parser.add_argument("--plan",action="store_true")
    parser.add_argument("--join",action="store_true",help="single request with multiple shots")
    args=parser.parse_args()
    if not args.key:
        for k,s in library().items():
            print(k,s["name"])
        return
    plan=example(args.key,args.plain,args.join)
    payload=director.execute("plan",plan=plan)
    if args.plan:
        print(json.dumps(plan,ensure_ascii=False,indent=2))
    else:
        print("\n\n".join(payload[k]["request"]["prompt"] for k in plan["jobs"]))


if __name__=="__main__":
    main()
