"""Offline evidence from a set of local takes. No upload, model call, or auto approval."""
import argparse
from collections import Counter
from pathlib import Path
import json
from roughcut import require, label
import contactreview as review


def grade(observations, checks):
    by={item["id"]:item for item in observations}
    result={}
    for name,ids in checks.items():
        require(label(name) and isinstance(ids,list) and ids and all(label(k) and k in by for k in ids)
                and len(set(ids))==len(ids),"复核点缺失或重复 "+str(name))
        points=[by[k] for k in ids]
        states={p["status"] for p in points}
        if states & {"different","missing"}:
            status="偏差"
        elif states!={"seen"}:
            status="未证实"
        elif any(x["frame"]>=y["frame"] for x,y in zip(points,points[1:])):
            status="时序冲突"
        else:
            status="观察点成立"
        result[name]=dict(status=status,points=[{k:p[k] for k in ("id","seconds","frame","status","note")}
                                               for p in points])
    return result


def tally(rows):
    counts={}
    for r in rows:
        key=tuple(r[k] for k in ("model","mode","version","scenario"))
        group=counts.setdefault(key,dict(model=key[0],mode=key[1],version=key[2],scenario=key[3],
                                       takes=0,known_fen=0,unknown_cost=0,dimensions={}))
        group["takes"]+=1
        if r.get("fen") is None:
            group["unknown_cost"]+=1
        else:
            group["known_fen"]+=r["fen"]
        for name,test in r["results"].items():
            group["dimensions"].setdefault(name,Counter())[test["status"]]+=1
    return list(counts.values())


def inspect(path):
    base=path.resolve().parent
    def local(name):
        require(label(name) and not Path(name).is_absolute(),"仅接受本地相对路径")
        p=(base/name).resolve()
        require(p.is_relative_to(base) and p.is_file(),"文件缺失或位于样片目录外")
        return p
    book=json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(book,list) and book,"缺样片")
    used=set()
    rows=[]
    for rec in book:
        keys={"id","model","mode","version","scenario","variant","recorded"}
        require(isinstance(rec,dict) and all(label(rec.get(k)) for k in keys) and
                set(rec)-keys<={"media","prompt","notes","checks","fen","prompt_sha256"}
                and all(rec["id"]!=r["id"] for r in rows),"样片字段错误或编号重复")
        require("fen" not in rec or (type(rec["fen"])==int and rec["fen"]>=0),"费用用非负整数分，未知请省略")
        checks=rec.get("checks")
        require(isinstance(checks,dict) and checks,"未指定观察维度")
        media=local(rec.get("media"))
        sha=review.fingerprint(media)
        require(sha not in used,"重复媒体，不能重复计数")
        used.add(sha)
        notes=json.loads(local(rec.get("notes")).read_text(encoding="utf-8-sig"))
        prompt=review.fingerprint(local(rec.get("prompt")))
        require(prompt==rec.get("prompt_sha256"),"提示词已变化，请核对原始提交稿")
        pts,levels=review.index(review.binary(),media)
        require(not any("goal" in p for p in notes["observations"]),"请用对应工程核验带 goal 的记录，勿脱离原计划归因")
        report=review.assess(notes,sha,pts,levels)
        require(review.fingerprint(media)==sha,"解码期间媒体变化")
        rows.append(dict({k:rec[k] for k in sorted(keys)},sha256=sha,prompt_sha256=prompt,
                         fen=rec.get("fen"),results=grade(report["observations"],checks),
                         links=report["links"],holds=report["holds"]))
    return dict(scope="仅复查人工观察和源片时序。请连看中间动作，不能作为模型排名或自动批准。",
                groups=tally(rows),takes=rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("book",type=Path)
    try:
        result=inspect(parser.parse_args().book)
    except (ValueError,KeyError,TypeError,OSError,AttributeError) as e:
        parser.error(str(e))
    print(json.dumps(result,ensure_ascii=False,indent=2))
