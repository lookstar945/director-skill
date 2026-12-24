"""Optional scale blocking and causal timing checks on resolved shotmap data."""
import argparse
from pathlib import Path
import json
from roughcut import require, number, label

# These profiles describe selected events, not a taxonomy of creatures.
PHASES={
    "contact":("load","touch","response","settle"),
    "pass":("approach","cross","wake","settle"),
    "change":("trigger","grow","limit","settle"),
    "fall":("break","drop","impact","settle"),
}


def evidence(body, phrase, name):
    require(label(phrase) and phrase in body,name+" 缺本镜原文 "+str(phrase))


def traces(shots,bodies):
    """Carry every visible scar until its own state is changed."""
    seen_damage={}
    for s in shots:
        sid,lane=s["id"],s["lane"]
        body=bodies[sid]
        visible=set(s.get("visible",[]))
        for (line,target,state),(value,trace) in seen_damage.items():
            if line==lane and target in visible:
                require(s.get("before",{}).get(state)==value,sid+" 缺破坏后的起始状态 "+target)
                evidence(body,trace,sid+" 破坏痕迹未继承")
        for state,value in s.get("after",{}).items():
            for token,(v,_) in list(seen_damage.items()):
                if token[0]==lane and state==token[2] and value!=v:
                    require(s.get("before",{}).get(state)==v,sid+" 破坏状态改变缺前态")
                    del seen_damage[token]
        for target,d in s.get("damage",{}).items():
            state=d["state"]
            require(label(state),sid+" 缺破坏状态名")
            before=s.get("before",{}).get(state)
            after=s.get("after",{}).get(state)
            require(target in visible and label(before) and label(after) and before!=after,
                    sid+" 破坏缺可见对象或独立前后状态")
            evidence(body,d["trace"],sid+" 破坏结果")
            seen_damage[lane,target,state]=(after,d["trace"])


def validate(data,spec,bodies):
    rules=spec.get("scale",{})
    subjects=rules.get("subjects")
    require(isinstance(subjects,dict) and subjects,"scale 缺尺度主体")
    frames={}
    used=set()
    elapsed={}
    for i,s in enumerate(spec["shots"]):
        sid,key,lane=s["id"],s["job"],s["lane"]
        job=data["jobs"][key]
        start=elapsed.get(key,0)
        elapsed[key]=start+s["seconds"]
        frames[sid]=(i,s,start,job)
        body=bodies[sid]
        visible=set(s.get("visible",[]))
        entries=s.get("scale",{})
        require(isinstance(entries,dict) and entries.keys()==visible.intersection(subjects),
                sid+" 尺度记录与可见主体不符")
        for who,item in entries.items():
            used.add(who)
            rule=subjects[who]
            why=sid+" "+who
            marks=rule["marks"]
            require(isinstance(marks,list) and marks and item["mark"] in marks,why+" 识别特征偏移")
            evidence(body,item["mark"],why)
            evidence(body,item["proof"],why)
            require(item["view"] in ("full","part"),why+" 需说明全貌或局部")
            if "form" in rule:
                require(s.get("before",{}).get(rule["form"])==item.get("form") and label(item.get("form")),
                        why+" 形态未承接")
            if "fit" in item:
                f=item["fit"]
                require(item["view"]=="full" and f.get("comparable") is True and
                        f["ref"] in visible and f["ref"]!=who and f["ref"] in item["proof"],
                        why+" 局部、跨深度或缺参照不可算比例")
                basis=rule["ratios"][f["basis"]]
                require(basis["ref"]==f["ref"] and basis["axis"] in ("x","y") and
                        item.get("form")==basis.get("form") and label(basis["measure"]),
                        why+" 尺寸口径或形态不一致")
                ref=number(f["ref_fraction"])
                ratio=number(basis["ratio"])
                room=number(f.get("room",1))
                require(0<ratio and 0<ref<=room<=1 and ref*ratio<=room+1e-6,why+" 同框占幅超限")
    traces(spec['shots'],bodies)
    require(used==subjects.keys(),"尺度主体未出场 "+str(sorted(subjects.keys()-used)))
    for name,event in rules.get("events",{}).items():
        mode=event["mode"]
        require(mode in PHASES and event["by"] in subjects,name+" 未知事件或主体")
        injury_phase={"contact":"response","fall":"impact","pass":"wake"}.get(mode)
        if event.get("damage"):
            require(injury_phase and label(event.get("to")) and event["to"]!=event["by"],
                    name+" 破坏缺独立受体或传播方式")
        steps=event["steps"]
        require([v["phase"] for v in steps]==list(PHASES[mode]),name+" 动作阶段缺失或错序")
        previous=(-1,-1)
        where=None
        proofset=set()
        previous_end=0
        for step in steps:
            sid=step["shot"]
            require(sid in frames,name+" 未知镜头 "+sid)
            i,s,start,job=frames[sid]
            place=(s["lane"],s["scene"])
            why=name+" "+sid+" "+step["phase"]
            require(where is None or where==place,why+" 跨场或跨时空")
            where=place
            at=number(step["at"])
            require(0<=at<s["seconds"] and (i,at)>previous and
                    start+at>=job["handles"][0]-1e-6 and start+at<job["seconds"]-job["handles"][1],
                    why+" 阶段逆序、越界或侵入剪余")
            if i!=previous[0]:
                previous_end=0
            previous=(i,at)
            evidence(bodies[sid],step["proof"],why)
            require((sid,step["proof"]) not in proofset,why+" 重复使用同一动作证据")
            offset=bodies[sid].find(step["proof"],previous_end)
            require(offset>=0,why+" 正文动作顺序与排演冲突")
            previous_end=offset+len(step["proof"])
            proofset.add((sid,step["proof"]))
            if step==steps[0]:
                require(event["by"] in s.get("visible",[]),why+" 发起主体未出现")
            if step["phase"] in ("touch","impact","response"):
                require(event["to"] in s.get("visible",[]),why+" 受体未出现")
            if step["phase"]=="touch":
                require(event["by"] in s.get("visible",[]) and event["by"]!=event["to"],
                        why+" 接触双方不足")
            if event.get("damage") and step["phase"]==injury_phase:
                record=s.get("damage",{}).get(event["to"])
                require(record and event["to"] in s.get("visible",[]),why+" 未登记破坏结果")
                require(bodies[sid].find(record["trace"],offset)>=0,why+" 痕迹早于作用")
            if "sound" in step:
                evidence(bodies[sid],step["sound"],why+" 声音")


if __name__=="__main__":
    import director
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    args=p.parse_args()
    try:
        raw=director.read(args.file)
        plan=raw.get("plan",raw)
        director.execute("plan",plan=plan)
        rules=plan.get("shotmap",{}).get("scale",{})
        links=plan.get("shotmap",{}).get("scale_links",{})
        require(rules.get("subjects") or links,"未登记尺度主体")
        if links:
            print(json.dumps(dict(links=list(links),subjects=list(rules.get("subjects",{})),events=list(rules.get("events",{})),submitted=False),ensure_ascii=False))
            raise SystemExit(0)
        print(json.dumps(dict(subjects=list(rules["subjects"]),events=list(rules.get("events",{})),
                              submitted=False),ensure_ascii=False))
    except (KeyError,ValueError,TypeError,OSError) as exc:
        p.error(str(exc))
