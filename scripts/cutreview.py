#!/usr/bin/env python3
"""Read the actual render and surface edit points, sound edges and transcript differences."""
import argparse
import difflib
import json
from pathlib import Path
import sys
import unicodedata

from roughcut import plan, probe, require, run, span, number
from musicprobe import measure, db, STEP


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def compare(expected, heard, total):
    """Independent per-utterance transcript, aligned by order and wording."""
    def norm(t):
        return ''.join(c for c in unicodedata.normalize('NFKC',t).casefold() if c.isalnum())
    def keys(lines):
        require(isinstance(lines,list),'实听或锁定原句须为列表')
        result=[]
        last=-1
        for item in lines:
            a,b=span(item['at'])
            require(last<=a<b<=total+.001,'请按成片顺序提供真实句段')
            last=a
            key=norm(item['text'])
            require(key,'发现空句')
            result.append(key)
        return result
    out=[]
    ref,actual=keys(expected),keys(heard)
    align=difflib.SequenceMatcher(None,ref,actual,autojunk=False)
    for tag,i,j,k,m in align.get_opcodes():
        if tag!='equal':
            out.append(dict(reason={'replace':'原句差异','insert':'多出或重复','delete':'缺句'}[tag],
                            expected=expected[i:j],observed=heard[k:m]))
            continue
        for ei,hi in zip(range(i,j),range(k,m)):
            x,y=expected[ei],heard[hi]
            a,b=x['at']
            u,v=y['at']
            if u<a-.001 or v>b+.001:
                out.append(dict(reason='原句超出窗口',line=ei+1,at=[u,v]))
            if x.get('speaker') and x['speaker']!=y.get('speaker'):
                out.append(dict(reason='发声者不符或未核实',line=ei+1))
            hold=number(x.get('hold',0))
            require(hold>=0,'等待时间不能为负')
            until=heard[hi+1]['at'][0] if hi+1<len(heard) else total
            if hold and until-v<hold-.001:
                out.append(dict(reason='句后无台词时间不足',line=ei+1,seconds=round(until-v,4)))
    return out


def inspect(spec, base, movie, sheet, heard):
    rows,total,fps,w,h,_=plan(spec,base,False)
    duration,has_audio=probe(movie,'video')
    silent=spec.get("video_only",False)
    require(has_audio!=silent and abs(duration-total)<=1/fps+.002, '成片长度或音轨与计划不符')
    if silent:
        require(heard is None,'纯画面交付不接受实听记录')
    else:
        require(abs(probe(movie,'audio')[0]-total)<=.026,'混音长度不符')
    video=json.loads(run(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
                          '-show_entries','stream=nb_read_frames,width,height','-of','json',str(movie)]))['streams'][0]
    require(int(video['nb_read_frames'])==round(total*fps) and [video['width'],video['height']]==[w,h],
            '帧数或尺寸与计划不符')
    power=[] if silent else measure(movie)
    marks={}
    def mark(t,name):
        marks.setdefault(round(t,6),[]).append(name)
    mark(0,'片头')
    mark(total,'片尾')
    for r in rows:
        t=r['dst_in']
        mark(t,r['id']+' 入')
        if r['shift']:
            mark(t+r['shift'],r['id']+' 原声交接')
        if r['overlap']:
            mark(t+r['overlap']/2,r['id']+' 过渡中')
            mark(t+r['overlap'],r['id']+' 过渡结束')
        if r['track']!='picture':
            mark(r['dst_out'],r['id']+' 出')
    for c,r in zip(spec['clips'],rows):
        for x,y in c.get('keep',[]):
            mark(r['dst_in']+y-r['src_in'],r['id']+' 保护画面末端')
    rhythm = None
    if "rhythm" in spec:
        from cutbeats import audit
        rhythm = audit(spec,rows)
        for name,v in rhythm["marks"].items():
            a,b=v["at"]
            mark(a,name+" 起")
            mark(b,name+" 止")
    if sheet:
        sheet.mkdir(parents=True,exist_ok=False)
    observations=[]
    for index,(t,details) in enumerate(sorted(marks.items())):
        i=round(t/STEP)
        entry=dict(seconds=t,what=details,
                   mix_dbfs_20ms=[round(db(x),1) for x in power[max(0,i-6):i+6]],
                   envelope_start=round(max(0,i-6)*STEP,3))
        if sheet:
            # One frame on either side can hide a flash. Inspect the whole six-frame run.
            first=max(0,min(round(total*fps)-6,round(t*fps)-3))
            name=f"{index:04d}.jpg"
            run(['ffmpeg','-v','error','-nostdin','-ss',f'{first/fps:.9f}','-i',str(movie),
                 '-vf','scale=240:-2,tile=3x2','-frames:v','1','-q:v','2',str(sheet/name)])
            require((sheet/name).is_file(),f'未提取到 {t} 秒接点画面')
            entry.update(image=name,first_frame=first)
        observations.append(entry)
    report=dict(duration=duration,frames=int(video['nb_read_frames']),points=observations,
                dialogue='已核无音轨' if silent else '未对照实听转写',differences=[])
    if "signal_review" in spec:
        from filmreview import scan
        rules=spec["signal_review"]
        require(isinstance(rules,dict) and set(rules)<={"holds","compare"},"信号复核只接收 holds、compare")
        edges={r["dst_in"] for r in rows if 0<r["dst_in"]<total}
        edges.update(r["dst_in"]+r["shift"] for r in rows if r["shift"] and 0<r["dst_in"]+r["shift"]<total)
        report["signals"]=scan(movie,dict(rules,cuts=sorted(edges)))
    if rhythm is not None:
        report["planned_rhythm"]=rhythm
    if heard is not None:
        require('lines' in spec,'须提供独立锁定的 lines')
        report.update(dialogue='按句对照，口型、表演与音色另核',
                      differences=compare(spec['lines'],heard,total))
    if sheet:
        (sheet/'index.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('video',type=Path)
    parser.add_argument('--sheets',type=Path)
    parser.add_argument('--heard',type=Path)
    args=parser.parse_args()
    try:
        result=inspect(read(args.plan),args.plan.resolve().parent,args.video.resolve(),
                       args.sheets,read(args.heard) if args.heard else None)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        sys.exit(1 if result['differences'] else 0)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,OSError) as exc:
        sys.exit(f'无法复核，{exc}')
