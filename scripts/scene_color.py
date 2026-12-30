"""Shared, scene-specific lighting cues. No pixel edits and no automatic grading."""
import re
from production_plan import ID
from roughcut import require, label
from visual_gate import compact, tags

FIELDS = ("基调","光源","暗部","焦点")


def validate(book, observe):
    require(isinstance(book,dict) and book, "tones 需按场景光色 ID 建表")
    for name, profile in book.items():
        require(ID.fullmatch(name) and isinstance(profile,dict) and
                set(profile)<=set(FIELDS)|{"avoid"}, "光色名称或字段无效")
        observe(profile,FIELDS)
        cues=[profile[f] for f in FIELDS]
        require(len(set(map(compact,cues)))==4 and all("{{" not in s and "【" not in s for s in cues),
                name+" 须分开写可见光色依据，不可嵌套变量")
        if "avoid" in profile:
            require(tags(profile["avoid"]), name+" avoid 须列具体冲突短语")
        reject(name,profile,"。".join(cues))


def reject(key,profile,text):
    for term in profile.get("avoid",[]):
        require(compact(term) not in compact(text),key+" 混入与本场光色冲突的短语 "+term)


def rows(design,targets,sources,video=False):
    book=design.get("tones",{})
    for key,row in targets.items():
        if not book:
            require(not {"tone","relight"} & row.keys(),key+" 先在 design 登记 tones")
            continue
        name=row.get("tone")
        require(label(name) and name in book,key+" 缺少已登记的 tone")
        refs=row["refs"] if video else row.get("uses",{})
        changed={r for r in refs if sources[r].get("tone")!=name}
        lighting=row.get("relight",{})
        require(isinstance(lighting,dict) and changed==lighting.keys() and all(map(label,lighting.values())),
                key+" 跨光色引用须逐项说明 relight "+str(sorted(changed)))
        text="。".join(row.get(n,"") for n in ("design","action","camera","continuity"))
        reject(key,book[name],text+"。"+"。".join(lighting.values()))


def populate(design,targets,source,*,natural=False):
    book=design.get("tones",{})
    if not book:
        return
    palette=source.setdefault("design",{})
    for name,profile in book.items():
        palette["光色_"+name]="。".join(profile[f].strip("。 ") for f in FIELDS)
    for key,row in targets.items():
        job=source["jobs"][key]
        if "file" in job:
            continue
        token="{{design:光色_"+row["tone"]+"}}"
        text=job.get("prompt","")
        if natural and "{{design:光色_" not in text:
            continue
        require(text.count(token)==1 and text.count("{{design:光色_")==1,
                key+" 须且仅须放一次 "+token)
        if job["kind"]=="video":
            require("【整体设定】" in text and token in text.split("【整体设定】",1)[1].split("【逐镜演绎】",1)[0],
                    key+" 光色变量应在整体设定中")


def compiled(design,key,row,job,body,*,natural=False):
    if not design.get("tones") or "file" in job:
        return
    profile=design["tones"][row["tone"]]
    text=job["prompt"]
    if not natural:
        require(all(profile[f].strip("。 ") in text for f in FIELDS),key+" 实际请求丢失光色")
    reject(key,profile,text)
    for ref,cue in row.get("relight",{}).items():
        require(cue in text and cue in body,key+" 实际演绎未重新布光 "+ref)


def review_packet(db,key,row):
    dec=db["workflow"]["decisions"]
    name=row["tone"]
    out={"tone":name,"profile":dec["design"]["tones"][name]}
    seq=dec.get("shots",{})
    candidates={**dec["design"]["assets"],**seq.get("frames",{}),**seq.get("shots",{})}
    for k,other in candidates.items():
        record=db["records"].get(k,{})
        if k!=key and other.get("tone")==name and record.get("phase")=="approved" and record.get("color_seen"):
            out["compare"]={field:record[field] for field in ("path","sha256")}
            out["compare"]["key"]=k
            break
    return out


def check_review(data,seen,video,observe,duration=None):
    names=[*FIELDS]
    if video:
        names.extend(["入镜","中段","出镜"])
    if "compare" in data:
        names.append("同场对照")
    observe(seen,names)
    if video:
        stamps=[re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:秒|s)\s*(.+)",seen[n],re.S)
                for n in ("入镜","中段","出镜")]
        require(all(stamps) and duration, "光色观察须有片内秒数")
        a,b,c=[float(m[1]) for m in stamps]
        require(0<=a<b<c<duration, "光色观察秒数须递增且在实片内")
        details=[m[2].strip() for m in stamps]
        observe(dict(zip(("入镜","中段","出镜"),details)),["入镜","中段","出镜"])
        require(len(set(details))==3,"光色观察不可只改秒数")
    actual={compact(seen[f]) for f in names}
    require(len(actual)==len(names) and not actual.intersection(compact(data["profile"][f]) for f in FIELDS),
            "光色须分项描述当前实物，不能照抄或重复")
