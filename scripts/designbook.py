"""Build a private local reference board, or retrieve comparable observations. No uploads."""
import argparse
import json
import math
import os
from pathlib import Path
from urllib.parse import quote

KINDS = ("偏好", "原设", "实片", "方案")
FIELDS = ("engine", "version", "mode")


def local_url(base, name, dest):
    if not isinstance(name,str) or name.startswith(("//","\\")) or "://" in name:
        raise ValueError("请使用本地图片")
    p=(base/name).resolve()
    if not p.is_file() or p.suffix.lower() not in (".jpg",".png",".jpeg",".avif",".webp"):
        raise ValueError("缺少可用图片 "+name)
    try:
        return quote(Path(os.path.relpath(p,dest)).as_posix(),safe="/")
    except ValueError:
        return p.as_uri()


def read(path,dest,match=None):
    rows=json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows,list) or not rows:
        raise ValueError("需要非空记录列表")
    out=[]
    for item in rows:
        if not isinstance(item,dict) or item.get("kind") not in KINDS:
            raise ValueError("缺少记录类别")
        need=["title","group","seen","use","limit"]
        if item["kind"]=="实片":
            need.extend(["source","time",*FIELDS])
        if not all(isinstance(item.get(k),str) and item[k].strip() for k in need):
            raise ValueError("记录不完整 "+str(item.get("title","")))
        if match and (item["kind"]!="实片" or any(item[k]!=v or v in ("未知","待核","unknown")
                            for k,v in zip(FIELDS,match,strict=True))):
            continue
        rec={k:item[k] for k in need+["kind"]}
        rec["url"]=local_url(path.parent,item["image"],dest)
        focus=item.get("focus",[.5,.5,1])
        if (not isinstance(focus,list) or len(focus)!=3 or
            not all(type(v) in (int,float) and math.isfinite(v) for v in focus) or
            not 0<=focus[0]<=1 or not 0<=focus[1]<=1 or not 0<focus[2]<=1):
            raise ValueError("focus 填相对中心横坐标、纵坐标和观察窗口宽度")
        if "box" in item:
            box=item["box"]
            if ("focus" in item or "full_height" in item or not isinstance(box,list) or len(box)!=4
                    or not all(type(v) in (int,float) and 0<=v<=1 for v in box)
                    or box[0]>=box[2] or box[1]>=box[3]):
                raise ValueError("box 需左上右下相对坐标，不与 focus 或 full_height 并用")
            rec["box"]=box
        rec["full_height"]=item.get("full_height") is True
        rec["focus"]=focus
        out.append(rec)
    return out


def page(rows):
    if not rows:
        raise ValueError("没有同版本同模式的实片证据，不能推断能力")
    data=json.dumps(rows,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    return Path(__file__).with_name("designbook.html").read_text(encoding="utf-8-sig").replace("/*DATA*/",data)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("files",type=Path,nargs="+")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--match",nargs=3,metavar=("ENGINE","VERSION","MODE"))
    args=p.parse_args()
    try:
        if args.out.suffix.lower()!=".html":
            raise ValueError("请用新的 html 文件")
        content=page([r for f in args.files for r in read(f,args.out.resolve().parent,args.match)])
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8") as stream:
            stream.write(content)
        print(args.out.resolve())
    except (OSError,ValueError,TypeError) as e:
        p.error(str(e))
