"""Read-only risk scan for legacy director plans. No model calls or project registration."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from promptcheck import words


def inspect(data):
    jobs=data["jobs"]
    checked={(b["asset"],b["beat"]) for b in data.get("direction",{}).get("beats",[])}
    for key,job in jobs.items():
        if job["kind"]!="video" or "file" in job:
            continue
        beats=job["beats"]
        text=job["prompt"].split("【逐镜演绎】")[-1].split("【全局约束】")[0]
        quoted=[m[1] for m in re.finditer(r'[“「『"]([^”」』"\n]+)[”」』"]',text)]
        registered=Counter(words(b["line"]) for b in beats if b.get("line"))
        unclear=[]
        if job.get("native"):
            for quote in quoted:
                phrase=words(quote)
                if not phrase:
                    continue
                if registered[phrase]:
                    registered[phrase]-=1
                else:
                    unclear.append(quote)
        yield dict(asset=key,beats=len(beats),unmatched_quotes=unclear,
                   declared_lines=sum(bool(b.get("line")) for b in beats),
                   explicit_reactions=sum(bool(b.get("reaction")) for b in beats),
                   proof_beats=sum((key,i+1) in checked for i in range(len(beats))),
                   check_cast=list(job.get("cast",{})))


def original_lines(data):
    """Compare quoted source utterances by count; keep signs, thoughts and stage notes for review."""
    script=data.get("script","")
    counts=Counter()
    for j in data["jobs"].values():
        if j["kind"]=="video":
            counts.update(words(b["line"]) for b in j.get("beats",[]) if b.get("line"))
        if j["kind"]=="voice" and j.get("track")!="reference":
            counts[words(j.get("prompt") or j.get("transcript") or "")]+=1
    missing=[]
    for m in re.finditer(r'[“「『"]([^”」』"\n]+)[”」』"]',script):
        key=words(m[1])
        if key and counts[key]:
            counts[key]-=1
        elif key:
            missing.append({"line":script.count("\n",0,m.start())+1,"quote":m[1]})
    return missing


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    p.add_argument("--source",action="store_true",help="核对顶层 script 中带引号的原文")
    args=p.parse_args()
    doc=json.loads(args.file.read_text(encoding="utf-8-sig"))
    data=doc.get("plan",doc)
    if args.source and not data.get("script"):
        p.error("未提供原稿 script，无法比对原句")
    print(json.dumps(original_lines(data) if args.source else list(inspect(data)),ensure_ascii=False,indent=2))

