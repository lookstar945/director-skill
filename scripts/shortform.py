"""Follow a short narrative from its question through the chosen ending. No quality score."""
import argparse
import json
from pathlib import Path

import flow
from roughcut import require, number, label

ROLES={"hook":"钩子","plant":"铺垫","rise":"升级","breath":"消化","turn":"反转",
       "peak":"高潮","pay":"兑现","echo":"余韵","cliff":"下集悬念"}


def prepare(data,bodies):
    book=data["shortform"]
    require(isinstance(book,dict) and set(book)<={"mode","question","answer","path","incoming","outgoing",
            "open_by","tail_max","review_gap"},"短叙事字段无效")
    require(book.get("mode") in ("film","episode","finale"),"请选择独立短片、单集或终集")
    require(all(label(book.get(k)) for k in ("question","answer")) and book["question"]!=book["answer"],
            "需写清本篇观众问题及本篇兑现")
    for k in ("open_by","tail_max","review_gap"):
        if k in book:
            require(number(book[k])>=0,k+" 不能为负")
    path=book["path"]
    require(isinstance(path,list) and path,"缺少关键变化")
    targets=data.setdefault("flow",{})
    shots={s["id"]:s["job"] for s in data.get("shotmap",{}).get("shots",[])}
    ids=list(shots)
    limits={s["id"]:s["seconds"] for s in data.get("shotmap",{}).get("shots",[])}
    seen={}
    pay=[]
    last=None
    for n,b in enumerate(path):
        require(isinstance(b,dict) and set(b)<={"id","roles","gain","shot","proof","first","from","turn",
                "min_read","mark","track","change"},"关键变化字段无效")
        key=b["id"]
        roles=b["roles"]
        require(label(key) and key not in seen and label(b.get("gain")),str(key)+" 缺观众新判断或编号重复")
        require(isinstance(roles,list) and roles and len(roles)==len(set(roles)) and set(roles)<=ROLES.keys(),
                key+" 叙事作用无效")
        require(("hook" in roles)==(n==0),key+" 首项须是主钩子，后续牵引可用升级或铺垫")
        require("cliff" not in roles or (n==len(path)-1 and pay and book.get("outgoing")),
                key+" 先兑现本集问题，追更悬念放最后")
        if "min_read" in b:
            require(number(b["min_read"])>0,key+" 读清时间须为正")
        if "from" in b:
            require(b["from"] in seen,key+" 依赖的前因尚未出现")
        if "pay" in roles:
            require(n>0 and b.get("from")==path[0]["id"],key+" 本篇兑现须指回开头主问题")
            pay.append(key)
        if "turn" in roles:
            t=b.get("turn")
            require(b.get("from") in seen and isinstance(t,list) and len(t)==2 and all(map(label,t))
                    and t[0]!=t[1],key+" 反转需有前因、原判断和改变后的判断")
        else:
            require("turn" not in b,key+" 非反转项不填 turn")
        if key in targets:
            require(not set(b).intersection({"shot","proof","mark","track","change"}),
                    key+" 复用同名 flow 时不重复定义镜头和采用要求")
        else:
            sid=b.get("shot")
            require(sid in shots,key+" 缺镜号或同名 flow")
            r=dict(job=shots[sid],shot=sid,mark=b.get("mark",key),keep=b["gain"],
                   change=b.get("change","可调整构图，须保留这一变化和接收者的反应"))
            if "proof" in b:
                r["cue"]=b["proof"]
            if "track" in b:
                r["track"]=b["track"]
            targets[key]=r
        r=targets[key]
        sid=r.get("shot")
        if sid is not None:
            text=flow.cue(r,data)
            require(sid in bodies and label(text) and text in bodies[sid],key+" 证据未在本镜正文，检查原稿映射")
            require(b.get("min_read",0)<=limits[sid]+1e-6,key+" 计划镜长容不下读清或反应")
            i=ids.index(sid)
            start=bodies[sid].find(text)
            require(last is None or (i,start)>=last,key+" 分镜次序颠倒或重复占用同一证据，重合时合并 roles")
            last=(i,start+len(text))
            if "first" in b:
                clue=b["first"]
                require(label(clue) and clue in text and
                        not any(clue in bodies[k] for k in ids[:i]) and clue not in bodies[sid][:start],
                        key+" 首次揭示词缺失或提前泄露")
        else:
            require("first" not in b,key+" 首次揭示逐字检查须绑定镜号")
        seen[key]=b
    require(len(pay)==1,"须有一次本篇主问题兑现，局部回报可用升级或反转")
    require(any("peak" in b["roles"] for b in path),"标明本篇最高点，可与其他作用共用一拍")
    ending=path[-1]["roles"]
    require(set(ending)&{"echo","cliff","pay","peak","turn"},"片尾缺明确落点")
    for k in ("incoming","outgoing"):
        if k in book:
            h=book[k]
            require(isinstance(h,dict) and set(h)<={"id","question","state","proof"} and label(h["id"])
                    and label(h["question"]) and isinstance(h["state"],dict) and h["state"] and
                    all(label(x) and label(y) for x,y in h["state"].items()),"交接需编号、问题与可承接状态")
            if "proof" in h:
                edge=path[0 if k=="incoming" else -1]
                require(label(h["proof"]) and h["proof"] in flow.cue(targets[edge["id"]],data),
                        "交接证据未落在对应首尾拍")
    if "outgoing" in book:
        require(book["mode"]=="episode" and "cliff" in ending and
                book["outgoing"]["question"]!=book["question"],"追更问题须由本集兑现后另行提出")
    require(book["mode"]!="film" or "incoming" not in book,"独立短片不依赖前集交接")


def timeline(data,table,total):
    from production_plan import digest
    book=data["shortform"]
    previous=None
    rows=[]
    for b in book["path"]:
        key=b["id"]
        entry=table[key]
        x,y=entry["at"]
        require(y-x+1e-6>=b.get("min_read",0),key+" 成片观察窗口不够读清或反应")
        if previous is None:
            require("open_by" not in book or x<=book["open_by"]+1e-6,"开场钩子晚于本案约定")
        else:
            require(x>=previous[0]-1e-6 and (x>previous[0]+1e-6 or y>previous[1]+1e-6),
                    key+" 关键变化在成片中逆序或重复，核对声画交接")
            if "turn" in b["roles"] or "pay" in b["roles"]:
                require(x>=table[b["from"]]["at"][1]-1e-6,key+" 在铺垫读清前提前揭示")
            if "cliff" in b["roles"]:
                require(x>=max(r["at"][1] for r in rows if "pay" in r["roles"])-1e-6,
                        "追更悬念打断本集兑现")
        gap=round(x-(previous[1] if previous else 0),6)
        rows.append(dict(id=key,at=[x,y],roles=b["roles"],gap=gap))
        previous=x,y
    if "tail_max" in book:
        require(total-previous[1]<=book["tail_max"]+1e-6,"尾镜之后仍有超出约定的片段")
    stamp=digest([book,rows,total])
    for row in rows:
        table[row["id"]]["shortform_basis"]=stamp
    return rows


def report(data):
    import conform
    book=data["shortform"]
    times={}
    if "edit" in data:
        table=conform.resolve(data)
        times={b["id"]:b for b in timeline(data,table,data["edit"]["target"])}
    rows=[]
    for b in book["path"]:
        key=b["id"]
        target=data["flow"][key]
        t=times.get(key,{})
        rows.append(dict(id=key,roles=[ROLES[k] for k in b["roles"]],gain=b["gain"],turn=b.get("turn"),
                         cue=flow.cue(target,data),shot=target.get("shot"),track=target.get("track","picture"),
                         at=t.get("at"),gap=t.get("gap"),review=t.get("gap",0)>book.get("review_gap",float("inf"))))
    return dict(mode=book["mode"],question=book["question"],answer=book["answer"],path=rows,
                incoming=book.get("incoming"),outgoing=book.get("outgoing"),media_verified=False)


def handoff(left,right):
    a=left["shortform"].get("outgoing")
    b=right["shortform"].get("incoming")
    require(a and b and a["id"]==b["id"] and a["question"]==b["question"],"下一集未接上本集留下的问题")
    for k,v in a["state"].items():
        require(b["state"].get(k)==v,"开场未承接 "+k)
    return dict(id=a["id"],question=a["question"],last=report(left)["path"][-1]["cue"],
                opening=report(right)["path"][0]["cue"],media_verified=False)


def page(plans,title):
    cuts=[]
    for p in plans:
        r=report(p)
        r["duration"]=p.get("edit",{}).get("target")
        r["caption"]=("只看本篇是否留下一个记得住的画面。" if r["mode"]=="film" else
                      "先看本集给了什么，再看下一集要接什么。" if r["mode"]=="episode" else
                      "从上集最后一个动作接起。")
        cuts.append(r)
    payload=json.dumps(dict(title=title,cuts=cuts),ensure_ascii=False,allow_nan=False).replace("<",r"\u003c")
    return Path(__file__).with_suffix(".html").read_text(encoding="utf8").replace("/*DATA*/",payload)


if __name__=="__main__":
    import director,impact
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("--next",type=Path)
    p.add_argument("--film",type=Path,help="同题独立短片对照")
    p.add_argument("--out",type=Path)
    p.add_argument("--title",default="叙事试读")
    args=p.parse_args()
    try:
        def load(f):
            return impact.compiled(director.read(f),include_data=True)[0]
        plan=load(args.plan)
        result=report(plan)
        plans=[plan]
        if args.film:
            film=load(args.film)
            require(plan["shortform"]["mode"]=="episode" and film["shortform"]["mode"]=="film" and args.out,
                    "短剧对照片请提供单集、--film 短片与 --out 页面")
            plans.insert(0,film)
        if args.next:
            more=load(args.next)
            result["handoff"]=handoff(plan,more)
            plans.append(more)
        if args.out:
            require(args.out.suffix.lower()==".html","需要新的 HTML 路径")
            html=page(plans,args.title)
            with args.out.open("x",encoding="utf8") as f:
                f.write(html)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError,AttributeError,OSError) as e:
        p.error(str(e))
