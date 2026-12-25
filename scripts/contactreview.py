"""Local, timestamp-accurate contact review. Images and mixed-track levels, no sound output."""
import project_io
import argparse
import base64
import hashlib
from html import escape as h
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from roughcut import require, label, number, span


def binary():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError,RuntimeError):
        require(shutil.which("ffmpeg"),"需要本机 FFmpeg 或 imageio_ffmpeg")
        return "ffmpeg"


def fingerprint(path):
    with path.open("rb") as stream:
        sha=hashlib.sha256()
        for block in iter(lambda:stream.read(1048576),b""):
            sha.update(block)
        return sha.hexdigest()


def run(ff,source,*args):
    proc=subprocess.run([ff,"-nostdin","-hide_banner","-nostats","-xerror","-i",str(source.resolve()),*args],
                        stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    if proc.returncode and "-fps_mode" in args and b"Unrecognized option 'fps_mode'" in proc.stderr:
        args=[{"-fps_mode":"-vsync","passthrough":"0","showinfo=checksum=0":"showinfo"}.get(v,v) for v in args]
        return run(ff,source,*args)
    if proc.returncode:
        raise ValueError("本地媒体解码失败，请检查轨道和 FFmpeg 版本")
    return proc.stderr.decode("utf8","replace")


def index(ff,source):
    log=run(ff,source,"-map","0:v:0","-an","-vf","showinfo=checksum=0","-fps_mode","passthrough","-f","null","-")
    frames=re.findall(r"Parsed_showinfo_\d+ @ [^\]]+\]\s+n:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:(\S+)",log)
    tb=re.search(r"config in time_base:\s*(\d+)/(\d+)",log)
    require(frames and tb,"无法读取逐帧时间")
    num,den=map(int,tb.groups())
    ticks=[int(x[1]) for x in frames]
    require(all(int(x[0])==i for i,x in enumerate(frames)) and
            all(a<b for a,b in zip(ticks,ticks[1:])),"时间戳不连续或重复，先复核源文件")
    pts=[(v-ticks[0])*num/den for v in ticks]
    levels=[]
    if re.search(r"Stream #0:\d+.*Audio:",log):
        s=run(ff,source,"-map","0:a:0","-vn","-af","aresample=16000,asetnsamples=n=320:p=0,"
              "astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=RMS_level,"
              "ametadata=print:key=lavfi.astats.Overall.RMS_level","-f","null","-")
        for t,rms in re.findall(r"frame:\d+\s+pts:\s*(-?\d+)\s+pts_time:[^\n]+\n[^\n]*?Overall.RMS_level=([^\s]+)",s):
            if math.isfinite(float(rms)):
                levels.append((int(t)/16000-ticks[0]*num/den,float(rms)))
    return pts,levels


def selection(ids):
    groups=[]
    for i in ids:
        if groups and groups[-1][1]+1==i:
            groups[-1][1]=i
        else:
            groups.append([i,i])
    return "+".join(f"between(n\\,{a}\\,{b})" if a!=b else f"eq(n\\,{a})" for a,b in groups)


def extract(ff,source,ids,crop=None):
    region=""
    if crop is not None:
        x,y,w,height=crop
        require(all(type(n) is int and n>=0 for n in crop) and min(w,height)>0,"局部范围无效")
        region=f",crop={w}:{height}:{x}:{y}:exact=1"
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        result={}
        for offset in range(0,len(ids),64):
            group=ids[offset:offset+64]
            expr=selection(group)
            run(ff,source,"-map","0:v:0","-an","-vf","select="+expr+region+
                ",scale=480:360:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                "-frames:v",str(len(group)),"-fps_mode","passthrough","-q:v","3","-y",str(root/"f%05d.jpg"))
            paths=sorted(root.glob("f*.jpg"))
            require(len(paths)==len(group),"选帧数与实取数不符")
            for i,path in zip(group,paths):
                result[i]=base64.b64encode(path.read_bytes()).decode()
                path.unlink()
        return result


def assess(notes,sha,pts,levels,targets=None):
    require(notes.get("sha256")==sha,"观察记录与视频版本不符")
    obs=notes.get("observations")
    require(isinstance(obs,list) and obs,"缺实际观察")
    table={}
    for x in obs:
        k=x.get("id")
        i=x.get("frame")
        require(label(k) and k not in table and label(x.get("note")),"缺独立观察编号或说明")
        require(type(i) is int and 0<=i<len(pts),k+" 帧号越界")
        require(x.get("status") in ("seen","unclear","missing","different"),k+" 请明确观察状态")
        item=dict(x,seconds=pts[i])
        if "goal" in x:
            require(targets is not None and x["goal"] in targets,k+" 计划无对应复看点")
            item["planned"]=targets[x["goal"]]
        candidates=[(rms,t) for t,rms in levels if abs(t+.01-pts[i])<=.12]
        if candidates:
            rms,t=max(candidates)
            item["mix"]=dict(start=round(t,6),rms=round(rms,2))
        table[k]=item
    links=[]
    for q in notes.get("links",[]):
        a,b=q["from"],q["to"]
        require(a in table and b in table and a!=b,"事件引用无效")
        lo=number(q.get("min",0))
        hi=number(q["max"]) if "max" in q else None
        require(hi is None or hi>=lo,"时间上下限倒置")
        delta=table[b]["seconds"]-table[a]["seconds"]
        clear=table[a]["status"]==table[b]["status"]=="seen"
        status=("需看片确认" if not clear else "早于设定" if delta<lo-1e-7 else
                "晚于设定" if hi is not None and delta>hi+1e-7 else
                "仅测间隔" if "min" not in q and "max" not in q else "在声明范围内")
        links.append(dict(q,seconds=round(delta,6) if clear else None,status=status))
    holds=[]
    for name,check in notes.get("holds",{}).items():
        require(label(name) and isinstance(check,dict) and set(check)=={"start","held","break","tail"},
                "持续动作需起点、仍维持、打断、余波")
        ids=[check[k] for k in ("start","held","break","tail")]
        require(all(label(k) and k in table for k in ids) and len(set(ids))==4,name+" 观察点缺失或重复")
        points=[table[k] for k in ids]
        bad=next((x for x in points if x["status"]!="seen"),None)
        times=[x["seconds"] for x in points]
        if bad:
            status="待复核 · "+bad["id"]
        elif not times[0]<=times[1]<times[2]<=times[3]:
            status="先后冲突"
        else:
            status="四点顺序成立，需连看中间过程"
        holds.append(dict(name=name,ids=ids,status=status))
    report=dict(sha256=sha,frames=len(pts),observations=list(table.values()),links=links,holds=holds)
    if "rhythm" in notes:
        import rhythm
        report["rhythm"]=rhythm.evaluate(notes["rhythm"],table)
    return report


def page(report,images,title):
    names={"seen":"可见","unclear":"看不清","different":"与预期不同","missing":"未见"}
    out=['<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
         '<style>body{max-width:1100px;margin:auto;padding:3%;font:16px/1.6 system-ui;color:#162e30;background:#f5f2ea}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:16px}article{padding:14px;background:white;border-radius:8px}img{width:100%;height:auto}small{color:#516967}b{color:#923617}</style>',
         '<title>'+h(title)+'</title><h1>'+h(title)+'</h1>',
         '<p>帧号从 0 起，秒数相对首帧。观察为人工记录。灰字是邻近 ±120 毫秒内最响的 20 毫秒混音窗口，只作实听定位，不判定声源或同步。</p>']
    if report.get("crop"):
        out.append("<p>画面局部，左、上、宽、高（像素）　"+h(str(report["crop"]))+"</p>")
    if report.get("rhythm"):
        out.append("<h2>动作节奏</h2><p>依次列出起动到峰值、峰值到反馈、反馈到余势的实测间隔。只复核已标记的点和区间，仍须连看中间动作。</p>")
    for row in report.get("rhythm",[]):
        intervals=" / ".join(f"{g:.3f} 秒" for g in row["gaps"]) if row["gaps"] else "待复看"
        out.append("<p><b>"+h(row["name"])+"</b>　"+h(row["status"])+"<br>"+
                   " → ".join(map(h,row["ids"]))+"<br>"+intervals+"</p>")
    for row in report["holds"]:
        out.append("<p><b>"+h(row["name"])+"</b>　"+h(row["status"])+"<br>"+
                   " → ".join(h(k) for k in row["ids"])+"</p>")
    for q in report["links"]:
        delta="待核" if q["seconds"] is None else f'{q["seconds"]:+.3f} 秒'
        out.append(f'<p>{h(q["from"])} → {h(q["to"])}　<b>{delta}</b>　{q["status"]}</p>')
    out.append("<section>")
    for x in report["observations"]:
        i=x["frame"]
        out.append(f'<article><img alt="帧 {i}" src="data:image/jpeg;base64,{images[i]}"><div>#{i}　{x["seconds"]:.4f} 秒　{names[x["status"]]}</div>')
        out.append(f'<b>{h(x["id"])}</b>　{h(x["note"])}')
        if "planned" in x:
            out.append('<p>计划　'+h(x["planned"])+'</p>')
        if "mix" in x:
            m=x["mix"]
            out.append(f'<br><small>混音 {m["start"]:.3f} 秒起　{m["rms"]:.1f} dBFS</small>')
        out.append('</article>')
    out.append("</section></html>")
    return "".join(out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("film",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--ffmpeg")
    parser.add_argument("--crop",nargs=4,type=int,metavar=("X","Y","WIDTH","HEIGHT"))
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--window",type=float,nargs=2)
    mode.add_argument("--notes",type=Path)
    args=parser.parse_args()
    try:
        src=args.film.resolve(strict=True)
        sha=fingerprint(src)
        ff=args.ffmpeg or binary()
        pts,levels=index(ff,src)
        goals=None
        if args.plan:
            import director
            p=director.read(args.plan)
            p=p.get("plan",p)
            data=director.compile_plan(p,director.routes(p))[0]
            goals={k:v["cue"] for k,v in data.get("flow",{}).items() if "cue" in v}
        if args.notes:
            notes=project_io.read(args.notes)
        else:
            a,b=span(args.window)
            notes=dict(sha256=sha,observations=[dict(id=str(i),frame=i,note="待看片",status="unclear")
                                                for i,t in enumerate(pts) if a<=t<b])
        report=assess(notes,sha,pts,levels,goals)
        images=extract(ff,src,sorted({x["frame"] for x in report["observations"]}),args.crop)
        if args.crop:
            report["crop"]=args.crop
        require(fingerprint(src)==sha,"复看期间媒体已变更")
        args.out.mkdir(parents=True,exist_ok=True)
        folder=Path(tempfile.mkdtemp(prefix="contact-",dir=args.out))
        for f,obj in [("report",report),("notes",notes)]:
            (folder/(f+".json")).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
        (folder/"index.html").write_text(page(report,images,src.stem),encoding="utf8")
        print(folder)
    except (OSError,KeyError,TypeError,ValueError,ImportError,AttributeError) as error:
        parser.error(str(error))


if __name__=="__main__":
    main()
