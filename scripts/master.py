"""Optional local finishing pass for an inspected SDR MP4. Writes to a new folder only."""
import json, os, math, subprocess, argparse
from pathlib import Path
from roughcut import span, number, require

def run(cmd,cwd=None):
    exe=os.getenv("CINE_"+cmd[0].upper()) or cmd[0]
    r=subprocess.run([exe,*cmd[1:]],stdin=subprocess.DEVNULL,cwd=cwd,capture_output=True,
                     encoding="utf-8",errors="replace")
    require(not r.returncode,r.stderr[-1200:])
    return r.stdout,r.stderr

def inspect(movie):
    data=json.loads(run(["ffprobe","-v","error","-show_streams","-of","json",str(movie)])[0])
    v=next(s for s in data["streams"] if s["codec_type"]=="video")
    require(v.get("color_transfer") not in ("smpte2084","arib-std-b67"),"HDR 请使用对应母版流程")
    return dict(seconds=float(v["duration"]),frames=int(v["nb_frames"]),size=[v["width"],v["height"]],
                audio=any(s["codec_type"]=="audio" for s in data["streams"]))

def stamp(t):
    sec,ms=divmod(round(t*1000),1000)
    return f"{sec//3600:02}:{sec//60%60:02}:{sec%60:02},{ms:03}"

def captions(cues,script,end):
    result=[]
    last=cursor=0
    for n,c in enumerate(cues,1):
        a,b=span(c["at"])
        t=c["text"]
        require(a>=last and b<=end+.001 and stamp(a)!=stamp(b),"字幕重叠、越界或过短")
        require(t.strip() and not any(k in t for k in ("\n","\r","{","}","<",">","\\")),"仅支持单行纯文本")
        pos=script.find(t,cursor)
        require(pos>=0,"字幕原文缺失或失序 "+t)
        cursor=pos+len(t)
        last=b
        result.append(f"{n}\n{stamp(a)} --> {stamp(b)}\n{t}\n")
    return "\n".join(result)

def measure(path,opts):
    report=run(["ffmpeg","-hide_banner","-i",str(path),"-map","0:a:0","-af",opts+":print_format=json","-f","null","-"])[1]
    doc=json.JSONDecoder().raw_decode(report[report.rindex("{"):])[0]
    return {k:float(doc[k]) for k in ["input_i","input_tp","input_lra","input_thresh","target_offset"]}

def master(path,spec,dest):
    path=path.resolve(strict=True)
    dest=dest.resolve()
    before=inspect(path)
    sub=captions(spec.get("cues",[]),spec.get("script",""),before["seconds"])
    vf=[]
    last=0
    for g in spec.get("match",[]):
        a,b=span(g["at"])
        require(last<=a and b<=before["seconds"]+.001,"校色区间重叠或越界")
        last=b
        y,c,s=map(number,g["eq"])
        require(-1<=y<=1 and 0<=c<=3 and 0<=s<=3,"亮度、对比或饱和度越界")
        vf.append(f"eq=brightness={y}:contrast={c}:saturation={s}:enable='gte(t,{a})*lt(t,{b})'")
    if spec.get("burn"):
        require(sub and spec["burn"] is True,"缺少烧录用的字幕")
        vf.append("subtitles=captions.srt:force_style='FontName=Microsoft YaHei,FontSize=16,MarginV=22,Outline=1'")
    cmd=["ffmpeg","-v","error","-n","-i",str(path),"-map","0:v:0","-map","0:a:0?"]
    cmd+=["-vf",",".join(vf),"-c:v","libx264","-crf","16","-pix_fmt","yuv420p"] if vf else ["-c:v","copy"]
    report={"before":before}
    if "lufs" in spec:
        goal,peak=number(spec["lufs"]),number(spec["peak"])
        require(before["audio"] and -70<=goal<=-5 and -9<=peak<=0,"声轨或目标无效")
        opts=f"loudnorm=I={goal}:TP={peak}:LRA=11"
        v=report["input"]=measure(path,opts)
        require(all(math.isfinite(i) for i in v.values()),"无有效响度，保留静音")
        af=opts+":linear=true:measured_I={input_i}:measured_TP={input_tp}:measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}".format(**v)
        cmd+=["-af",af,"-ar","48000","-c:a","aac","-b:a","192k"]
    else:
        cmd+=["-c:a","copy"]
    dest.mkdir(parents=True,exist_ok=False)
    if sub:
        (dest/"captions.srt").write_text(sub,encoding="utf-8")
    out=dest/"master.mp4"
    run(cmd+["-movflags","+faststart",str(out)],dest)
    after=report["after"]=inspect(out)
    issues=report["issues"]=[]
    if before!=after:
        issues.append("复核画幅、帧数、时长或声轨变化")
    if "lufs" in spec:
        m=report["output"]=measure(out,opts)
        require(all(math.isfinite(i) for i in m.values()),"输出响度不可用")
        if abs(m["input_i"]-goal)>.5 or m["input_tp"]>peak:
            issues.append("响度偏差超过 0.5 LU 或编码后真峰越界")
    (dest/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("movie","settings","out"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    r=master(a.movie,json.loads(a.settings.read_text(encoding="utf-8-sig")),a.out)
    print(json.dumps(r,ensure_ascii=False))
    if r["issues"]:
        raise SystemExit(1)
