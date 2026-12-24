"""Offline checks for director observations. No model inference or remote jobs."""
import argparse
from decimal import Decimal
import json
from pathlib import Path


def require(ok,message):
    if not ok:
        raise ValueError(message)


def identity(data):
    """Measurements are keyed to the wearer's body, never screen side."""
    master=data["master"]
    require(isinstance(master,dict) and master and data["views"],"缺少核准设计或观察面")
    issues=[]
    for view in data["views"]:
        fields=view["visible"]
        require(fields and set(fields)<=master.keys(),"未定义的可见部位")
        for field in fields:
            actual=view["seen"].get(field)
            if not actual or actual!=master[field]:
                issues.append(f'{view["name"]}／{field} 预期 {master[field]}，观察 {actual or "待核"}')
    return issues


def seconds(value):
    t=Decimal(str(value))
    require(t.is_finite() and t>=0,"时间或费用异常")
    return t


def reveal(data):
    """Check the first exposure per viewer and explicit reaction windows."""
    known={}
    issues=[]
    for item in data["cues"]:
        key=(item["who"],item["fact"])
        t=seconds(item["at"])
        known[key]=min(known.get(key,t),t)
    require(data["checks"],"缺少知情要求")
    for r in data["checks"]:
        key=(r["who"],r["fact"])
        lo,hi=map(seconds,r["window"])
        require(lo<=hi,"知情窗口反向")
        if key not in known or not lo<=known[key]<=hi:
            issues.append("/".join(key)+" 首次知情过早、迟到或缺失")
        if "response" in r:
            a,b=map(seconds,r["response"])
            if key not in known or a<known[key] or b-a<seconds(r["minimum"]):
                issues.append("/".join(key)+" 反应抢先或被切断")
    return issues

def allocate(data):
    """Finite choices per shot. Protect the declared timing and per-wallet reserves."""
    from functools import lru_cache
    from production_plan import fit
    wallets=data["wallets"]
    names=list(wallets)
    shots=data["shots"]
    require(names and shots and len(shots)<300,"需要账户及 1 到 299 个分段")
    require(len(set(s["id"] for s in shots))==len(shots),"分段重复")
    balance=tuple(seconds(x["balance"])-seconds(x["held"])-seconds(x["reserve"]) for x in wallets.values())
    require(min(balance)>=0,"在途和预留超过余额")
    candidates=[]
    for s in shots:
        options=[]
        for r in data["routes"]:
            if not set(s["needs"])<=set(r["verified"]):
                continue
            t=seconds(s["seconds"])
            require(t>0,"片长应为正")
            # Preserve the fixed-shot tool's decimal strings and exact billing.
            cap=dict(r)
            if "durations" in cap:
                cap["durations"]=[float(seconds(d)) for d in cap["durations"]]
            for k in ("min_seconds","max_seconds"):
                if k in cap:
                    cap[k]=float(seconds(cap[k]))
            chosen=fit(float(t),cap)
            if chosen is None:
                continue
            duration=seconds(chosen)
            if "durations" in r:
                duration=next(seconds(d) for d in r["durations"] if float(seconds(d))==chosen)
            cost=seconds(r["per_job"])+duration*seconds(r["per_second"])
            require(cost>0,"缺少有效报价")
            options.append((names.index(r["wallet"]),cost,r["name"],duration))
        require(options,s["id"]+" 找不到能力和时长兼容的入口")
        candidates.append(options)

    @lru_cache(None)
    def solve(i,remaining):
        if i==len(shots):
            return Decimal(0),()
        require(solve.cache_info().misses<100000,"组合过多，请按独立场次拆分核算")
        best=None
        for k,cost,route,t in candidates[i]:
            if remaining[k]<cost:
                continue
            nxt=list(remaining)
            nxt[k]-=cost
            tail=solve(i+1,tuple(nxt))
            if tail and (best is None or best[0]>cost+tail[0]):
                row=dict(shot=shots[i]["id"],wallet=names[k],route=route,seconds=str(t),cost=str(cost))
                best=cost+tail[0],(row,)+tail[1]
        return best
    answer=solve(0,balance)
    require(answer is not None,"分账户无完整可行解，保留剧情与余量，重新排段")
    return dict(total=str(answer[0]),jobs=list(answer[1]))

def coverage(data):
    """Hard-cut timeline, seconds, constant speed. Never infer the content of a cue."""
    clips=[]
    cursor=Decimal(0)
    tol=Decimal(".002")
    for clip in data["clips"]:
        a,b,x,y=map(seconds,clip["at"])
        require(a<b and x<y and abs((b-a)-(y-x))<=tol,"只支持原速硬切")
        require(abs(x-cursor)<=tol,"有缺口或重叠，请用正式时间线工具")
        cursor=y
        clips.append((clip["source"],a,b,x))
    require(clips and data["protect"],"缺少时间线或保护段")
    results=[]
    for event in data["protect"]:
        a,b=map(seconds,event["at"])
        require(a<b,"保护区间无效")
        ranges=[]
        kept=0
        for key,u,v,x in clips:
            if key!=event["source"]:
                continue
            l,r=max(a,u),min(b,v)
            if r<=l:
                continue
            if l-a<=tol and b-r<=tol:
                kept+=1
            ranges.append([str(x+l-u),str(x+r-u)])
        status=("完整" if kept==1 and len(ranges)==1 else
                "缺失" if not ranges else "多次或跨切" if len(ranges)>1 else "局部截断")
        results.append(dict(id=event["id"],status=status,used=ranges))
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    methods=dict(identity=identity,reveal=reveal,allocate=allocate,coverage=coverage)
    p.add_argument("check",choices=methods)
    p.add_argument("file",type=Path)
    args=p.parse_args()
    try:
        data=json.loads(args.file.read_text(encoding="utf-8-sig"))
        result=methods[args.check](data)
    except (ValueError,KeyError,ArithmeticError,TypeError,OSError) as e:
        p.error(str(e))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if ((args.check in ("identity","reveal") and result) or
            (args.check=="coverage" and any(r["status"]!="完整" for r in result))):
        raise SystemExit(1)
