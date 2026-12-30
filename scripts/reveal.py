"""Timing of a declared story reveal, from shot breakdown to source selections."""
import math
import re
import promptcheck
import creative_lab
import take_review
from roughcut import require, span


def number(x):
    return type(x) in (int,float) and 0 <= x < math.inf


def design(key, row, medium, observe):
    stage = row["effect"]["staging"]
    require(medium=="video",key+" 叙事揭示只能登记在镜段")
    observe(stage, ["light","move","choice"])
    require(set(stage)=={"light","move","choice","min_read"} and number(stage.get("min_read"))
            and stage["min_read"]>0, key+" 需给出线索连续可辨秒数 min_read")
    require(len({stage[n].strip() for n in ("light","move","choice")})==3,
            key+" 光线、走位和选择不能相同")
    for n,field in (("light","camera"),("move","camera"),("choice","action")):
        require(stage[n] in row.get(field,""),key+" "+field+" 缺 "+n)


def prompt(key, fx, body, job, planned=""):
    stage=fx["staging"]
    body=promptcheck.timed_action(body,job["seconds"])
    picture=take_review.visible_action(body,job)
    positions={}
    for n in ("light","move","choice","signal","tail"):
        word=stage[n] if n in stage else fx[n]
        text=picture if n in ("light","move") or word in planned else body
        positions[n]=creative_lab.action_pos(text,word)
        require(positions[n]>=0 and word in job["prompt"],key+" 实际演绎缺 "+n)
    ranges=list(promptcheck.RANGE.finditer(body))
    spans=[(float(m[1]),float(m[2])) for m in ranges]
    require(ranges and abs(spans[-1][1]-job["seconds"])<1e-6,key+" 重点段需逐镜标出实时时间范围")
    def index(part):
        pos=positions[part]
        matches=[i for i,m in enumerate(ranges) if m.end()<=pos]
        require(matches,key+" 线索在首镜之前")
        return matches[-1]
    signal=index("signal")
    require(index("light")<=signal and index("move")<=signal,
            key+" 揭示前缺少光线或机位条件")
    choice=positions["choice"]
    require(positions["signal"]+len(fx["signal"])<=choice<=positions["tail"],
            key+" 人物选择须在揭示后、落点前或与落点同时")
    # Reject only impossible timing; actual legibility still has to be observed.
    require(spans[index("tail")][1]-spans[signal][0]+1e-6>=stage["min_read"],
            key+" 揭示到落点所给时间不足，调整分拍、时长或拆段")


def review(fx, proof, times, observe):
    seen=proof.get("staging_seen")
    observe(seen,["light","move","choice","misread"])
    require(len({seen[k].strip() for k in ("light","move","choice","misread")})==4 and
            all(seen[k].strip()!=fx["staging"][k].strip() for k in ("light","move","choice")),
            "逐项核实画面，不可重复或照抄调度")
    interval=proof.get("visible")
    require(isinstance(interval,list) and len(interval)==2 and all(map(number,interval)),
            "缺实测连续可见区间 visible")
    a,b=interval
    require(times[0]<=a<=times[1]<b<=times[2] and b-a+1e-6>=fx["staging"]["min_read"],
            "可辨区间须覆盖揭示、位于起落间且达到所需时长")


def protect(dec, records, edit):
    """Source seconds, hard cuts and visual overlaps. No assumptions about the audio edit."""
    clips=edit["clips"]
    for key,row in dec["shots"]["shots"].items():
        if "staging" not in row.get("effect",{}):
            continue
        proof=records[key].get("effect",{})
        require("visible" in proof and "sequence" in proof,key+" 缺揭示实测，退回核验")
        times=[float(re.match(r"\s*(\d+(?:\.\d+)?)",s)[1]) for s in proof["sequence"]]
        a,b=proof["visible"]
        parts=[]
        for i,c in enumerate(clips):
            if c["asset"]!=key:
                continue
            x,y=span(c["src"])
            start=c.get("transition",{}).get("duration",0)
            end=clips[i+1].get("transition",{}).get("duration",0) if i+1<len(clips) else 0
            require(number(start) and number(end),key+" 转场时长错误")
            parts.append((i,x+start,y-end))
        def locate(t):
            return [i for i,x,y in parts if x<=t<y]
        lead,signal,tail=map(locate,times)
        require(lead and signal and tail,key+" 起点、揭示或反应被剪掉或落入转场")
        require(max(lead)<=min(signal) and max(signal)<=min(tail),key+" 关键动作被倒置或重复")
        require(any(x<=a and y>=b for _,x,y in parts),key+" 连续可辨区间被切断或被转场覆盖")
