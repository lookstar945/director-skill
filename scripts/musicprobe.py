#!/usr/bin/env python3
"""Suggest audition ranges from local sound sources. No network, no track selection."""
from array import array
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys

STEP=.02


def measure(path):
    """20 ms mono power envelope, bounded memory even for long files."""
    if not path.is_file():
        raise ValueError(f"缺少文件 {path}")
    cmd=[os.environ.get("CINE_FFMPEG") or 'ffmpeg','-nostdin','-v','error','-i',str(path.resolve()),'-map','0:a:0',
         '-ac','1','-ar','8000','-f','s16le','-']
    power=[]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while True:
            raw=proc.stdout.read(320)
            if len(raw)<320:
                break
            samples=array('h',raw)
            if sys.byteorder!='little':
                samples.byteswap()
            power.append(sum(x*x for x in samples)/len(samples)/32768**2)
    if proc.returncode or not power:
        raise ValueError(f"无法分析音频 {path}")
    return power


def db(p):
    return 10*math.log10(max(p,1e-12))


def audition(path,length,hit,shape):
    p=measure(path)
    n=len(p)
    w=math.ceil(length/STEP-1e-7)
    if n<w or max(p)<1e-10:
        return dict(file=str(path),windows=[],note='时长不足或无有效声音')
    integral=[0.]
    for v in p:
        integral.append(integral[-1]+v)
    def level(a,b):
        a=max(0,a)
        b=min(n,b)
        return db((integral[b]-integral[a])/(b-a)) if b>a else -120
    floor=statistics.median(db(x) for x in p)
    # Find local rises. These are acoustic attacks, not reliable downbeats.
    rises=[min(18,level(i,i+4)-level(i-6,i)) if i>=6 and level(i,i+4)>floor-6 else 0.
           for i in range(n)]
    peaks=[]
    for i,y in enumerate(rises):
        if y>=3 and y==max(rises[max(0,i-5):i+6]):
            if peaks and i-peaks[-1]<10:
                if rises[peaks[-1]]<y:
                    peaks[-1]=i
            else:
                peaks.append(i)
    pos=round(hit/STEP) if hit is not None else None
    candidates={i-pos:i for i in peaks if 0<=i-pos<=n-w} if pos is not None else {}
    if not candidates:
        candidates={i:None for i in list(range(0,n-w+1,10))+[n-w]}
    scores=[]
    for i,anchor in candidates.items():
        levels=[level(i+k*w//4,i+(k+1)*w//4) for k in range(4)]
        whole=level(i,i+w)
        if whole < max(-90,floor-24):
            continue
        slope=max(-18,min(18,levels[-1]-levels[0]))
        delta=statistics.pstdev(levels)
        fit={'rise':slope,'fall':-slope,'steady':-delta,'any':0.}[shape]
        # Compare within a track, not absolute mastering levels across songs.
        edges=level(i,i+3)+level(i+w-3,i+w)-2*whole
        score=fit+.3*(rises[anchor] if anchor is not None else 0)-.1*max(-12,min(12,edges))
        scores.append((score,i,anchor,levels))
    chosen=[]
    for _,i,anchor,levels in sorted(scores,reverse=True):
        if any(abs(i*STEP-r['src'][0])<length*.55 for r in chosen):
            continue
        chosen.append(dict(src=[round(i*STEP,3),round(i*STEP+length,6)],
                           hit=round(anchor*STEP,3) if anchor is not None else None,
                           quarter_dbfs=[round(x,1) for x in levels],
                           attacks=[round(j*STEP,3) for j in peaks if i<=j<i+w][:48]))
        if len(chosen)==3:
            break
    return dict(file=str(path),duration_approx=round(n*STEP,3),windows=chosen)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio',nargs='+',type=Path)
    parser.add_argument('--length',type=float,required=True)
    parser.add_argument('--hit',type=float)
    parser.add_argument('--shape',choices=['rise','steady','fall','any'],default='any')
    opt=parser.parse_args()
    if not math.isfinite(opt.length) or opt.length<.1 or (opt.hit is not None and not 0<=opt.hit<opt.length):
        parser.error('乐段须至少 0.1 秒，重音相对所选段且在段内')
    entries=[]
    for source in opt.audio:
        try:
            entries.append(audition(source,opt.length,opt.hit,opt.shape))
        except (ValueError,OSError) as err:
            entries.append(dict(file=str(source),error=str(err)))
    print(json.dumps(entries,ensure_ascii=False,indent=2))
    sys.exit(0 if any(r.get('windows') for r in entries) else 1)
