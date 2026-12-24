"""Audit source evidence on an original-speed roughcut timeline. No automatic aesthetic score."""
from pathlib import Path
import argparse
import json
from roughcut import label, require, span, number, plan

EPS = 1e-6


def windows(rows):
    """Return usable source ranges separately for pictures, native audio and separate tracks."""
    for i,r in enumerate(rows):
        a,b = r["src_in"],r["src_out"]
        if r["track"] == "picture":
            head = r["overlap"]
            tail = rows[i+1]["overlap"] if i+1 < len(rows) else 0
            yield (r["id"],"picture"), (r,a+head,b-tail,a,b)
            if r["gain"] and r["audio"] is not False:
                x,y = r["sound_in"],r["sound_out"]
                yield (r["id"],"native"), (r,x+head,y-tail,x,y)
        else:
            track = "music" if r["track"]=="music" else "voice"
            yield (r["id"],track), (r,a,b,a,b)


def audit(spec, rows, blocks=None):
    rules = spec["rhythm"]
    require(isinstance(rules,dict) and rules and set(rules)<={"marks","gaps","exclude"},
            "rhythm 只接受 marks、gaps、exclude")
    marks = rules.get("marks",{})
    gaps = rules.get("gaps",[])
    excludes = rules.get("exclude",[])
    require(isinstance(marks,dict) and isinstance(gaps,list) and isinstance(excludes,list)
            and (marks or excludes), "缺节奏事件或禁用区间")
    sources = dict(windows(rows))
    points, intervals = {}, []

    for name,m in marks.items():
        require(label(name) and isinstance(m,dict) and set(m)=={"clip","track","src"},
                "每个节奏事件指定 clip、track、src")
        key = (m["clip"],m["track"])
        require(key in sources, name+" 对应的剪辑段或声画轨不可用")
        row,left,right,_,_ = sources[key]
        a,b = span(m["src"])
        require(left-EPS<=a and b<=right+EPS,
                f"{name} 在 {key[0]} 被截断或转场覆盖，需源 {a:g}–{b:g}，可用 {left:g}–{right:g}")
        offset = row["dst_in"]-row["src_in"]
        start,end = round(a+offset,6),round(b+offset,6)
        if key[1]=="native" and blocks is not None:
            blocks.append((start,end,name))
        points[name] = dict(clip=key[0],track=key[1],src=[a,b],at=[start,end],
                            margin=[round(max(0,a-left),6),round(max(0,right-b),6)])

    seen=set()
    for entry in gaps:
        require(isinstance(entry,list) and len(entry)==4,"间隔需 [前项,后项,最短,最长]")
        first,second,low,high = entry
        require(first in points and second in points and first!=second and (first,second) not in seen,
                "间隔引用未知、相同或重复的事件")
        seen.add((first,second))
        low = number(low)
        require(high is None or number(high)>=low,"间隔上下限倒置")
        u,v = points[first]["at"]
        x,_ = points[second]["at"]
        delta = round(x-v,6)
        why = f"{first} → {second}，实际间隔 {delta:g} 秒"
        require(x>=u-EPS,why+"，后项抢在触发开始之前")
        require(delta>=low-EPS,why+f"，还需 {low-delta:.3f} 秒")
        require(high is None or delta<=high+EPS,why+"，超过本场允许间隔")
        intervals.append(dict(pair=[first,second],seconds=delta,bounds=[low,high]))

    for item in excludes:
        require(isinstance(item,dict) and set(item)=={"clip","track","src","why"}
                and label(item["why"]),"禁用区须写明 clip、track、src 和 why")
        track = item["track"]
        ref = next((r for r in rows if r["id"]==item["clip"]),None)
        require(ref is not None and track in ("picture","audio","both"),"禁用区来源或类型无效")
        a,b = span(item["src"])
        for (_,kind),(row,_,_,x,y) in sources.items():
            if Path(row["file"])!=Path(ref["file"]) or track not in ("both","picture" if kind=="picture" else "audio"):
                continue
            if min(b,y)-max(a,x)>EPS:
                t = row["dst_in"] + max(a,x)-row["src_in"]
                raise ValueError(f'{row["id"]} {kind} 成片 {t:.3f} 秒带回禁用段，{item["why"]}')
    return dict(marks=points,gaps=intervals,excluded=len(excludes))


def read(path, media):
    spec = json.loads(path.read_text(encoding="utf-8-sig"))
    require("rhythm" in spec,"请用带 rhythm 的剪辑计划")
    rows,total,*_ = plan(spec,path.resolve().parent,media)
    return dict(duration=total,**audit(spec,rows))


def compare(a,b):
    """Only pair events explicitly named the same, and expose unmatched ones."""
    x,y = a["marks"],b["marks"]
    moves={}
    for name in x.keys() & y.keys():
        u,v=x[name]["at"]
        p,q=y[name]["at"]
        moves[name]=dict(start_delta=round(p-u,6),end_delta=round(q-v,6),
                         track_changed=x[name]["track"]!=y[name]["track"])
    return dict(duration_delta=round(b["duration"]-a["duration"],6),
                missing=sorted(x.keys()-y.keys()),added=sorted(y.keys()-x.keys()),
                moves=dict(sorted(moves.items())))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("--compare",type=Path)
    parser.add_argument("--media",action="store_true",help="复核已确认的源文件与时长")
    args=parser.parse_args()
    try:
        a=read(args.plan,args.media)
        result={"A":a}
        if args.compare:
            b=read(args.compare,args.media)
            result.update(B=b,change=compare(a,b))
        print(json.dumps(result,indent=2,ensure_ascii=False))
    except (KeyError,TypeError,ValueError,AttributeError,OSError) as exc:
        parser.error(str(exc))
