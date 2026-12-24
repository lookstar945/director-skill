"""Optional shotmap rehearsal checks. No provider fields, inference or media access."""
import re
from collections import defaultdict
from roughcut import require, label, number, span

EPS=1e-6
PHASES={"duel":("ready","meet","result"),"spell":("cast","travel","meet","result")}


def validate(data,shots,bodies):
    """Read resolved shot order. Windows are shot-local and exclude job handles."""
    offsets=defaultdict(float)
    lines={}
    called=set()
    answers=set()
    exchanges={}
    chains=defaultdict(list)
    required=set()
    for i,s in enumerate(shots):
        sid,key=s["id"],s["job"]
        job=data["jobs"][key]
        base=offsets[key]
        offsets[key]+=s["seconds"]
        if "ensemble" not in s:
            continue
        stage=s["ensemble"]
        body=bodies[sid]
        space=(s["lane"],s["scene"])
        visible=set(s.get("visible",[]))
        roles=stage["business"]
        require(roles and set(roles)<=visible,sid+" 在场表演与画面名单不符")
        full=stage.get("full_cast",False)
        require(type(full) is bool,sid+" full_cast 须为布尔值")
        if full:
            require(set(roles)==visible,sid+" 缺画内人物表演 "+str(sorted(visible-set(roles))))
            required.update((key,j) for j,v in enumerate(job["beats"],1) if v.get("line"))
        for who,act in roles.items():
            require(label(who) and label(act) and who in body and act in body,sid+" 角色行动未落镜 "+who)
        require(stage["events"],sid+" 调度事件为空")
        busy=defaultdict(list)
        props=defaultdict(list)
        previous_line=-1
        registered=[]
        for event in stage["events"]:
            require(isinstance(event,dict),sid+" 事件需对象")
            kind=event["type"]
            a,z=span(event["at"])
            by,to=event["by"],event["to"]
            why=sid+" "+str(by)+"→"+str(to)+" "
            require(label(by) and label(to) and by!=to,why+" 双方身份无效")
            require(z<=s["seconds"]+EPS and base+a+EPS>=job["handles"][0] and
                    base+z<=job["seconds"]-job["handles"][1]+EPS,why+" 动作越镜或占用剪余")
            def evidence(field):
                v=event.get(field)
                require(label(v) and v in body,why+field+" 缺本镜正文依据")
                return v
            proof=evidence("proof")
            use=event.get("use",{})
            require(isinstance(use,dict) and set(use)<=roles.keys(),why+" 占用者未入画")
            for actor,parts in use.items():
                require(isinstance(parts,list) and parts and all(map(label,parts)),why+" 占用项无效")
                for part in parts:
                    slots=busy[actor,part]
                    require(all(z<=l+EPS or a>=r-EPS for l,r in slots),why+actor+part+" 同时被占用")
                    slots.append((a,z))
            shared=event.get("props",[])
            require(isinstance(shared,list) and all(map(label,shared)),why+" 独占道具须为名称列表")
            for item in shared:
                require(item in body,why+" 独占道具未入正文 "+item)
                require(all(z<=l+EPS or a>=r-EPS for l,r in props[item]),why+" 同一道具同时被占用 "+item)
                props[item].append((a,z))
            if kind=="line":
                n=event["beat"]
                require(type(n) is int and 1<=n<=len(job["beats"]) and (key,n) not in called,
                        why+" 发声拍无效或重复")
                b=job["beats"][n-1]
                lo,hi=job["spans"][n-1]
                who=b.get("speaker")
                require(who in data.get("voices",{}) and data["voices"][who].get("actor",who)==by
                        and b.get("line") and b["line"] in proof and proof.startswith(by),why+" 台词与发声人不符")
                if full:
                    quotes=re.findall(r'“([^”\n]+)”',proof)
                    require(quotes==[b["line"]],why+" 证据需独立绑定一条原句")
                    registered.append(b["line"])
                require(body.find(proof)>previous_line and body.count(proof)==1,why+" 逐句证据重复或顺序不符")
                previous_line=body.find(proof)+(len(proof)-1 if full else 0)
                mouth=event["mouth"]
                require(mouth in (by,"画外") and b.get("mouth",mouth)==mouth and
                        (mouth in roles or (mouth=="画外" and "画外" in proof)),why+" 可见口型或画外标记不符")
                require(lo<=base+a+EPS and base+z<=hi+EPS and abs(z-a-b["speech"])<EPS,
                        why+" 发声时间与排演拍不符")
                tag=event["id"]
                require(label(tag) and tag not in lines,why+" 发声编号重复")
                lines[tag]=(i,a,z,space,by,to,b["line"])
                called.add((key,n))
                required.update((key,j) for j,v in enumerate(job["beats"],1) if v.get("line"))
                if "unanswered" in event:
                    evidence("unanswered")
                    answers.add(tag)
            elif kind=="listen":
                tag=event["line"]
                require(tag in lines,why+" 反应缺发话")
                idx,left,right,where,speaker,listener,text=lines[tag]
                require(where==space and to==speaker and by in roles and proof.startswith(by),why+" 听者或时空不符")
                if by==listener:
                    answers.add(tag)
                else:
                    evidence("overhear")
                heard=number(event.get("heard",right-left))
                require(0<heard<=right-left+EPS and (idx<i or a+EPS>=left+heard),why+" 听者提前反应")
                if heard<right-left-EPS:
                    require(label(event.get("word")) and event["word"] in text,why+" 缺触发词")
            else:
                require(kind in PHASES and by in roles and to in roles and use and
                        set(use)<={by,to},why+" 交锋人物或占用不符")
                tag=event["id"]
                require(label(tag),why+" 缺交锋编号")
                identity=(kind,space,by,to)
                previous,step,last=exchanges.get(tag,(identity,0,(-1,0)))
                require(previous==identity,why+" 交锋中途换人、换场或换线")
                phases=PHASES[kind]
                require(step<len(phases) and event["phase"]==phases[step],why+" 攻防次序错误 "+tag)
                require((i,a+EPS)>=last,why+" 后果提前或前段未完")
                if step==0:
                    require(by in use,why+" 发起人缺占用")
                if event["phase"]=="meet":
                    require(event["outcome"] in ("hit","block","dodge","redirect","cancel"),
                            why+" 接触结果不明")
                    require(evidence("response")!=proof and to in use,why+" 缺对方独立反馈")
                if kind=="spell":
                    if step==0:
                        evidence("source")
                    elif step==1:
                        evidence("occlusion")
                    elif step==2:
                        evidence("light")
                    else:
                        evidence("cost")
                exchanges[tag]=(identity,step+1,(i,z))
                chains[tag].append((i,event))
        if full:
            require(re.findall(r'“([^”\n]+)”',body)==registered,
                    sid+" 逐镜原句与现场登记不符，核额外引号或漏句")
    require(called==required,"同一任务漏登记现场对白 "+str(sorted(required-called)))
    require(lines.keys()<=answers,"缺指定听者反应 "+str(sorted(lines.keys()-answers)))
    for tag,(identity,step,_) in exchanges.items():
        require(step==len(PHASES[identity[0]]),tag+" 攻防或余波未闭合")

    if "impacts" in data["shotmap"]:
        import strikecheck
        strikecheck.validate(data["shotmap"]["impacts"],chains,shots,bodies)


if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    import director
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    args=parser.parse_args()
    try:
        data=director.read(args.plan)
        plan=data.get("plan",data)
        director.execute("plan",plan=plan)
        selected=[s["id"] for s in plan.get("shotmap",{}).get("shots",[]) if "ensemble" in s]
        require(selected,"未登记群戏镜头")
        print(json.dumps(dict(checked=selected,submitted=False),ensure_ascii=False))
    except (ValueError,TypeError,KeyError,OSError) as exc:
        parser.error(str(exc))
