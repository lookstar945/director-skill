"""Compare aligned local media windows. Inputs are originals, never an assurance of similarity."""
import argparse, json, statistics, subprocess
from html import escape
from pathlib import Path
from reverse import digest, write
from director import read
from roughcut import require, label, span
from avwindow import envelope

def ff(*args):
    return subprocess.check_output(["ffmpeg","-nostdin","-v","error","-n","-protocol_whitelist","file,pipe",*map(str,args)])

def meta(f):
    require(f.is_file() and f.suffix.lower() in {'.mp4','.webm','.mov','.avi','.mkv','.m4v','.mpg','.mpeg'},"请选择本地视频")
    raw=json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-show_streams","-show_format","-of","json",str(f)]))
    v=next((s for s in raw["streams"] if s["codec_type"]=="video"),None)
    require(v,"缺视频")
    return dict(file=f.name,sha256=digest(f),duration=float(v.get("duration") or raw["format"]["duration"]),
                width=v["width"],height=v["height"],audio=any(s["codec_type"]=="audio" for s in raw["streams"]))

def describe(raw):
    size=48*32*3
    require(raw and not len(raw)%size,"窗口太短或缺视频帧")
    frames=[raw[n:n+size] for n in range(0,len(raw),size)]
    def mean(x):return round(statistics.fmean(x),1)
    rgb=[mean(raw[i::3]) for i in range(3)]
    lum=[mean(.213*r+.715*g+.072*b for r,g,b in zip(f[::3],f[1::3],f[2::3])) for f in frames]
    motion=[mean(abs(i-j) for i,j in zip(a,b)) for a,b in zip(frames,frames[1:])]
    return dict(mean_rgb=rgb,luma=lum,frame_difference=motion)

def sample(f,m,times,dest):
    a,b=span(times)
    require(b<=m["duration"]+.002 and .25<=b-a<=60,"窗口越界或超出 0.25–60 秒")
    args=["-ss",a,"-i",f,"-t",round(b-a,6)]
    ff(*args,"-map","0:v:0","-map","0:a:0?","-vf","scale=trunc(min(720\\,iw)/2)*2:-2",
       "-c:v","libx264","-crf","20","-pix_fmt","yuv420p","-c:a","aac","-movflags","+faststart",dest)
    # Trim before fps so one side cannot borrow frames from the following scene.
    raw=ff(*args,"-map","0:v:0","-an","-vf",f"trim=duration={b-a:.6f},fps=4,scale=48:32:flags=area",
           "-pix_fmt","rgb24","-f","rawvideo","-")
    ff("-i",dest,"-frames:v","1","-q:v","3",dest.with_suffix(".jpg"))
    item=dict(at=[a,b],clip=dest.name,poster=dest.with_suffix(".jpg").name,**describe(raw))
    if m["audio"]:
        try:
            base,levels=envelope(f,a,b)
            item.update(audio_start=base,mix_dbfs=levels)
        except (KeyError,ValueError,StopIteration):
            item["audio_unavailable"]="音轨起点待核"
    return item

def validate(spec,meta):
    require(spec.get("matches"),"缺配对窗口，先复核剪辑单与关键动作，不按总时长硬拆")
    require(spec.get("hashes")==[x["sha256"] for x in meta],"输入视频与对照表不符，按参考、实片顺序检查摘要")
    seen=set()
    for m in spec["matches"]:
        require(label(m["id"]) and m["id"] not in seen,"配对编号缺失或重复")
        seen.add(m["id"])
        for k,info in zip(("reference","candidate"),meta):
            a,b=span(m[k])
            require(.25<=b-a<=60 and b<=info["duration"]+.002,m["id"]+" 窗口越界或超出 0.25–60 秒")
        for k in ("keep","change","question"):
            require(label(m.get(k)),m["id"]+" 需写明保留、替换和复核点")
    return spec["matches"]

def spark(values,a,b,color):
    if not values:return "无可测窗口"
    nums=[a if x=="-inf" else float(x) for x in values]
    points=" ".join(f"{i*300/max(1,len(nums)-1):.2f},{40-39*max(0,min(1,(x-a)/(b-a))):.2f}" for i,x in enumerate(nums))
    return f'<svg viewBox="0 0 300 42"><polyline points="{points}" stroke="{color}" stroke-width="1.6" fill="none"/></svg>'

def card(tag,d,m):
    color="#%02x%02x%02x"%tuple(round(x) for x in d["mean_rgb"])
    return f"""<article><h3>{tag}　{d['at'][0]:.3f} – {d['at'][1]:.3f} s</h3>
    <video preload="metadata" poster="{d['poster']}" controls src="{d['clip']}"></video>
    <p><i style="background:{color}"></i> 均色 RGB {d['mean_rgb']} · 原片 {m['width']} × {m['height']}</p>
    亮度近似 · 4 Hz {spark(d['luma'],0,255,'#ffc078')}
    帧间颜色变化 · 4 Hz {spark(d['frame_difference'],0,255,'#81ded3')}
    混音电平 · −60 至 0 dBFS {spark(d.get('mix_dbfs',[]),-60,0,'#beafff') if m['audio'] else '无音轨'}
    </article>"""

HEAD="""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>逐段对照片</title>
<style>body{max-width:1120px;margin:3vw auto;padding:0 3vw;background:#10161e;color:#f2ede2;font:16px/1.62 system-ui}
section{display:grid;grid-template-columns:1fr 1fr;gap:18px}article{padding:16px;background:#1c2732;border-radius:10px;min-width:0}
video{width:100%;height:clamp(180px,26vw,330px);background:#080d10}svg{display:block;width:100%;background:#121d25;margin:5px 0 14px}
h2{border-top:1px solid #465363;padding-top:20px}h3{margin:0 0 12px;color:#8ce1d6}p{color:#bbcad4}b{color:#ffca8b}
i{display:inline-block;width:24px;height:16px;vertical-align:middle}@media(max-width:720px){section{grid-template-columns:1fr}}</style>
<h1>逐段对照片</h1><p>本地转码预览 · 逐侧原速播放。横轴各自铺满本段，请按时间码对齐。曲线来自原片抽样，电平按 50 毫秒分窗，延迟音轨以 JSON 起点为准。帧差也可能来自光变或切镜。未判定身份、演技、对白、画风或还原度。</p>"""

def render(files,spec,out):
    info=list(map(meta,files))
    matches=validate(spec,info)
    out.mkdir(parents=True,exist_ok=False)
    page=[HEAD]
    report=dict(sources=info,pairs=[])
    for n,m in enumerate(matches,1):
        page.append(f"<h2>{n:02d}　{escape(m['id'])}</h2><p>保留　{escape(m['keep'])}<br>允许变化　{escape(m['change'])}</p><b>{escape(m['question'])}</b><section>")
        row=dict(id=m["id"],keep=m["keep"],change=m["change"],question=m["question"],verified=False)
        for k,tag,f,inf in zip(("reference","candidate"),("参考","实片"),files,info):
            row[k]=sample(f,inf,m[k],out/f"{n:03d}-{k}.mp4")
            page.append(card(tag,row[k],inf))
        report["pairs"].append(row)
        page.append("""</section><button onclick="together(this)">静音并排重播</button> <button onclick="stopBoth(this.previousElementSibling)">暂停并恢复原声</button>""")
    require([digest(f) for f in files]==spec["hashes"],"分析期间输入已变")
    page.append("""<style>button{margin-top:12px;border:1px solid #58838a;background:#163338;color:#bbe4e0;padding:10px;font:inherit;cursor:pointer;border-radius:8px}</style>
    <script>
    function stopBoth(b){for(const v of b.previousElementSibling.querySelectorAll('video')){v.pause();if(v.dataset.old!==undefined){v.muted=v.dataset.old==='true';delete v.dataset.old}}}
    function together(b){for(const v of b.previousElementSibling.querySelectorAll('video')){if(v.dataset.old===undefined)v.dataset.old=String(v.muted);v.muted=true;v.currentTime=0;v.play()}}
    </script>""")
    write(out/"metrics.json",report)
    (out/"index.html").write_text("".join(page)+"</html>",encoding="utf8")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("mapping",nargs="?",type=Path)
    p.add_argument("output",nargs="?",type=Path)
    a=p.parse_args()
    try:
        files=[a.reference.resolve(strict=True),a.candidate.resolve(strict=True)]
        if a.mapping is None and a.output is None:
            print(json.dumps(list(map(meta,files)),ensure_ascii=False))
        else:
            require(a.mapping and a.output,"须同时提供配对表和新输出目录")
            render(files,read(a.mapping),a.output)
    except (ValueError,KeyError,OSError,TypeError,subprocess.CalledProcessError) as exc:
        p.error(str(exc))
