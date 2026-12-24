"""Shared asset measurements, one-axis clearances and optional same-frame observations."""
import argparse
import json
from pathlib import Path
from roughcut import label, number, require


def calculate(book):
    require(isinstance(book,dict) and set(book)=={"unit","sizes","pairs"} and label(book["unit"]),
            "dimensions 需共同单位 unit、尺寸 sizes 和关系 pairs")
    sizes,pairs=book["sizes"],book["pairs"]
    require(isinstance(sizes,dict) and sizes and isinstance(pairs,dict) and pairs,"尺寸与关系不能为空")
    for name,value in sizes.items():
        require(label(name) and number(value)>0,name+" 尺寸须为正数")
    result={}
    for name,r in pairs.items():
        require(label(name) and isinstance(r,dict) and set(r)<={"a","b","gap","jobs"} and
                r.get("a") in sizes and r.get("b") in sizes and r["a"]!=r["b"],name+" 缺两个不同的有效测量项")
        a,b=r["a"],r["b"]
        x,y=sizes[a],sizes[b]
        if "gap" in r:
            low,high=r["gap"]
            require(low is not None or high is not None,name+" 缺净余量界限")
            require((low is None or number(low)<=y-x+1e-8) and (high is None or y-x<=number(high)+1e-8),
                    f"{name} {b}减{a}为 {y-x:g}{book['unit']}，不符合动作净余量 {r['gap']}")
        where=r.get("jobs",[])
        require(isinstance(where,list) and all(label(k) for k in where) and len(set(where))==len(where),
                name+" 任务列表无效")
        u=book["unit"]
        result[name]=dict(ratio=x/y,gap=round(y-x,9),text=f"{a}{x}{u}，{b}{y}{u}")
    return result


def prepare(data):
    book=data["dimensions"]
    table=calculate(book)
    design=data.setdefault("design",{})
    for name,row in table.items():
        token="尺度_"+name
        require(token not in design,"保留的尺寸变量重名 "+token)
        design[token]=row["text"]
    return table


def validate(data,table):
    for name,r in data["dimensions"]["pairs"].items():
        for key in r.get("jobs",[]):
            job=data["jobs"].get(key,{})
            require(job.get("kind") in ("image","video") and "file" not in job and
                    table[name]["text"] in job.get("prompt",""),name+" 未传到最终图像或视频正文 "+key)


def expected(plan,key,obs,cache):
    import framing, perspective
    match=obs["projection"]
    require(isinstance(match,dict) and set(match)=={"shot","at"} and plan and "previs" in plan,
            "透视复测需预演工程、镜号和对应采样时间")
    at=number(match["at"])
    pair=plan["dimensions"]["pairs"][key]
    candidates=[]
    for i,doc in enumerate(perspective.boards(plan)):
        if not any(s["name"]==match["shot"] for s in doc["shots"]):
            continue
        if i not in cache:
            cache[i]=framing.simulate(doc)["frames"]
        t=at*doc["fps"]
        require(abs(t-round(t))<1e-6 and 0<=round(t)<len(cache[i]),"预演时间不在采样格")
        frame=cache[i][round(t)]
        require(frame["shot"]==match["shot"],"预演时刻不属该镜")
        for row in frame["projection"]:
            if row["axis"]==obs["axis"] and all(
                    doc["rulers"][row[k]].get("size")==pair[k] for k in ("a","b")):
                candidates.append(row["screen"])
    require(len(candidates)==1,"未定位到唯一同轴投影，检查尺寸对、顺序和采样时刻")
    return candidates[0]


def measure(table, observations, plan=None):
    """Two endpoint pairs in the same frame on a common projected axis."""
    out=[]
    cache={}
    for obs in observations:
        key=obs["pair"]
        require(key in table and label(obs["frame"]) and type(obs["comparable"]) is bool,"观察缺关系、帧号或可比性")
        result=dict(frame=obs["frame"],pair=key)
        if not obs["comparable"]:
            require(label(obs.get("reason")),"不可比较须给原因")
            result.update(status="未核",reason=obs["reason"])
        else:
            def distance(points):
                a,b=map(number,points)
                require(a!=b and min(a,b)>=0,"像素端点无效")
                return abs(a-b)
            require(obs["axis"] in ("x","y") and label(obs["basis"]),"需标明测量轴和可比依据")
            value=distance(obs["a"])/distance(obs["b"])
            target=table[key]["ratio"]
            if "projection" in obs:
                target=expected(plan,key,obs,cache)
                result.update(expected_screen=target,world=table[key]["ratio"],projection=obs["projection"])
            error=value/target-1
            tol=number(obs["tolerance"])
            require(0<=tol<1,"相对容差无效")
            result.update(status="复查" if abs(error)>tol+1e-9 else "容差内",
                          measured=value,relative_error=error)
        out.append(result)
    return out


if __name__=="__main__":
    import director
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("--observations",type=Path)
    args=parser.parse_args()
    try:
        doc=director.read(args.plan)
        plan=doc.get("plan",doc)
        table=calculate(plan["dimensions"])
        if "jobs" in plan:
            director.execute("plan",plan=plan)
        checks=measure(table,director.read(args.observations),plan) if args.observations else []
        print(json.dumps(dict(pairs=table,checks=checks,submitted=False),ensure_ascii=False,indent=2))
        if any(r["status"]!="容差内" for r in checks):
            raise SystemExit(1)
    except (OSError,ValueError,KeyError,TypeError) as e:
        parser.error(str(e))
