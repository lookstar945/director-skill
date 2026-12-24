"""Offline evidence and decision helpers for cinematic-director."""
from pathlib import Path
import json
import math
import argparse


def check(test,why):
    if not test:
        raise ValueError(why)


def index(rows):
    table={r["id"]:r for r in rows}
    check(table and len(table)==len(rows) and all(table),"编号为空或重复")
    return table


def art(d):
    assets=index(d["assets"])
    index(d["uses"])
    issues=[]
    for u in d["uses"]:
        a=assets[u["asset"]]
        check(isinstance(u.get("need"),dict) and u["need"],"未说明所需特征")
        views=index(a["views"])
        check(type(u.get("isolated",False)) is bool and type(u.get("single",False)) is bool,
              "隔离与单帧要求须为布尔值")
        names=u.get("views",list(views))
        check(isinstance(names,list) and names and all(isinstance(n,str) and n in views for n in names)
              and len(names)==len(set(names)),"视图为空、重复或不存在")
        if set(names)!=set(views) and not u.get("isolated"):
            issues.append(u["id"]+" 未隔离其他视图")
        if u.get("single") and (len(names)!=1 or views[names[0]].get("single") is not True):
            issues.append(u["id"]+" 拼版不能作为单帧")
        proof=u.get("proof","combined")
        check(proof in ("combined","together","each"),"证据范围应为 combined、together 或 each")
        matches=[n for n in names if all(views[n]["seen"].get(k)==v for k,v in u["need"].items())]
        if proof=="together" and not matches:
            issues.append(u["id"]+" 无单个视图同时证明全部特征")
        if proof=="each" and len(matches)!=len(names):
            issues.append(u["id"]+" 缺逐面依据 "+str([n for n in names if n not in matches]))
        for key,ref in u["need"].items():
            seen={views[n]["seen"][key] for n in names if key in views[n]["seen"]}
            if seen!={ref} or ref in ("未知","待核","",None):
                issues.append(u["id"]+" / "+key+" 缺证据或不一致")
    return issues

def span(pair):
    a,b=pair
    check(0<=a<b and math.isfinite(b),"区间无效")
    return a,b


def story(d):
    """Read simultaneous business within a beat, separate playback from story time."""
    beats=index(d["beats"])
    lanes={k:dict(v) for k,v in d["lanes"].items()}
    def knowledge(mapping):
        check(isinstance(mapping,dict) and all(isinstance(actor,str) and actor.strip()
              and isinstance(facts,list) and all(isinstance(f,str) and f.strip() for f in facts)
              for actor,facts in mapping.items()),"知情项按人物列出事实列表")
        return mapping
    known={k:set(v) for k,v in knowledge(d.get("known",{})).items()}
    notes=[]
    last=0
    for key,b in beats.items():
        a,z=span(b["at"])
        check(a>=last,"按放映顺序写不重叠的拍，同拍动作并行")
        last=z
        state=lanes[b["lane"]]
        def issue(s):
            notes.append(key+" / "+s)
        for name,val in b.get("before",{}).items():
            if name not in state or state[name]!=val:
                issue(name+" 未承接")
        # Check before this beat, so a new fact can legitimately land at its end.
        for actor,facts in knowledge(b.get("unaware",{})).items():
            for fact in facts:
                if fact in known.get(actor,set()):
                    issue(actor+" 已提前知道 "+fact)
        for actor,facts in knowledge(b.get("requires",{})).items():
            for fact in facts:
                if fact not in known.get(actor,set()):
                    issue(actor+" 尚未知 "+fact)
        for actor in set(b.get("business",{}))-set(b.get("visible",[])):
            issue(actor+" 画内行动与出场名单不符")
        for actor in b.get("visible",[]):
            action=b.get("business",{}).get(actor)
            if not isinstance(action,str) or not action.strip():
                issue(actor+" 未交代行动")
            if actor in b.get("absent",[]):
                issue(actor+" 不应在场")
        if not b.get("change") and not b.get("hold"):
            issue("缺少信息变化或留白意图")
        if z-a+1e-6 < b.get("minimum",0):
            issue("侵占表演时间")
        for actor,facts in knowledge(b.get("learn",{})).items():
            known.setdefault(actor,set()).update(facts)
        state.update(b.get("after",{}))
    for promise,payoff in d.get("links",[]):
        if promise not in beats or payoff not in beats or beats[promise]["at"][1]>beats[payoff]["at"][0]:
            notes.append(promise+" → "+payoff+" 前因或回收缺失")
    return notes

def plan(d):
    """Compare complete segmentation alternatives with explicit risk and account constraints."""
    from workshop import seconds
    from production_plan import check_boundaries, fit
    from functools import lru_cache
    from decimal import Decimal
    names=list(d["wallets"])
    routes=index(d["routes"])
    beats=d["beats"]
    index(beats)
    check_boundaries(beats)
    check(len(beats)<250,"按场次规划")
    balances=tuple(seconds(w["balance"])-seconds(w["held"])-seconds(w["reserve"]) for w in d["wallets"].values())
    check(names and min(balances)>=0,"预算或在途异常")
    for row in beats:
        for field in ("needs","refs","risk"):
            check(isinstance(row.get(field,[]),list),"使用标签列表")
    for cap in routes.values():
        check(isinstance(cap["verified"],list) and isinstance(cap["tested"],list),"能力与实测风险须用列表")
        for field in ("images","min_images","total"):
            check(type(cap.get(field,0)) is int and cap.get(field,0)>=0,"附件容量无效")
        check(cap.get("min_images",0)<=min(cap["images"],cap.get("total",cap["images"])),
              "图片下限超过可用槽位")
    possible=[]
    for i in range(len(beats)):
        choices=[]
        for key,cap in routes.items():
            account=names.index(cap["wallet"])
            clock=sum((seconds(v) for v in cap["handles"]),Decimal(0))
            check(len(cap["handles"])==2,"剪余需两项")
            refs=set()
            risks=set()
            for j in range(i,len(beats)):
                b=beats[j]
                if d.get("one_beat_per_shot") is True:
                    limit=cap.get("max_shots",1)
                    check(type(limit) is int and limit>0,"合生镜数无效")
                    if j-i>=limit:
                        break
                if j>i and b.get("split_before"):
                    break
                refs.update(b.get("refs",[]))
                risks.update(b.get("risk",[]))
                if (len(refs)>min(cap["images"],cap.get("total",cap["images"])) or not set(b.get("needs",[]))<=set(cap["verified"])
                    or any(set(pair)<=risks for pair in cap.get("avoid",[]))):
                    break
                check(seconds(b["duration"])>0,"净时间无效")
                clock+=seconds(b["duration"])
                t=fit(float(clock),cap)
                if t is None:
                    break
                if b.get("lock_next") or len(refs)<cap.get("min_images",0):
                    continue
                cost=seconds(cap["per_job"])+seconds(cap["per_second"])*seconds(t)
                check(cost>0,"报价待核")
                hazard=len(risks-set(cap["tested"]))+len(risks)*(len(risks)-1)//2
                choices.append((account,j+1,hazard,cost,key,t,sorted(refs)))
        possible.append(choices)

    @lru_cache(None)
    def dp(i,money):
        if i==len(beats):
            return (0,Decimal(0),0),[]
        check(dp.cache_info().misses<80000,"按场次分组后再算")
        best=None
        for k,n,h,c,key,t,refs in possible[i]:
            if money[k]<c:
                continue
            rest=list(money)
            rest[k]-=c
            nxt=dp(n,tuple(rest))
            if nxt is None:
                continue
            (r,price,count),rows=nxt
            score=(r+h,price+c,count+1)
            if best is None or score<best[0]:
                row=dict(route=key,beats=[v["id"] for v in beats[i:n]],seconds=t,cost=str(c),images=refs,risk=h)
                best=score,[row]+rows
        return best
    best=dp(0,balances)
    check(best is not None,"无完整解，请核对动作绑定、报价、参考槽、时长与在途")
    (r,c,_),rows=best
    return dict(risk=r,cost=str(c),jobs=rows)


def preview(row,schema,prompt):
    """Field-shape fixtures only, no provider or upload calls."""
    check(prompt.strip() and not row["images"],"此例只核无附件文本字段")
    t=row["seconds"]
    check(int(t)==t and t>0,"需要整秒")
    if schema=="seconds":
        check(t in (4,8,12),"不符合本次固定测试档")
        return dict(prompt=prompt,seconds=str(int(t)))
    check(schema=="config","未知格式")
    return dict(prompt=prompt,config=dict(duration_seconds=int(t)))

def select(d):
    """Compose a hard-cut candidate sequence for roughcut, never mark a shot approved."""
    from functools import lru_cache
    fps=d["fps"]
    check(type(fps)==int and 0<fps<=120,"帧率异常")
    limit=int(d["limit"]*fps+1e-6)
    required=d["order"]
    check(required and len(set(required))==len(required),"需唯一的有序事件")
    stages=d["stages"]
    index(stages)
    check(len(stages)<120,"请按场次选镜")
    score=d["weights"]
    timed="gap_frames" in d
    limits=d.get("gap_frames",[])
    if "read_frames" in d:
        check(timed and isinstance(d["read_frames"],dict) and all(k in required and type(v)==int and v>0
              for k,v in d["read_frames"].items()),"读清时间需要事件标记与正整数帧")
    check(isinstance(limits,list),"gap_frames 须为列表")
    deadlines=d.get("event_frames",{})
    check(isinstance(deadlines,dict) and (not deadlines or timed),"事件时限须有 marks 和 gap_frames")
    for k,pair in deadlines.items():
        check(k in required and isinstance(pair,list) and len(pair)==2
              and all(type(v)==int for v in pair) and 0<=pair[0]<=pair[1],"事件最早和最晚出现帧无效")
    pairs=set()
    for prev,nxt,lo,hi in limits:
        check(prev in required and nxt in required and required.index(prev)<required.index(nxt)
              and (prev,nxt) not in pairs,"节奏关系须沿放映顺序且不重复")
        check(type(lo)==int and (hi is None or type(hi)==int and hi>=lo),"间隔请用整数帧")
        pairs.add((prev,nxt))
    # Carry only unfinished timing constraints through the search.
    def extend(option,offset,pending):
        if not timed:
            return ()
        starts=dict(pending)
        for name in option.get("events",[]):
            _,a,b=option["marks"][name]
            if name in deadlines:
                lo,hi=deadlines[name]
                if not lo<=a+offset<=hi:
                    return None
            if starts.get(-1,0)>a+offset:
                return None
            starts[-1]=a+offset
            for n,(prev,nxt,lo,hi) in enumerate(limits):
                if name==prev:
                    starts[n]=b+offset
                if name==nxt:
                    gap=a+offset-starts.pop(n)
                    if gap<lo or (hi is not None and gap>hi):
                        return None
        return tuple(sorted(starts.items()))
    ids=set()
    options=[]
    for stage in stages:
        valid=[]
        for o in stage["choices"]:
            check(o["id"] not in ids,"重复候选")
            ids.add(o["id"])
            a,b=span(o["frames"])
            check(type(a)==type(b)==int,"使用整数帧")
            if any(max(a,l)<min(b,h) for l,h in map(span,o.get("exclude",[]))):
                continue
            if o.get("reject"):
                continue
            if timed:
                marks=o.get("marks",{})
                check(isinstance(marks,dict) and set(marks)==set(o.get("events",[])),o["id"]+" 事件标记不全")
                for kind,x,y in marks.values():
                    check(kind in ("native","picture") and type(x)==type(y)==int and 0<=x<y,"源事件须标轨道及整帧范围")
                if any(y-x<d.get("read_frames",{}).get(k,0) for k,(_,x,y) in marks.items()):
                    continue
                if any(not a<=x<y<=b for _,x,y in marks.values()):
                    continue
            else:
                check("marks" not in o,"有 marks 时须在顶层声明 gap_frames")
            if any(not a<=l<h<=b for l,h in o.get("keep",[])):
                continue
            valid.append(o)
        if stage.get("optional"):
            valid.append(None)
        options.append(valid)

    # Keep predecessor identity only for a declared join graph.
    if any("look" in o for seq in options for o in seq if o):
        check("joins" in d and all(isinstance(o.get("look"),str) and o["look"].strip()
              for seq in options for o in seq if o),"风格继承需逐段标注 look 并给 joins")
    joins={}
    blocked=set()
    candidates={o["id"]:o for seq in options for o in seq if o}
    for item in d.get("joins",[]):
        pair=(item["left"],item["right"])
        check(set(pair)<=ids and pair[0]!=pair[1] and pair not in joins and pair not in blocked,"接缝引用错误或重复")
        shift=item.get("shift_frames",0)
        check(type(shift)==int,"声桥须对齐帧")
        if shift and not item.get("reject") and all(k in candidates for k in pair):
            l,r=(candidates[k] for k in pair)
            a,b=l["frames"]
            c,e=r["frames"]
            # Require verified extra audio outside the picture selection.
            donor=l if shift>0 else r
            check("sound_frames" in donor,"延伸声桥缺实测声轨余量")
            low,high=span(donor["sound_frames"])
            check(type(low)==type(high)==int,"声轨余量须整帧")
            extension=(b,b+shift) if shift>0 else (c+shift,c)
            unsafe=any(max(extension[0],x)<min(extension[1],y)
                       for x,y in map(span,donor.get("exclude",[])))
            if (unsafe or l["file"]==r["file"] or shift<=a-b or shift>=e-c or
                    not (low<=a<b+shift<=high if shift>0 else low<=c+shift<e<=high)
                    or any(y>b+shift for t,x,y in l.get("marks",{}).values() if t=="native")
                    or any(x<c+shift for t,x,y in r.get("marks",{}).values() if t=="native")):
                if item.get("fallback_cut") is True:
                    joins[pair]=dict(item,shift_frames=0,repaired=True,why="声桥不可用，按预设退回直切并复听")
                else:
                    blocked.add(pair)
                continue
        joins[pair]=item
    @lru_cache(None)
    def best(i,remaining,n,state,ends,pending=(),last=None,incoming=0):
        check(best.cache_info().misses<80000,"按场次缩小候选")
        if i==len(options):
            return (0,[]) if n==len(required) else None
        winner=None
        for o in options[i]:
            if o is None:
                result=best(i+1,remaining,n,state,ends,pending,last,incoming)
            else:
                a,b=o["frames"]
                join=joins.get((last,o["id"]))
                if last is not None and (not join or join.get("reject")):
                    continue
                shift=join.get("shift_frames",0) if join else 0
                if last:
                    x,y=candidates[last]["frames"]
                    if max(0,incoming)+max(0,-shift)>=y-x:
                        continue
                if last and "look" in candidates[last] and "look" in o:
                    if candidates[last]["look"]!=o["look"] and not (isinstance(join.get("look_change"),str)
                            and join["look_change"].strip()):
                        continue
                prior=dict(ends)
                if last and shift>0:
                    prev=candidates[last]
                    prevsrc=prev.get("source",prev["file"])
                    prior[prevsrc]=max(prior[prevsrc],prev["frames"][1]+shift)
                if b-a>remaining or prior.get(o.get("source",o["file"]),0)>min(a,a+shift):
                    continue
                facts=dict(state)
                if any(k not in facts or facts[k]!=v for k,v in o.get("before",{}).items()):
                    continue
                facts.update(o.get("after",{}))
                events=o.get("events",[])
                if required[n:n+len(events)]!=events:
                    continue
                prior[o.get("source",o["file"])]=b
                carry=extend(o,limit-remaining-a,pending)
                if carry is None:
                    continue
                tail=best(i+1,remaining-b+a,n+len(events),tuple(sorted(facts.items())),
                          tuple(sorted(prior.items())),carry,o["id"] if "joins" in d else None,shift)
                if tail is None:
                    continue
                merit=sum(score[k]*v for k,v in o["value"].items())
                if join:
                    merit+=sum(score[k]*v for k,v in join.get("value",{}).items())
                result=(tail[0]+merit,[o]+tail[1])
            if result and (not winner or result[0]>winner[0]):
                winner=result
        return winner
    result=best(0,limit,0,tuple(sorted(d.get("start",{}).items())),())
    check(result is not None,"没有同时满足时长、状态、节奏与必留事件的剪法")
    clips=[dict(id=o["id"],file=o["file"],src=[t/fps for t in o["frames"]],
                keep=[[l/fps,h/fps] for l,h in o.get("keep",[])],verified=False) for o in result[1]]
    spec=dict(fps=fps,size=d["size"],target=sum(o["frames"][1]-o["frames"][0] for o in result[1])/fps,
              music_mode="off",clips=clips)
    for clip,choice in zip(clips,result[1]):
        if choice.get("exclude"):
            clip["exclude"]=[[x/fps,y/fps] for x,y in choice["exclude"]]
    if timed:
        marks={key:dict(clip=o["id"],track=kind,src=[a/fps,b/fps]) for o in result[1]
               for key,(kind,a,b) in o.get("marks",{}).items()}
        for c,o in zip(clips,result[1]):
            for kind,x,y in o.get("marks",{}).values():
                dest=c.setdefault("protect" if kind=="native" else "keep",[])
                window=[x/fps,y/fps]
                if window not in dest:
                    dest.append(window)
        spec["rhythm"]=dict(marks=marks,gaps=[[x,y,lo/fps,None if hi is None else hi/fps]
                                             for x,y,lo,hi in limits])
    if "joins" in d:
        for l,r in zip(clips,clips[1:]):
            link=joins[l["id"],r["id"]]
            if link.get("repaired") and not link.get("shift_frames"):
                r["join_review"]=link["why"]
            if link.get("shift_frames"):
                r["audio_shift"]=link["shift_frames"]/fps
    return spec


if __name__=="__main__":
    methods=dict(art=art,story=story,plan=plan,select=select)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=methods)
    p.add_argument("file",type=Path)
    opts=p.parse_args()
    try:
        out=methods[opts.mode](json.loads(opts.file.read_text(encoding="utf-8-sig")))
    except (TypeError,ValueError,OSError,KeyError,ArithmeticError) as e:
        p.error(str(e))
    print(json.dumps(out,ensure_ascii=False,indent=2))
    if isinstance(out,list) and out:
        raise SystemExit(1)
