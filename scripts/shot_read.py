"""Local timing and visible evidence, one row per timed camera setup."""
import promptcheck
from roughcut import require, label, number


def validate(key, rows):
    require(isinstance(rows,list) and rows,key+" coverage 需按放映顺序逐镜填写")
    for i,row in enumerate(rows,1):
        require(isinstance(row,dict) and set(row)=={"beats","eye","change"} and
                type(row["beats"]) is int and row["beats"]>0,f"{key} 镜{i} 需正整数拍数、eye 和 change")
        a,b=row["eye"],row["change"]
        require(label(a) and label(b) and a.strip() not in b and b.strip() not in a,
                f"{key} 镜{i} 视觉落点和可见变化须分开")


def schedule(key,job,body,cost):
    rows=job["coverage"]
    validate(key,rows)
    body=promptcheck.timed_action(body,job["seconds"])
    marks=list(promptcheck.RANGE.finditer(body))
    beats=job["beats"]
    require(len(marks)==len(rows) and sum(r["beats"] for r in rows)==len(beats),
            key+" 逐镜时间、镜数和表演拍分配不一致")
    head,tail=map(number,job["handles"])
    spans=[]
    for i,(row,m) in enumerate(zip(rows,marks)):
        name=f"{key} 镜{i+1}"
        text=body[m.end():marks[i+1].start() if i+1<len(marks) else len(body)]
        eye,change=row["eye"],row["change"]
        require(eye in text and change in text and text.index(eye)+len(eye)<=text.index(change),
                name+" 视觉落点或变化缺失、错镜或倒序")
        left=float(m[1])+(head if i==0 else 0)
        right=float(m[2])-(tail if i==len(rows)-1 else 0)
        clock=left
        pos=0
        for _ in range(row["beats"]):
            beat=beats[len(spans)]
            if beat.get("line"):
                found=text.find(beat["line"],pos)
                require(found>=0,name+" 现场台词与表演拍错镜")
                pos=found+len(beat["line"])
            end=round(clock+cost(beat),6)
            spans.append([clock,end])
            clock=end
        require(clock<=right+1e-6,
                f"{name} 需 {clock-left:g} 秒，扣剪余后可用 {right-left:g} 秒，差 {clock-right:g} 秒。调切点、简化动作或拆段")
    return spans


def review(rows, seen, duration, observe):
    require(isinstance(seen,list) and len(seen)==len(rows) and duration, "逐镜观察数量与原分镜不符")
    end=0
    for i,(row,item) in enumerate(zip(rows,seen),1):
        observe(item,["first","result"])
        a,b=number(item.get("in")),number(item.get("out"))
        require(end<=a<b<=duration,f"镜{i} 实片观察时段重叠、倒置或越界")
        require(len({item["first"].strip(),item["result"].strip(),row["eye"].strip(),row["change"].strip()})==4,
                f"镜{i} 按实物写第一眼与后果，不能照搬分镜")
        end=b
