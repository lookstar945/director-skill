"""Read a local director plan or timed still boards. No generation, rendering or job writes."""
import argparse
import json
import math
import os
from pathlib import Path
from urllib.parse import quote


def from_plan(plan, root):
    import director
    data, _, _ = director.compile_plan(plan, director.routes(plan))
    if not data.get("edit",{}).get("clips"):
        raise ValueError("工程没有剪辑顺序，不能按任务编号猜剧情。请用已确认剪点或 boards 排练")
    spec = director.timeline(data, None)
    pictures = [r for r in director.roughcut.plan(spec, root, False)[0] if r["track"] == "picture"]
    out = []
    for k, (c,r) in enumerate(zip(data["edit"]["clips"], pictures, strict=True)):
        key = c["asset"]
        job = data["jobs"][key]
        measured = spec.get("observed_spans", {}).get(key)
        spans = measured or job.get("spans", [])
        delta = r["dst_in"]-r["src_in"]
        left = pictures[k-1]["dst_out"] if k else 0
        right = pictures[k+1]["dst_in"] if k+1 < len(pictures) else r["dst_out"]
        if not spans:
            spans = [[r["src_in"], r["src_out"]]]
        for i, (start,end) in enumerate(spans):
            a,b = max(start,r["src_in"])+delta, min(end,r["src_out"])+delta
            if b-a < 1e-6:
                continue
            marks = [m for m in data.get("direction",{}).get("beats",[])
                     if m["asset"] == key and m["beat"] == i+1 and m.get("clip",c["id"]) == c["id"]]
            beats = job.get("beats", [])
            beat = beats[i] if i<len(beats) else {}
            clear = max(0.,min(b,right)-max(a,left))
            minimum = max([m.get("min_time",0) for m in marks], default=0)
            detail = " · ".join(m["id"] for m in marks) or " / ".join(
                ev[0] for ev in c.get("events",[]) if ev[1]+delta < b and ev[2]+delta > a)
            evidence = " ".join(m["proof"] for m in marks)
            if not evidence and beat.get("line"):
                evidence = f'{beat.get("speaker","")}「{beat["line"]}」'
            if not evidence and detail:
                evidence = "仅事件标记 · " + detail
            note = f'{c["id"]}　{key} / {i+1}　{detail}　' + ("实测区间" if measured else "计划区间")
            note += f'　独占画面 {clear:.2f} 秒'
            if minimum:
                note += f'　最低 {minimum:g} 秒　余量 {clear-minimum:+.2f} 秒'
            if b-a < end-start-1e-5:
                note += "　仅部分入剪，复核动作"
            out.append(dict(start=round(a,6),end=round(b,6),cue=evidence,note=note))
    return out, pictures[-1]["dst_out"]


def boards(doc, root, target):
    if not isinstance(doc,dict):
        raise ValueError("需要计划或 boards 对象")
    if "boards" not in doc:
        return from_plan(doc.get("plan",doc),root)
    out, t = [], 0.
    for item in doc["boards"]:
        duration = item.get("seconds")
        if type(duration) not in (int,float) or not math.isfinite(duration) or duration<=0:
            raise ValueError("每张画板需要有效正秒数")
        src = ""
        if item.get("image"):
            name = item["image"]
            if name.startswith(("//","\\\\")) or "://" in name:
                raise ValueError("只读本地图")
            path = (root/name).resolve()
            if not path.is_file() or path.suffix.lower() not in {".jpg",".jpeg",".png",".webp",".avif"}:
                raise ValueError("缺图或格式不支持 "+name)
            try:
                src = quote(Path(os.path.relpath(path,target)).as_posix(),safe="/")
            except ValueError:
                src = path.as_uri()
        if not src and not item.get("cue"):
            raise ValueError("无图时写出本拍可见或可听的 cue")
        out.append(dict(start=t,end=t+duration,image=src,cue=item.get("cue",""),note=item.get("note","")))
        t += duration
    if not out:
        raise ValueError("空画板")
    return out,t


def render(paths,target):
    shows=[]
    for path in paths:
        rows,total=boards(json.loads(path.read_text(encoding="utf-8-sig")),path.resolve().parent,target)
        shows.append(dict(rows=rows,total=total))
    payload=json.dumps(shows,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    template=Path(__file__).with_name("rehearse.html").read_text(encoding="utf-8-sig")
    return template.replace("/*DATA*/",payload)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("--compare",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if args.out.suffix.lower()!=".html":
        p.error("输出使用新的 .html 文件")
    try:
        page=render([f for f in (args.plan,args.compare) if f],args.out.resolve().parent)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as e:
        p.error(str(e))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf8") as f:
        f.write(page)
    print(args.out.resolve())


if __name__=="__main__":
    main()

