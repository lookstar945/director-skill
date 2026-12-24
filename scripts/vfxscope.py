"""Read small SDR shot windows. Print per-frame regional RGB diagnostics as CSV.
The boxes are fixed in screen space. No tracking, HDR measurement or automated quality verdict.
"""
import argparse
import csv
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def region(s, size):
    try:
        name, coords = s.split("=", 1)
        x, y, w, h = map(float, coords.split(","))
        if name.strip() and 0 <= x < x+w <= 1.0000001 and 0 <= y < y+h <= 1.0000001:
            return name, (int(x*size), int(y*size), min(size, math.ceil((x+w)*size)),
                          min(size, math.ceil((y+h)*size)))
    except (ValueError, OverflowError):
        pass
    raise ValueError("区域用 name=x,y,width,height，基于画面左上角的 0–1 比例")


def measure(frame, rect, size):
    x,y,r,b = rect
    pixels = b"".join(frame[3*(i*size+x):3*(i*size+r)] for i in range(y,b))
    n = len(pixels)//3
    red,green,blue = (pixels[i::3] for i in range(3))
    mean = [round(sum(ch)/n, 2) for ch in (red,green,blue)]
    high = sum(max(rgb) >= 250 for rgb in zip(red,green,blue))
    white = sum(min(rgb) >= 245 for rgb in zip(red,green,blue))
    return mean + [round(high*100/n,3), round(white*100/n,3)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("film", type=Path)
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--window", nargs=2, required=True, type=float)
    p.add_argument("--box", action="append", help="example: rim=0.1,0.5,0.3,0.2")
    args = p.parse_args()
    start, stop = args.window
    if not args.film.is_file() or not (0 <= start < stop and math.isfinite(stop)):
        p.error("核对文件与时间窗")
    size = 160
    try:
        regions = [region(s,size) for s in (args.box or ["frame=0,0,1,1"])]
    except ValueError as e:
        p.error(str(e))
    if len(set(k for k,v in regions)) != len(regions):
        p.error("区域名重复")
    vf = (f"setpts=PTS-STARTPTS,trim=start={start}:end={stop},"
          f"scale={size}:{size}:flags=area,format=rgb24,showinfo")
    cmd = [args.ffmpeg, "-nostdin", "-nostats", "-xerror", "-i", str(args.film.resolve()),
           "-map","0:v:0","-an","-vf",vf,"-vsync","0","-f","rawvideo","pipe:1"]
    samples = []
    length = 3*size*size
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log) as proc:
            while True:
                frame = proc.stdout.read(length)
                if not frame:
                    break
                if len(frame) != length:
                    p.error("解码不完整")
                samples.append([measure(frame, rect, size) for _,rect in regions])
        log.seek(0)
        info = log.read()
        if proc.returncode:
            p.error(info[-900:].decode(errors="replace"))
        pts = re.findall(rb"Parsed_showinfo[^\n]*?\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*([-+eE.\d]+)", info)
    if not samples or len(samples) != len(pts):
        p.error("时间窗无帧或帧数与时间戳不符，请检查 FFmpeg 版本及输入时间")
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["time_s","region","avg_R","avg_G","avg_B","any250_pct","all245_pct"])
    for stamp, row in zip(pts,samples):
        for (name,_), values in zip(regions,row):
            out.writerow([float(stamp),name,*values])


if __name__ == "__main__":
    main()

