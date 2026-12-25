"""Selective offline direction aids. No network, provider calls or prompt injection."""
import argparse
import json
import stylebook
from pathlib import Path
from roughcut import require, label, span, number

ROOT=Path(__file__).resolve().parents[1]/"assets"
TITLES={"media-language":("造型","运动","审美复看"),"formats":("观众任务","组织方式","成片复看"),
        "movement":("空间和支撑","动作交接","复看")}

def cards(media=(),formats=(),motions=()):
    result={}
    for key,names in zip(TITLES,(media,formats,motions)):
        if not names:
            continue
        if key=="media-language":
            db,_,_,aliases=stylebook.index()
        else:
            db=json.loads((ROOT/(key+".json")).read_text(encoding="utf8"))
        if names==["*"]:
            result[key]=list(db)
            continue
        for name in names:
            selected=stylebook.choose(name,aliases) if key=="media-language" else name
            if selected in db:
                result.setdefault(key,{})[name]=dict(zip(TITLES[key],db[selected]))
            else:
                result.setdefault("待推导",[]).append({"类别":key,"名称":name,"核对":TITLES[key]})
    return result

def atelier(names):
    _,data,_,aliases=stylebook.index()
    if names==["*"]:
        return list(data)
    return {key:data.get(stylebook.choose(key,aliases),{"待推导":"从图例区分结构、运动、反射与媒介边界；换一个主体做迁移试写。"}) for key in names}


def main():
    import director
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media",action="append",default=[])
    parser.add_argument("--format",action="append",default=[])
    parser.add_argument("--motion",action="append",default=[])
    parser.add_argument("--atelier",action="append",default=[])
    parser.add_argument("--style")
    parser.add_argument("--plan",type=Path)
    a=parser.parse_args()
    out=cards(a.media,a.format,a.motion)
    if a.style:
        out["画风"]=stylebook.query(a.style)
    if a.atelier:
        out["美术案例"]=atelier(a.atelier)
    if a.plan:
        doc=director.read(a.plan)
        plan=doc.get("plan",doc)
        require(plan.get("treatment"),"未登记 treatment")
        director.execute("plan",plan=plan)
        out.update(checked=list(plan["treatment"]),submitted=False)
    require(out,"请选择 --style、--media、--format、--motion、--atelier 或 --plan")
    print(json.dumps(out,ensure_ascii=False,indent=2))


def motion(job,tracks,body,name):
    """Windows relative to a generated job. Only explicitly exclusive resources conflict."""
    busy={}
    for tr in tracks:
        why=name+" "+tr["actor"]
        require(label(tr["actor"]) and label(tr["action"]),why+" 需动作主体和意图")
        a,b=span(tr["at"])
        require(a>=job["handles"][0]-1e-6 and b<=job["seconds"]-job["handles"][1]+1e-6,why+" 动作侵入剪余")
        require(isinstance(tr.get("exclusive",[]),list),why+" 独占项须为数组")
        for use in tr.get("exclusive",[]):
            require(label(use),why+" 占用项不能为空")
            slots=busy.setdefault(use,[])
            require(all(a>=z or b<=x for x,z in slots),why+" 同时占用 "+use)
            slots.append((a,b))
        prev=-1
        cursor=0
        require(len(tr["points"])>=2,why+" 至少标始末动作")
        for t,proof in tr["points"]:
            t=number(t)
            require(a<=t<=b and t>prev and label(proof),why+" 动作点越界或逆序")
            start=body.find(proof,cursor)
            require(start>=0,why+" 正文漏动作或顺序错 "+proof)
            cursor=start+len(proof)
            prev=t

def references(job,items,body,name):
    owners=set()
    for source in items:
        scope=source["scope"]
        require(all(label(source[k]) for k in ("source","scope","observed","exclude","carry")),
                name+" 缺参考范围、取舍或证据")
        require(scope not in owners,name+" 同一部分有多个主参考 "+scope)
        owners.add(scope)
        require(source["carry"] in body,name+" 未保留参考特征 "+scope)
        if "slot" in source:
            require(job.get("refs",{}).get(source["slot"])==source["source"] and source["slot"] in body,
                    name+" 参考槽与实际附件不符")
        require(source["carry"]!=source["exclude"],name+" 同一参考项同时保留与排除")

def validate(data,profiles):
    import flow
    book=data["treatment"]
    require(isinstance(book,dict) and book and book.keys()<=data["jobs"].keys(),"treatment 缺任务或任务未知")
    for name,r in book.items():
        job=data["jobs"][name]
        require(job["kind"] in ("image","video") and "file" not in job,name+" 仅检查生成正文")
        text=job["prompt"]
        allowed={"style_link","locks","forbid","motions","sources","mode","replace","needs","basis","media","format"}
        require(isinstance(r,dict) and set(r)<=allowed,name+" 未知创作字段")
        require(any(r.get(k) for k in ("locks","motions","sources","needs","style_link")),name+" 缺实质检查项")
        require(all(isinstance(r.get(k,[]),list) for k in ("sources","motions","needs","forbid")),
                name+" 参考、动作、能力和排除词须为数组")
        require(isinstance(r.get("locks",{}),dict),name+" locks 须为对象")
        for dim,phrase in r.get("locks",{}).items():
            require(label(dim) and label(phrase) and flow.expand(phrase,data) in text,name+" 最终稿缺 "+str(dim))
        for phrase in r.get("forbid",[]):
            require(label(phrase) and phrase not in text,name+" 最终稿含排除片段 "+phrase)
        references(job,r.get("sources",[]),text,name)
        if "mode" in r:
            require(r["mode"] in ("faithful","recast","rewrite","restyle","fusion") and r.get("sources"),
                    name+" 复刻方式或参考缺失")
            if r["mode"]!="faithful":
                require(label(r.get("replace")) and r["replace"] in text,name+" 缺主动替换的落镜依据")
            if r["mode"]=="fusion":
                require(len({s["source"] for s in r["sources"]})>=2,name+" 多参考融合至少需要两个来源")
        if "motions" in r:
            require(job["kind"]=="video" and r["motions"],name+" 动作需视频任务")
            body=text.split("【逐镜演绎】")[-1].split("【全局约束】")[0]
            motion(job,r["motions"],body,name)
        if r.get("needs"):
            p=profiles[job["route"]]
            b=r.get("basis",{})
            require((b.get("route"),b.get("model"),b.get("input"))==
                    (job["route"],p.get("model"),p.get("mode")) and label(b.get("model")),name+" 能力依据与入口或模式不匹配")
            require(isinstance(r["needs"],list) and all(label(x) for x in r["needs"]),name+" 能力需求须为列表")
            for key in r["needs"]:
                fact=b.get("features",{}).get(key,{})
                require(fact.get("status") in ("tested","documented") and label(fact.get("evidence")),
                        name+" 能力待核 "+key)
                if key=="native":
                    require(job.get("native") is True and p.get("native") is True,name+" 当前未启用原生声音")
    data["_style_review"]=stylebook.continuity(data)


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError) as exc:
        raise SystemExit(str(exc))
