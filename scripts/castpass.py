"""Local cast rehearsal and take comparison. Observations are human annotations."""
import argparse
import base64
from collections import Counter
import json
from pathlib import Path
import re
import sys

from roughcut import require, label, number, span
from storypass import board, sources, shots, check_keys

EPS=1e-6
HIDDEN={"画外","遮挡","待核","无口型"}


def roster(values):
    return isinstance(values,list) and all(map(label,values)) and len(values)==len(set(values))


def window(value):
    require(isinstance(value,list) and len(value)==2,"时间须填起止秒")
    return span(value)


def check_source(spec,src,notes):
    if not src:
        require(src is None and "shot" not in spec,"缺指定的分镜正文")
        return
    key=spec["shot"]
    asset=key.rsplit("/",1)[0]
    body=shots([asset],src)[key]["body"]
    lines=[x for x in spec["lines"] if "prefix" in x]
    require(lines,"绑定正文时请给片中现场原句的 prefix")
    found=list(re.finditer(r'“([^”\n]+)”',body))
    if len(found)!=len(lines):
        notes.append(key+" 正文引号数量与登记项不符，核道具文字或未记对白")
    start=0
    for line,m in zip(lines,found):
        prefix=line["prefix"]
        alias=line.get("alias",line["by"])
        require(label(prefix) and label(alias) and alias in prefix,
                line["id"]+" 提示须含原稿角色称谓，异名用 alias 指定")
        if not body[start:m.start()].rstrip().endswith(prefix) or m[1]!=line["text"]:
            notes.append(key+" "+line["id"]+" 说话提示、原句或位置不符")
        start=m.end()


def review(spec,src=None):
    check_keys(spec,"title shot cast lines takes")
    require(label(spec["title"]) and isinstance(spec["cast"],dict) and spec["cast"],"缺名称或演员")
    cast=spec["cast"]
    require(not (set(cast)&HIDDEN) and all(label(k) and label(v) for k,v in cast.items()),"角色或声线说明无效")
    notes=[]
    lines={}
    require(isinstance(spec["lines"],list) and spec["lines"],"缺原稿台词")
    for row in spec["lines"]:
        check_keys(row,"id by to text prefix delivery kind alias")
        key=row["id"]
        require(label(key) and key not in lines and row["by"] in cast and
                all(label(row[k]) for k in ("text","to","delivery")),"原稿编号、角色、接收者或表演依据无效")
        require(row.get("kind","对白") in ("对白","心声","旁白","回放"),"未知发声类别")
        lines[key]=row
    check_source(spec,src,notes)
    require(isinstance(spec["takes"],list) and spec["takes"],"缺排练或复看片段")
    for take in spec["takes"]:
        check_keys(take,"name basis duration offset visible turns")
        require(label(take["name"]) and take["basis"] in ("估排","看片"),"说明版本与依据")
        title=take["name"]+" · "
        length=number(take["duration"])
        visible=take["visible"]
        require(length>0 and number(take.get("offset",0))>=0 and roster(visible)
                and set(visible)<=cast.keys(),title+" 时段或画内角色无效")
        turns=take["turns"]
        require(isinstance(turns,list) and turns,title+" 缺声画记录")
        require(roster([t["id"] for t in turns]),title+" 重复的事件编号")
        present=set(t["id"] for t in turns)
        require(present<=lines.keys(),title+" 存在未登记事件")
        for k in lines:
            if k not in present:
                notes.append(title+k+" 缺发声事件")
        ranks={k:i for i,k in enumerate(lines)}
        said=[]
        mouths=[]
        for t in turns:
            check_keys(t,"id by at mouth business note response priority heard")
            k=t["id"]
            l=lines[k]
            why=title+k+" · "
            actor=t["by"]
            require(actor in cast or actor=="待核",why+" 未登记人物")
            if actor!=l["by"]:
                notes.append(why+" 原定"+l["by"]+"，登记声源为"+actor)
            if "heard" in t and not label(t["heard"]):
                raise ValueError(why+" 听词需有文字")
            if "heard" in t and t["heard"]!=l["text"]:
                notes.append(why+" 登记听词与原句不同")
            a,b=window(t["at"])
            require(b<=length+EPS and label(t["note"]),why+" 缺依据或越界")
            require(type(t.get("priority",1)) is int and t.get("priority",1)>0,why+" 主听顺序无效")
            said.append((a,b,k,actor,t.get("priority",1)))
            actions=t["business"]
            require(isinstance(actions,dict) and set(actions)<=set(visible)
                    and all(map(label,actions.values())),why+" 画外角色或空动作")
            for person in visible:
                if person not in actions:
                    notes.append(why+" 未交代"+person+"在做什么")
            intervals=t["mouth"]
            if isinstance(intervals,str):
                intervals=[[a,b,intervals]]
            require(isinstance(intervals,list) and intervals,why+" 缺口型窗口")
            cursor=a
            for part in intervals:
                require(isinstance(part,list) and len(part)==3,why+" 口型窗口格式无效")
                start,end=window(part[:2])
                face=part[2]
                require(abs(start-cursor)<EPS and end<=b+EPS and face in set(visible)|HIDDEN,
                        why+" 口型区间空缺、重叠或不在画面名单")
                cursor=end
                if face=="待核":
                    notes.append(why+" 口型待核")
                elif face not in HIDDEN:
                    if l.get("kind") in ("心声","旁白") or face!=actor or face!=l["by"]:
                        notes.append(why+" 画内口型错配 "+face)
                    mouths.append((start,end,face,k))
                elif face=="无口型" and l.get("kind","对白")=="对白":
                    notes.append(why+" 现场对白需说明谁说、画外或遮挡")
            require(abs(cursor-b)<EPS,why+" 口型未覆盖发声尾部")
            if "response" in t:
                r=t["response"]
                check_keys(r,"by word cue at overhear")
                if l.get("kind") in ("心声","旁白") and r["by"]!=l["by"]:
                    notes.append(why+" 画内人物对心声或旁白起反应，核独立线索或实际可听条件")
                if r["by"]!=l["to"] and not label(r.get("overhear")):
                    notes.append(why+" 非指定听者反应，需说明旁听依据")
                require(r["by"] in actions and label(r["word"]) and r["word"] in l["text"]
                        and a<=number(r["cue"])<=b and 0<=number(r["at"])<=length,why+" 反应人物、触发词或时间无效")
                if r["at"]+EPS<r["cue"]:
                    notes.append(why+r["by"]+" 反应早于指定触发词")
        for i,(a,b,k,actor,priority) in enumerate(said):
            for x,y,j,other,p in said[:i]:
                if (a<x-EPS and ranks[k]>ranks[j]) or (a>x+EPS and ranks[k]<ranks[j]):
                    notes.append(title+k+" 与 "+j+" 起声次序与原稿不同")
                if min(y,b)-max(x,a)>EPS and actor==other and actor!="待核":
                    if all(lines[n].get("kind","对白")=="对白" for n in (k,j)):
                        notes.append(title+k+" 与 "+j+" 同一现场声源重叠")
        for sec in sorted({a for a,_,_,_,_ in said}):
            active=[v for v in said if v[0]<=sec<v[1]-EPS]
            if active and Counter(v[4] for v in active)[min(v[4] for v in active)]>1:
                notes.append(title+str(sec)+" 秒主听并列，确认齐声或区分主次")
        for i,(a,b,face,k) in enumerate(mouths):
            for x,y,person,j in mouths[:i]:
                if person==face and k!=j and min(y,b)-max(x,a)>EPS:
                    notes.append(title+face+" 同一张嘴同时说两句")
    return notes


def page(spec,notes,media):
    require(not media or len(media)==len(spec["takes"]),"媒体须按版本顺序一一提供")
    urls=[]
    for path in media:
        require(path.is_file() and path.suffix.lower()==".mp4" and path.stat().st_size<=12*1024**2,
                "仅内嵌本地短片，每条 MP4 最多 12 MiB")
        raw=path.read_bytes()
        require(raw[4:8]==b"ftyp","无法识别 MP4 文件")
        urls.append("data:video/mp4;base64,"+base64.b64encode(raw).decode("ascii"))
    payload=json.dumps(dict(spec=spec,notes=notes,urls=urls),ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    return Path(__file__).with_suffix(".html").read_text(encoding="utf8").replace("/*DATA*/",payload)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("record",type=Path)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--plan",type=Path)
    group.add_argument("--board",type=Path)
    p.add_argument("--embed",action="append",type=Path,default=[])
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    try:
        src=None
        if args.plan:
            src=sources(json.loads(args.plan.read_text(encoding="utf-8-sig")))
        if args.board:
            src=board(args.board.read_text(encoding="utf-8-sig"))
        spec=json.loads(args.record.read_text(encoding="utf-8-sig"))
        notes=review(spec,src)
        require(not args.embed or args.out,"嵌入媒体需 --out")
        if args.out:
            require(args.out.suffix.lower()==".html","请用新的 HTML 路径")
            html=page(spec,notes,args.embed)
            args.out.parent.mkdir(parents=True,exist_ok=True)
            with args.out.open("x",encoding="utf-8") as stream:
                stream.write(html)
        print(json.dumps(dict(lines=len(spec["lines"]),takes=len(spec["takes"]),notes=notes),
                         ensure_ascii=False,indent=2))
        return int(bool(notes))
    except (TypeError,KeyError,AttributeError,ValueError,IndexError,OSError,OverflowError) as e:
        print("无法核对",e,file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
