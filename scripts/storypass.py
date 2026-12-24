"""Rehearse selected story turns against actual timed shot text. Never submits anything."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

import promptcheck
from roughcut import require, label, number


def board(text):
    # Do not silently include alternatives, captions or the edit brief.
    main = [s for s,extra,_ in promptcheck.submissions(text)
            if not extra and "【逐镜演绎】" in s]
    require(main, "找不到标有【逐镜演绎】的主稿")
    return {f"S{i:02}":body for i,body in enumerate(main,1)}


def sources(data):
    jobs = data.get("plan",data)["jobs"]
    return {k:j["prompt"] for k,j in jobs.items()
            if j.get("kind")=="video" and isinstance(j.get("prompt"),str)}


def shots(order, prompts):
    require(isinstance(order,list) and order and all(map(label,order))
            and len(order)==len(set(order)), "按放映顺序选取不重复的主稿编号")
    result = {}
    for asset in order:
        require(asset in prompts, "找不到逐镜稿 "+asset)
        body = prompts[asset]
        require(body.count("【逐镜演绎】")==1,asset+" 需一份独立逐镜正文")
        body = body.split("【逐镜演绎】")[1].split("【全局约束】")[0].strip()
        markers = list(promptcheck.SHOT.finditer(body))
        require(markers and markers[0].start()==0, asset+" 缺镜头号或有未归属文字")
        end = 0
        for i,m in enumerate(markers):
            key = asset+"/"+str(i+1)
            chunk = body[m.start():markers[i+1].start() if i+1<len(markers) else None]
            match = promptcheck.RANGE.match(chunk)
            require(match and int(re.search(r"\d+",m[0])[0])==i+1 and not re.search("前段|后段",m[0]),
                    key+" 需从 1 连续编号并标明起止秒，分段稿请先在工作副本拆开")
            a,b = map(float,match.groups())
            require(a==end and number(b)>a and label(chunk[match.end():]),key+" 计时不连续或缺正文")
            result[key] = {"start":a,"end":b,"body":chunk[match.end():].strip()}
            end = b
    return result


def check_keys(obj,allowed):
    require(isinstance(obj,dict) and set(obj)<=set(allowed.split()),"有未知字段，允许 "+allowed)


def audit(spec,prompts):
    check_keys(spec,"title order arcs marks clocks")
    require(label(spec["title"]),"缺排练名称")
    table = shots(spec["order"],prompts)
    require(isinstance(spec["marks"],dict) and spec["marks"] and
            isinstance(spec["arcs"],list) and spec["arcs"],"需列出原意和对应镜头证据")
    notes,positions,marks,arcs = [],{},{},[]
    seq = list(table)
    for name,mark in spec["marks"].items():
        check_keys(mark,"shot text first")
        key,text = mark["shot"],mark["text"]
        require(label(name) and label(key) and label(text),"缺证据名、镜号或原句")
        start = -1
        if key not in table:
            notes.append(name+" 找不到指定镜 "+key)
        else:
            body = table[key]["body"]
            if body.count(text)!=1:
                notes.append(name+" 在 "+key+" 缺失或不唯一，请核逐镜原文")
            else:
                start = body.index(text)
                positions[name] = (seq.index(key),start,start+len(text))
        marks[name] = dict(shot=key,text=text,found=start>=0)
        if "first" in mark:
            clue = mark["first"]
            require(label(clue) and clue in text, name+" 首次揭示词须在证据中")
            if start>=0:
                earlier = [k for k in seq[:seq.index(key)] if clue in table[k]["body"]]
                if clue in table[key]["body"][:start]:
                    earlier.append(key)
                if earlier:
                    notes.append(name+" 揭示词提前见于 "+ "、".join(earlier))
    used = set()
    for arc in spec["arcs"]:
        check_keys(arc,"question turn path")
        title,path = arc["question"],arc["path"]
        require(label(title) and label(arc["turn"]) and isinstance(path,list) and len(path)>=2 and
                all(map(label,path)) and len(path)==len(set(path)), "需问题、变化和至少两处独立证据")
        used.update(path)
        last = None
        for name in path:
            if name not in marks:
                notes.append(title+" 缺少不可省的环节 "+name)
            if name not in positions:
                continue
            index,left,right = positions[name]
            if last is not None and (index,left)<last:
                notes.append(title+" 证据逆序或重用 "+name)
            last = index,right
        arcs.append(arc)
    require(not set(marks)-used,"有未被任何问题引用的证据 "+str(sorted(set(marks)-used)))
    clocks = []
    require(isinstance(spec.get("clocks",{}),dict),"clocks 应按镜号登记")
    for key,clock in spec.get("clocks",{}).items():
        require(key in table and isinstance(clock,list) and clock, "镜号不存在或没有排演阶段 "+key)
        shot = table[key]
        spoken = re.findall(r'“([^”\n]+)”',shot["body"])
        lines = Counter(spoken)
        queued = []
        required = 0
        groups = []
        for phase in clock:
            require(isinstance(phase,list) and phase,key+" 每一阶段需列同步事项")
            longest = 0
            same_time = []
            for task in phase:
                check_keys(task,"what seconds line")
                dt = number(task["seconds"])
                require(label(task["what"]) and dt>0,key+" 事项或秒数无效")
                longest = max(longest,dt)
                if "line" in task:
                    q = task["line"]
                    require(label(q),key+" 台词不可为空")
                    if lines[q]<=0:
                        notes.append(key+" 此处没有足够次数的原句 "+q)
                    lines[q]-=1
                    same_time.append(q)
            queued.append(same_time)
            required+=longest
            groups.append(dict(tasks=phase,duration=longest))
        for q,count in lines.items():
            if count>0:
                notes.append(key+" 引号内容未排入，请区分对白与引用 "+q+" ×"+str(count))
        if not any(lines.values()):
            cursor = 0
            for group in queued:
                if Counter(spoken[cursor:cursor+len(group)])!=Counter(group):
                    notes.append(key+" 排演对白先后与正文不同")
                    break
                cursor+=len(group)
        available = round(shot["end"]-shot["start"],6)
        delta = round(available-required,6)
        if delta<0:
            notes.append(key+" 当前排法少 "+str(-delta)+" 秒")
        clocks.append(dict(shot=key,groups=groups,required=round(required,6),available=available,delta=delta))
    return dict(title=spec["title"],arcs=arcs,marks=marks,clocks=clocks,
                shots=len(table),notes=notes,excerpts={k:table[k] for k in seq
                if k in spec.get("clocks",{}) or any(k==m["shot"] for m in marks.values())})


def page(result):
    data=json.dumps(result,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    return Path(__file__).with_suffix(".html").read_text(encoding="utf8").replace("/*DATA*/",data)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief",type=Path)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan",type=Path)
    source.add_argument("--board",type=Path)
    parser.add_argument("--out",type=Path)
    a=parser.parse_args()
    try:
        prompts = (sources(json.loads(a.plan.read_text(encoding="utf-8-sig"))) if a.plan
                   else board(a.board.read_text(encoding="utf-8-sig")))
        report=audit(json.loads(a.brief.read_text(encoding="utf-8-sig")),prompts)
        if a.out:
            require(a.out.suffix.lower()==".html","请使用新 HTML 文件名")
            html=page(report)
            a.out.parent.mkdir(parents=True,exist_ok=True)
            with a.out.open("x",encoding="utf8") as f:
                f.write(html)
        print(json.dumps(dict(shots=report["shots"],anchors=len(report["marks"]),
                              clocks=len(report["clocks"]),notes=report["notes"]),ensure_ascii=False,indent=2))
        return int(bool(report["notes"]))
    except (KeyError,TypeError,ValueError,OSError,AttributeError,OverflowError,IndexError) as e:
        print("无法排练",e,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
