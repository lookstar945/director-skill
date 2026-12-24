"""Read-only chapter coverage, episode carry and payoff checks."""
from pathlib import Path
import json, argparse, hashlib
from novel_index import verify_index

def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))

def check(ok,msg):
    if not ok:
        raise ValueError(msg)

def review(doc, chapters):
    state=dict(doc.get("start",{}))
    pending=dict(doc.get("pending",{}))
    seen=set()
    covered=set()
    history=[]
    previous=0
    for e in doc["episodes"]:
        key=e["id"]
        check(key and key not in seen and e["order"]>previous,"集号重复或失序 "+key)
        previous=e["order"]
        seen.add(key)
        check(e["change"].strip() and e["ending"].strip(),key+" 缺当集变化或结尾")
        for n in e["chapters"]:
            check(type(n)==int and 1<=n<=chapters,key+" 原著章节越界")
            covered.add(n)
        for k,v in e.get("before",{}).items():
            check(k in state and state[k]==v,key+" 未继承 "+k)
        check(not any(due<previous for due in pending.values()),key+" 已过伏笔到期集，补记回收或调整约定")
        for f in e.get("pay",[]):
            check(f in pending,key+" 回收缺前因 "+f)
            del pending[f]
        for f,due in e.get("plant",{}).items():
            check(f and f not in pending and type(due)==int and due>previous,key+" 伏笔重复或到期集无效")
            pending[f]=due
        state.update(e.get("after",{}))
        history.append(dict(episode=key,after=state.copy(),pending=pending.copy()))
    check(history,"没有分集")
    skipped=set()
    for k,reason in doc.get("omit",{}).items():
        n=int(k)
        check(1<=n<=chapters and reason.strip() and n not in covered,"舍弃章节有误 "+k)
        skipped.add(n)
    gaps=sorted(set(range(1,chapters+1))-covered-skipped)
    due=[k for k,v in pending.items() if v<=previous or doc.get("final")]
    return dict(history=history,unassigned=gaps,overdue=due,
                ready=not due and not gaps,resume_after=history[-1]["episode"])

def audit(source,index,episodes):
    result=verify_index(index,source)
    check(result["verified"],str(result["problems"]))
    token=hashlib.sha256(source.read_bytes()).hexdigest()
    doc=read(episodes)
    if doc.get("source_digest"):
        check(doc["source_digest"]==token,"原文版本已变，重核分集")
    return dict(review(doc,len(read(index)["chapters"])),source_digest=token,warnings=result["warnings"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("source","index","episodes"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    try:
        r=audit(a.source,a.index,a.episodes)
    except (KeyError,TypeError,ValueError,OSError,AttributeError) as e:
        p.error(str(e))
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if not r["ready"]:
        raise SystemExit(1)
