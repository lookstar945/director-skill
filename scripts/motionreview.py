"""Flag near-static windows and create frame indexes for visual inspection. No remote calls."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile


def runs(values, threshold):
    result=[]
    for i,(t,v) in enumerate(values):
        if i and v<threshold:
            if result and result[-1]["last_frame"]==i-1:
                result[-1].update(last_frame=i,last_pts=t)
            else:
                result.append(dict(first_frame=i,last_frame=i,first_pts=t,last_pts=t))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("film",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--threshold",type=float,default=.2)
    p.add_argument("--window",nargs=2,type=float,metavar=("START","END"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--cuts",type=int,choices=range(1,81),metavar="N",
                   help="定位亮度突变，输出前 N 组接点对照，最多 80 组")
    args=p.parse_args()
    if not args.film.is_file() or not 0<args.threshold<=255:
        p.error("检查文件和阈值")
    if args.window:
        x,y=args.window
        if not (0<=x<y and math.isfinite(y)):
            p.error("无效时间窗")
    args.out.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(prefix="check-",dir=args.out))
    def ff(*params):
        subprocess.run([args.ffmpeg,"-nostdin","-v","error","-xerror","-i",
                        str(args.film.resolve()),"-map","0:v:0","-an",*params],check=True,cwd=dest)
    window=f"trim=start={x}:end={y}," if args.window else ""
    ff("-vf",window+"scale=160:284:flags=area,format=yuv420p,signalstats,"
        "metadata=print:key=lavfi.signalstats.YDIF:file=dif.txt","-f","null","-")
    values=[]
    for line in (dest/"dif.txt").read_text().splitlines():
        if line.startswith("frame:"):
            t=float(re.search(r"pts_time:\s*(\S+)",line).group(1))
        if "YDIF=" in line:
            values.append((t,float(line.split("=")[1])))
    if not values:
        p.error("无可检查画面")
    spans=runs(values,args.threshold)
    clusters=[]
    for n in range(0,len(values),24):
        group=values[n:n+24]
        count=sum(q[1]<args.threshold for q in group[1 if n==0 else 0:])
        if count>=3:
            clusters.append(dict(start=group[0][0],end=group[-1][0],suspect=count))
    if args.window:
        ff("-vf",window+"scale=180:240:force_original_aspect_ratio=decrease,"
            "pad=180:240:(ow-iw)/2:(oh-ih)/2,tile=8x6:padding=2,setpts=N/(FRAME_RATE*TB)","-q:v","2","frames-%04d.jpg")
        if len(list(dest.glob("frames-*.jpg")))!=math.ceil(len(values)/48):
            raise RuntimeError("帧表不完整，请核查 FFmpeg 版本")
    report=dict(source=str(args.film.resolve()),window=args.window,frames=len(values),
                threshold=args.threshold,near=sum(r["last_frame"]-r["first_frame"]+1 for r in spans),
                clusters=clusters,runs=spans,pts=[q[0] for q in values] if args.window else None,
                note="画面平均亮度差仅定位疑点，需区分静止表演、黑场、字卡与重复帧。帧号从本次窗口的0开始。")
    if args.cuts:
        import cutpoints
        peaks=cutpoints.locate(values)
        cutpoints.strips(values,peaks,ff,window,dest,args.cuts)
        report["cut_candidates"]=peaks
        print("突变候选",len(peaks),dest/"index.html")
    (dest/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(dest,report["frames"],report["near"],len(clusters))


if __name__=="__main__":
    main()


