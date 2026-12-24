"""Offline signal triage of an actual film. Evidence, never an automatic cut list."""
import argparse
import json
import re
from pathlib import Path
import statistics
import subprocess
from bisect import bisect_left
from roughcut import require, label, number, span, probe
from contactreview import fingerprint
from musicprobe import measure, db, STEP


def decode(path):
    # Full-plane checksums before resizing, differences on an area-averaged thumbnail.
    proc=subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-xerror","-i",str(path.resolve()),
                         "-map","0:v:0","-an","-vf",
                         "setpts=PTS-STARTPTS,showinfo,scale=160:160:flags=area,format=yuv420p,signalstats,metadata=print:file=-",
                         "-f","null","-"],capture_output=True)
    require(proc.returncode==0,"解码失败，请先检查原片")
    hashes=re.findall(rb"Parsed_showinfo_[^\n]*?\schecksum:([0-9A-Fa-f]+)",proc.stderr)
    result=[]
    for line in proc.stdout.decode("utf8").splitlines():
        if line.startswith("frame:"):
            result.append({"t":float(line.split("pts_time:")[1])})
        elif line.startswith("lavfi.signalstats."):
            key,value=line.split("=",1)
            if key[18:] in ("YDIF","YAVG","YLOW","YHIGH","UAVG","VAVG","SATAVG"):
                result[-1][key[18:]]=float(value)
    require(result and len(result)==len(hashes) and all(a["t"]<b["t"] for a,b in zip(result,result[1:])),
            "帧校验或时间戳不一致")
    for item,h in zip(result,hashes):
        item["hash"]=h
    return result


def cadence(frames,holds,total):
    protected=[]
    for x in holds:
        a,b=span(x["at"])
        require(b<=total+.002 and label(x["why"]),"留白超界或无意图说明")
        protected.append((a,b,x["why"]))
    step=statistics.median(b["t"]-a["t"] for a,b in zip(frames,frames[1:]))
    groups=[]
    isolated=[]
    flashes=[]
    jumps=[]
    near=exact=guard=0
    for i in range(1,len(frames)):
        left,right=frames[i-1:i+1]
        t=right["t"]
        if t-left["t"]>step*1.65:
            jumps.append([left["t"],t])
        same=left["hash"]==right["hash"]
        if same or right["YDIF"]<.2:
            near+=1
            exact+=int(same)
            reason=next((why for a,b,why in protected if a<=left["t"] and t<b),"")
            guard+=bool(reason)
            if groups and groups[-1]["end"]==i-1 and groups[-1]["intent"]==reason:
                groups[-1]["end"]=i
                groups[-1]["identical"]+=int(same)
            else:
                groups.append(dict(start=i-1,end=i,identical=int(same),intent=reason))
        if i+1<len(frames):
            nxt=frames[i+1]
            local=[frames[x]["YDIF"] for x in range(max(1,i-5),min(i+7,len(frames))) if x not in (i,i+1)]
            jump=min(right["YDIF"],nxt["YDIF"])
            if (local and jump>max(14,statistics.median(local)*4) and
                    abs(right["YAVG"]-left["YAVG"])>18 and abs(left["YAVG"]-nxt["YAVG"])<7):
                flashes.append(t)
    runs=[]
    for g in groups:
        a,b=g.pop("start"),g.pop("end")
        g["at"]=[frames[a]["t"],frames[b]["t"]]
        g["pairs"]=b-a
        g["near_black"]=max(r["YAVG"] for r in frames[a:b+1])<24
        if g["at"][1]-g["at"][0]>=.20:
            g["reason"]="声明停顿，仍需核对" if g["intent"] else (
                "连续同校验值" if g["identical"]==g["pairs"] else "细微变化，需看表演")
            if g["near_black"] and not g["intent"]:
                g["reason"]="近黑画面，复核转黑与声尾"
            runs.append(g)
        elif not g["intent"]:
            isolated.extend(frames[i]["t"] for i in range(a+1,b+1))
    # Group by actual seconds, not a fixed count of frames.
    bins={}
    for t in isolated:
        bins[int(t)]=bins.get(int(t),0)+1
    return dict(pairs=len(frames)-1,low=near,equal_checksum=exact,intended_low=guard,
                outside_low=near-guard,runs=runs,clusters=[[k,v] for k,v in bins.items() if v>=3],
                single_flash_candidates=flashes,pts_gaps=jumps)


def dark_windows(frames,power,total):
    runs=[]
    start=None
    for r in frames+[None]:
        if r and r["YAVG"]<24 and r["YHIGH"]<28:
            if start is None:
                start=r["t"]
        elif start is not None:
            end=r["t"] if r else total
            if end-start>=.4:
                vals=power[round(start/STEP):round(end/STEP)]
                active=[j for j,x in enumerate(vals) if db(x)>-50]
                runs.append(dict(at=[start,end],tail=r is None,
                                 max_dbfs=round(db(max(vals)),1) if vals else None,
                                 last_above_minus50=round((round(start/STEP)+active[-1]+1)*STEP,3)
                                 if active else None))
            start=None
    return runs


def levels(power,t):
    if not power:
        return {}
    i=round(t/STEP)
    def avg(seq):
        return round(db(sum(seq)/len(seq)),2)
    if i<6 or i+6>len(power):
        return {}
    left,right=avg(power[i-6:i]),avg(power[i:i+6])
    return dict(before_dbfs=left,after_dbfs=right,review=abs(left-right)>12 and max(left,right)>-52)


def color(frames,pts,pair):
    def stats(zone):
        x,y=span(zone)
        rows=frames[bisect_left(pts,x):bisect_left(pts,y)]
        require(len(rows)>=3 and y<=pts[-1]+(pts[-1]-pts[-2])+.002,"同景采样超界或不足三帧")
        return {k:round(statistics.median(z[k] for z in rows),3) for k in
                ("YAVG","YLOW","YHIGH","UAVG","VAVG","SATAVG")}
    ref=stats(pair["reference"])
    test=stats(pair["candidate"])
    delta={k:round(test[k]-v,3) for k,v in ref.items()}
    def clip(n,lo,hi):
        return round(min(hi,max(lo,n)),4)
    contrast=clip((ref["YHIGH"]-ref["YLOW"])/max(1,test["YHIGH"]-test["YLOW"]),.94,1.06)
    bright=clip((ref["YAVG"]-128-contrast*(test["YAVG"]-128))/255,-.035,.035)
    sat=clip(ref["SATAVG"]/max(test["SATAVG"],1),.92,1.08)
    unsafe=(abs(delta["UAVG"])+abs(delta["VAVG"])>12 or abs(delta["YAVG"])>24 or
            min(z["YHIGH"]-z["YLOW"] for z in (ref,test))<16 or min(ref["SATAVG"],test["SATAVG"])<2)
    return dict(windows=pair,delta=delta,preview=None if unsafe else [bright,contrast,sat],
                review="复核构图、曝光与光源，禁套用" if unsafe else "仅供同景同光试调，核肤色与高光")


def scan(path,rules):
    stamp=fingerprint(path)
    if "sha256" in rules:
        require(stamp==rules["sha256"],"引用了另一版成片")
    total,audio=probe(path,"video")
    frames=decode(path)
    require(len(frames)>1,"需要连续画面")
    pts=[f["t"] for f in frames]
    power=measure(path) if audio else []
    cuts=[]
    for point in rules.get("cuts",[]):
        t=number(point)
        require(0<t<total,"接点超界")
        idx=min(len(pts)-1,bisect_left(pts,t-.0005))
        cuts.append(dict(at=t,frame=idx,change=frames[idx]["YDIF"],audio=levels(power,t)))
    data=dict(sha256=stamp,seconds=total,frames=len(frames),cuts=cuts,dark=dark_windows(frames,power,total),
              cadence=cadence(frames,rules.get("holds",[]),total),
              compare=[color(frames,pts,p) for p in rules.get("compare",[])])
    require(fingerprint(path)==stamp,"扫描中媒体发生变化")
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("film",type=Path)
    p.add_argument("--rules",type=Path)
    a=p.parse_args()
    rules=json.loads(a.rules.read_text(encoding="utf-8-sig")) if a.rules else {}
    print(json.dumps(scan(a.film,rules),ensure_ascii=False,indent=2))
