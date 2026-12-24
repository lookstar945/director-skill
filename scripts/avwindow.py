"""Join local SDR patch measurements with stereo RMS windows, without scoring sync."""
import argparse
import array
import csv
import io
import json
import math
from pathlib import Path
import subprocess
import sys


def envelope(path,a,b):
    streams=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(path)]))["streams"]
    def start(kind):
        x=next(t for t in streams if t["codec_type"]==kind)
        return float(x["start_time"])
    offset=start("audio")-start("video")
    out=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(path),"-map","0:a:0",
        "-af",f"asetpts=PTS-STARTPTS,aresample=16000,atrim=start={max(0,a-offset)}:end={max(0,b-offset)}",
        "-ac","2","-f","s16le","-"])
    samples=array.array("h",out)
    if sys.byteorder!="little":
        samples.byteswap()
    levels=[]
    for i in range(0,len(samples),1600):
        part=samples[i:i+1600]
        power=sum(t*t for t in part)/len(part)
        levels.append(round(10*math.log10(power/(32768**2)),2) if power else "-inf")
    return max(offset,a),levels


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("film",type=Path)
    p.add_argument("--window",nargs=2,type=float,required=True)
    p.add_argument("--box",action="append",required=True)
    args=p.parse_args()
    a,b=args.window
    path=args.film.resolve()
    if not path.is_file() or not 0<=a<b or b-a>60 or not math.isfinite(b):
        p.error("检查本地视频和窗口，单次限60秒")
    cmd=[sys.executable,"-B","-X","utf8",str(Path(__file__).with_name("vfxscope.py")),str(path),
         "--window",str(a),str(b)]
    for box in args.box:
        cmd+=["--box",box]
    rgb=csv.reader(io.StringIO(subprocess.check_output(cmd).decode("utf8")))
    try:
        first,levels=envelope(path,a,b)
    except (KeyError,ValueError,StopIteration):
        p.error("需要有明确起始时间的音视频轨")
    out=csv.writer(sys.stdout,lineterminator="\n")
    out.writerow(next(rgb)+["audio_start_s","mix_dBFS"])
    for row in rgb:
        i=math.floor((float(row[0])-first)*20+.000001)
        out.writerow(row+([round(first+i/20,5),levels[i]] if 0<=i<len(levels) else ["",""]))


if __name__=="__main__":
    main()
