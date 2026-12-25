"""Compare two compiled versions without sending prompts or media to a model."""
import argparse
import json
from pathlib import Path
from director import compile_plan, routes, read
from roughcut import require, label


def compile_version(source, order):
    bodies={}
    data,_,_=compile_plan(source,routes(source),performance=bodies)
    jobs=data["jobs"]
    generated={k for k,j in jobs.items() if j["kind"]=="video" and "file" not in j}
    require(isinstance(order,list) and generated and set(order)==generated and len(order)==len(generated),
            "按放映顺序列出每条生成视频，不能漏段或重段")
    if "shotmap" in data:
        require(order==list(dict.fromkeys(s["job"] for s in data["shotmap"]["shots"])),
                "对照顺序与 shotmap 不符")
    result=[]
    for key in order:
        j=jobs[key]
        refs={slot:(asset,jobs[asset].get("role"),jobs[asset].get("subject"),
                    jobs[asset].get("stage"),jobs[asset].get("file"),jobs[asset].get("prompt"))
              for slot,asset in j["refs"].items()}
        for n,b in enumerate(j["beats"],1):
            who=b.get("speaker")
            voice=data.get("voices",{}).get(who,{})
            off=jobs.get(b.get("voice"),{})
            words=(b.get("line"),who,voice.get("actor",who),b.get("mouth",voice.get("actor",who)),
                   off.get("track"),off.get("speaker"),off.get("prompt"),off.get("transcript"))
            result.append(dict(job=key,n=n,beat=b,words=words,refs=refs,
                               voice=(voice,off.get("delivery"),off.get("file")),
                               native=j["native"],mode=j["mode"]))
    return jobs,result,bodies


def compare_direction(old,new,left,right,notes):
    """Protect declared dramatic beats, independently of job names and shot numbers."""
    before=old.get("direction",{}).get("beats",[])
    if not before:
        return
    current=new.get("direction",{}).get("beats",[])
    by_id={row["id"]:row for row in current}
    order={row["id"]:i for i,row in enumerate(current)}
    def positions(items):
        return {(x["job"],x["n"]):i for i,x in enumerate(items)}
    src,dst=positions(left),positions(right)
    last=-1
    channels={"light":"光线","frame":"构图","color":"色彩","sound":"声音","voice":"人声"}
    for prev in before:
        tag=prev["id"]
        require(tag in by_id,tag+" 适配稿漏导演关键拍")
        now=by_id[tag]
        require(order[tag]>last,tag+" 适配改变导演关键拍顺序")
        last=order[tag]
        old_key=prev["asset"],prev["beat"]
        new_key=now["asset"],now["beat"]
        if old_key in src:
            require(dst.get(new_key)==src[old_key],tag+" 适配将导演依据移到其他表演拍")
        require(set(prev.get("after",()))<=set(now.get("after",())),tag+" 适配丢失前因")
        require(now.get("min_time",0)+1e-6>=prev.get("min_time",0),tag+" 适配缩短关键拍保留时间")
        for key,label in (("business","角色表演"),("av","视听")):
            was,is_now=prev.get(key,{}),now.get(key,{})
            for name,value in was.items():
                item=channels.get(name,name) if key=="av" else name
                require(name in is_now,tag+" 适配漏"+label+"依据 "+item)
                if is_now[name]!=value:
                    notes.append(tag+" 复看"+label+"变化 "+item+"　"+value+" → "+is_now[name])
        if any(prev.get(k)!=now.get(k) for k in ("expect","change","cause","absent","lane","mouth")):
            notes.append(tag+" 核对角色、状态和揭示条件变化")
        if prev["proof"]!=now["proof"] or prev.get("shot")!=now.get("shot"):
            notes.append(tag+" 核对关键拍正文或镜次变化")


def compare(old,new,guide):
    left,a,first=compile_version(old,guide["from"])
    right,b,second=compile_version(new,guide["to"])
    require(len(a)==len(b),"拍数变化，须另核新增、删减或重组的表演")
    notes=[]
    compare_direction(old,new,a,b,notes)
    def keep_stage(title,r,other):
        prev=r.get("stage",{})
        now=other.get("stage",{})
        require(prev.keys()<=now.keys(),title+" 适配丢失排演要求")
        require(prev.get("read",0)<=now.get("read",0),title+" 适配缩短读清时间")
        if prev!=now:
            notes.append(title+" 复看排演依据、入口和剪点变化")
    if "combat" in old:
        before=old["combat"]
        after=new.get("combat",{})
        require(before["chains"].keys()<=after.get("chains",{}).keys(),"适配稿漏交锋")
        def sides(plan):
            return {e["id"]:(e["by"],e["to"]) for shot in plan["shotmap"]["shots"]
                    for e in shot.get("ensemble",{}).get("events",[]) if e["type"] in ("duel","spell")}
        aa,bb=sides(old),sides(new)
        for tag,parts in before["chains"].items():
            require(aa[tag]==bb[tag],tag+" 适配对调了交锋双方")
            require(parts.keys()==after["chains"][tag].keys(),tag+" 攻防阶段改变")
            require(old["shotmap"]["impacts"][tag]["outcome"]==new["shotmap"]["impacts"][tag]["outcome"] and
                    old["shotmap"]["impacts"][tag]["receiver"]==new["shotmap"]["impacts"][tag]["receiver"],
                    tag+" 适配改变攻防结果")
            for phase,r in parts.items():
                other=after["chains"][tag][phase]
                keep_stage(tag+" "+phase,r,other)
                require(r.get("state",{}).keys()<=other.get("state",{}).keys() and
                        ("after" not in r or "after" in other),tag+" 适配丢失状态或前因")
                if "clearance" in r:
                    require(other.get("clearance")==r["clearance"],tag+" 适配丢失进入路径的净余量")
                for k,v in r.get("state",{}).items():
                    require(other["state"][k][:2]==v[:2],tag+" 适配改变状态交接 "+k)
                if "after" in r:
                    require(r["after"][:2]==other["after"][:2],tag+" 适配改变前因")
        if before!=after or old["shotmap"]!=new["shotmap"]:
            notes.append("核对攻防先后、状态继承与实际落点")
    for name,event in old.get("transforms",{}).items():
        adapted=new.get("transforms",{}).get(name,{})
        require(len(event["stages"])==len(adapted.get("stages",[])) and
                event["paths"].keys()<=adapted.get("paths",{}).keys(),name+" 适配稿漏变化阶段或轨迹")
        if event!=adapted:
            notes.append(name+" 复核形变过程、首现和接缝")
    if "shortform" in old:
        require("shortform" in new,"适配稿漏短叙事检查")
        before,after=old["shortform"],new["shortform"]
        require([r["id"] for r in before["path"]]==[r["id"] for r in after["path"]],
                "适配后关键变化缺失或错序")
        if before!=after:
            notes.append("复看单集兑现、反转顺序、反应时间与结尾承接")
    links=old.get("shotmap",{}).get("scale_links",{})
    adapted=new.get("shotmap",{}).get("scale_links",{})
    require(links.keys()<=adapted.keys(),"适配稿漏跨镜比例关系")
    if links!=adapted:
        notes.append("核对跨镜比例交接")
    goals=old.get("flow",{})
    revised=new.get("flow",{})
    require(goals.keys()<=revised.keys(),"适配稿漏验收目标 "+str(sorted(goals.keys()-revised.keys())))
    from flow import cue
    if old.get("previs")!=new.get("previs"):
        notes.append("核对机位、投影与比例证据")
    if old.get("dimensions")!=new.get("dimensions"):
        notes.append("核对素材尺寸与净余量")
    for title,r in goals.items():
        other=revised[title]
        keep_stage(title,r,other)
        if (cue(r,old)!=cue(other,new) or any(r.get(k)!=other.get(k)
                for k in ("keep","change","reference","inputs","track","src","shot","beat","mark"))):
            notes.append(title+" 核对跨版目标、附件或证据窗口")
    for i,(x,y) in enumerate(zip(a,b)):
        tag=f'第{i+1}拍 {x["job"]}/{x["n"]} → {y["job"]}/{y["n"]}'
        require(x["words"]==y["words"],tag+" 原句、声路、角色或发音人改变")
        if x["beat"].get("lock_next"):
            require(i+1<len(b) and b[i+1]["job"]==y["job"] and y["beat"].get("lock_next"),
                    tag+" 不可拆动作被切开或取消绑定")
        for k in ("action","speech","pause","reaction","read","hold"):
            if y["beat"].get(k,0)+1e-6<x["beat"].get(k,0):
                notes.append(tag+" 缩短 "+k)
        for field in ("refs","voice","native","mode"):
            if x[field]!=y[field]:
                notes.append(tag+" 核对 "+field)
        if x["beat"].get("parallel",0)!=y["beat"].get("parallel",0):
            notes.append(tag+" 动作重叠变化")
    anchors=guide.get("anchors",[])
    require(isinstance(anchors,list) and anchors,"至少给出一处不可丢失的逐镜原文")
    last=0
    cursor={}
    for i,text in anchors:
        require(type(i)==int and 1<=i<=len(a) and label(text),"锁定原句或拍序号无效")
        require(i>=last,"锁定证据未按表演顺序排列")
        last=i
        for side,items,jobs in (("母稿",a,left),("适配稿",b,right)):
            key=items[i-1]["job"]
            # Search only the performance body, including when the delivery is plain text.
            body=(first if side=="母稿" else second)[key]
            start=body.find(text,cursor.get((side,key),0))
            require(start>=0 and text in jobs[key]["prompt"],f"{side} {key} 锁定动作遗漏或错序 {text}")
            cursor[side,key]=start+len(text)
    return dict(beats=len(a),anchors=len(anchors),segments=[len(guide["from"]),len(guide["to"])],
                review=notes,submitted=False,media_verified=False)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=Path)
    p.add_argument("adaptation",type=Path)
    p.add_argument("guide",type=Path)
    args=p.parse_args()
    try:
        def load(f):
            data=read(f)
            return data.get("plan",data)
        result=compare(load(args.original),load(args.adaptation),read(args.guide))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result["review"]:
            raise SystemExit(1)
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as exc:
        p.error(str(exc))
