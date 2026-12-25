"""Build a private local reference board, or retrieve comparable observations. No uploads."""
import project_io
import argparse
from datetime import date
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
    rows=project_io.read(path)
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


def studies(query=""):
    path=Path(__file__).resolve().parents[1]/"assets"/"art-studies.json"
    rows=project_io.read(path)
    return [dict(r,kind="练习") for r in rows
            if all(term.casefold() in " ".join(r.values()).casefold() for term in query.split())]


def calendar_day(value):
    try:
        day=date.fromisoformat(value)
    except (TypeError,ValueError):
        raise ValueError("日期请填 YYYY-MM-DD") from None
    if value!=day.isoformat():
        raise ValueError("日期请填 YYYY-MM-DD")
    return day


def recall(files,scope,as_of=None):
    """Read project notes without copying local paths or interpreting pictures as votes."""
    if not scope.strip():
        raise ValueError("请指明适用范围")
    today=calendar_day(as_of) if as_of is not None else date.today()
    decisions={}
    result={k:[] for k in ("采用","避开","待核","撤回","参考","过期")}
    for path in files:
        rows=project_io.read(path)
        if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):
            raise ValueError("请提供项目记录数组")
        for r in rows:
            if r.get("scope")!=scope or r.get("kind") not in ("偏好","方案"):
                continue
            feedback=r["kind"]=="偏好"
            fields=["title","seen","use","limit","date","source"]
            fields+=["choice","decision"] if feedback else ["until"]
            if not all(isinstance(r.get(k),str) and r[k].strip() for k in fields):
                raise ValueError("缺少适用依据 "+str(r.get("title","")))
            day=calendar_day(r["date"])
            if day>today:
                continue
            note={k:r[k] for k in fields}
            if not feedback:
                end=calendar_day(r["until"])
                if end<day:
                    raise ValueError("参考复核日早于观察日")
                result["参考" if today<=end else "过期"].append(note)
                continue
            if r["decision"] not in ("采用","避开","撤回","待核"):
                raise ValueError("未知反馈")
            if r["decision"]=="待核":
                result["待核"].append(note)
                continue
            key=r["choice"].strip()
            last=decisions.get(key,[])
            if not last or last[0]["date"]<note["date"]:
                decisions[key]=[note]
            elif last[0]["date"]==note["date"] and note not in last:
                last.append(note)
    for same_day in decisions.values():
        # One choice has one concrete meaning. Ambiguous same-day revisions need review.
        verdicts={(r["decision"],r["use"],r["limit"]) for r in same_day}
        result[same_day[0]["decision"] if len(verdicts)==1 else "待核"].extend(same_day)
    return result


def page(rows):
    if not rows:
        raise ValueError("没有同版本同模式的实片证据，不能推断能力")
    data=json.dumps(rows,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    return Path(__file__).with_name("designbook.html").read_text(encoding="utf-8-sig").replace("/*DATA*/",data)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("files",type=Path,nargs="*")
    p.add_argument("--out",type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--match",nargs=3,metavar=("ENGINE","VERSION","MODE"))
    mode.add_argument("--studies",action="store_true",help="查看内置设计练习")
    mode.add_argument("--scope",help="读取本项目明确反馈与有日期的参考")
    p.add_argument("--find",help="筛选练习，多个词用空格隔开")
    p.add_argument("--as-of",help="按指定日期回看项目反馈")
    args=p.parse_args()
    try:
        if args.as_of is not None and args.scope is None:
            p.error("--as-of 仅供 --scope 使用")
        if args.find is not None and not args.studies:
            p.error("--find 仅供 --studies 使用")
        if args.studies and args.files:
            p.error("练习与项目记录分别查看")
        if not args.studies and not args.files:
            p.error("请指定项目记录或 --studies")
        if args.scope is not None:
            if args.out:
                p.error("项目反馈直接返回文字，不生成网页")
            print(json.dumps(recall(args.files,args.scope,args.as_of),ensure_ascii=False,indent=2))
            raise SystemExit(0)
        if args.studies:
            rows=studies(args.find or "")
            if not rows:
                p.error("无匹配练习，试试更短的关键词")
            if not args.out:
                print(json.dumps(rows,ensure_ascii=False,indent=2))
                raise SystemExit(0)
        elif args.out:
            rows=[r for f in args.files for r in read(f,args.out.resolve().parent,args.match)]
        else:
            p.error("图片对照需要 --out")
        if args.out.suffix.lower()!=".html":
            raise ValueError("请用新的 html 文件")
        content=page(rows)
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8") as stream:
            stream.write(content)
        print(args.out.resolve())
    except (OSError,ValueError,TypeError) as e:
        p.error(str(e))
