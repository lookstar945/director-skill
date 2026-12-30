"""Read-only comparison of two user-selected SDR reference patches."""
from pathlib import Path
import argparse
import json
import math
import statistics
import framepick
from roughcut import require


def measure(raw,box):
    w,h=framepick.W,framepick.H
    require(len(raw)==w*h*3,"解码没有得到单帧")
    x,y,right,bottom=box
    require(0<=x<right<=1 and 0<=y<bottom<=1,"区域使用归一化左、上、右、下坐标")
    pixels=[raw[i:i+3] for i in range(0,len(raw),3)
            if x<=(i//3%w+.5)/w<right and y<=(i//3//w+.5)/h<bottom]
    require(len(pixels)>=16,"有效采样太小，放大同一物体区域或改为目验")
    brightness=sorted((.2126*r+.7152*g+.0722*b) for r,g,b in pixels)
    values=[brightness[round((len(pixels)-1)*q)] for q in (.1,.5,.9)]
    values.extend([statistics.median(r-g for r,g,b in pixels),
                   statistics.median(b-g for r,g,b in pixels),
                   statistics.median(max(p)-min(p) for p in pixels)])
    return dict(zip(["亮度P10","亮度P50","亮度P90","红减绿","蓝减绿","通道跨度"],
                    [round(v,2) for v in values]))


def read(file,at,box):
    path=Path(file).resolve(strict=True)
    require(path.is_file() and math.isfinite(at) and at>=0,"需要本地文件与非负采样秒数")
    times,raw=framepick.decode(path,(at,at+1),None,limit=1,rgb=True)
    require(len(times)==1,"未取到采样时刻，请检查时长")
    return {"文件":path.name,"实际秒":times[0],"区域":box,"数值":measure(raw,box)}


def compare(a,b):
    return {"参考":a,"待查":b,"待查减参考":{k:round(b["数值"][k]-v,2) for k,v in a["数值"].items()},
            "限制":"仅代表缩小后 SDR 画面区域，不推断色温或合格与否。复核光源、景别、反射与解码。"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("a","b"):
        p.add_argument(name)
        p.add_argument("--"+name+"-time",type=float,default=0)
        p.add_argument("--"+name+"-box",type=float,nargs=4,required=True)
    args=p.parse_args()
    try:
        print(json.dumps(compare(read(args.a,args.a_time,args.a_box),read(args.b,args.b_time,args.b_box)),
                         ensure_ascii=False,indent=2))
    except (ValueError,OSError) as exc:
        p.error(str(exc))
