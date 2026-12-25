#!/usr/bin/env python3
"""Produce a local visual index of the real source frames and candidate sound boundaries."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from project_io import publish_directory
from roughcut import require,probe,number
from musicprobe import measure,db,STEP


def scan(path,folder,step,start,until,edges):
    with publish_directory(folder) as output:
        return _index(path,output,step,start,until,edges)


def _index(path,folder,step,start,until,edges):
    duration,audio=probe(path,'video')
    stop=duration if until is None else number(until)
    require(0<=number(start)<stop<=duration+.001 and number(step)>0,'选取的源范围或采样间距无效')
    require(all(start<=number(t)<=stop for t in edges),'核查点必须在所选区间')
    folder.mkdir(parents=True,exist_ok=False)
    # select before tile so stored times describe the selected source frames.
    filt=(f"setpts=PTS-STARTPTS,trim=start={start}:end={stop},"
          f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{step}-0.000001)',"
          "scale=256:144:force_original_aspect_ratio=decrease:force_divisible_by=2,"
          "pad=256:144:(ow-iw)/2:(oh-ih)/2,setsar=1,showinfo,tile=3x3")
    binary=os.environ.get("CINE_FFMPEG") or 'ffmpeg'
    options=subprocess.run([binary,'-hide_banner','-h','full'],
                           capture_output=True,text=True,errors='replace').stdout
    sync=['-fps_mode','vfr'] if '-fps_mode' in options else ['-vsync','vfr']
    if 'force_divisible_by' not in options:
        filt=filt.replace(':force_divisible_by=2','')
    proc=subprocess.run([binary,'-v','info','-nostdin','-i',str(path),'-an',
                         '-vf',filt,*sync,'-q:v','2',str(folder/'%04d.jpg')],
                        capture_output=True,text=True,errors='replace')
    require(proc.returncode==0,proc.stderr[-800:])
    pts=[float(x) for x in re.findall(r'Parsed_showinfo[^\n]*?\bpts_time:\s*([-+eE.\d]+)',proc.stderr)]
    require(pts and len(list(folder.glob('*.jpg')))==(len(pts)+8)//9,'帧索引与图表数不符')
    levels=measure(path) if audio else []
    frames=[]
    for i,t in enumerate(pts):
        near=levels[max(0,round(t/STEP)-5):round(t/STEP)+5]
        frames.append(dict(sheet=f'{i//9+1:04d}.jpg',slot=i%9+1,source=t,
                           dbfs=round(db(sum(near)/len(near)),1) if near else None))
    cuts=[]
    if levels:
        for t in edges:
            k=round(t/STEP)
            a,b=max(0,k-10),min(k+10,len(levels))
            require(a<b,'核查点超出可读音频')
            # Report a dip only when it differs meaningfully from the cut, never auto-trim.
            best=min(range(a,b),key=lambda i:(levels[i],abs(i-k)))
            dip=(best+.5)*STEP
            if db(levels[min(k,b-1)])-db(levels[best])<5 or not start<=dip<stop:
                dip=None
            cuts.append(dict(source=t,from_sec=round(a*STEP,4),
                             dbfs_20ms=[round(db(v),1) for v in levels[a:b]],
                             quiet_candidate=round(dip,4) if dip is not None else None))
    result=dict(file=path.name,duration=duration,audio=audio,frames=frames,sound_edges=cuts)
    (folder/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return len(pts)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--step',type=float,default=1.)
    p.add_argument('--start',type=float,default=0.)
    p.add_argument('--end',type=float)
    p.add_argument('--edges',type=float,nargs='+',default=[])
    opts=p.parse_args()
    try:
        count=scan(opts.source.resolve(),opts.output.resolve(),opts.step,opts.start,opts.end,opts.edges)
        print(f'已索引 {count} 帧。按 index.json 时间码回看原片和原声。')
    except (OSError,ValueError,KeyError) as exc:
        sys.exit(f'无法索引，{exc}')
