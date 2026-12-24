"""Verify explicit visual handoffs across a selected run of shots, including close-ups."""
from roughcut import require,label


def connect(data,bodies):
    spec=data["shotmap"]
    ids=[s["id"] for s in spec["shots"]]
    shots={s["id"]:s for s in spec["shots"]}
    links=spec["scale_links"]
    require(isinstance(links,dict) and links,"scale_links 缺视觉关系")
    for name,rule in links.items():
        start,end=ids.index(rule["from"]),ids.index(rule["to"])
        require(label(name) and start<end and label(rule.get("keep")),name+" 缺连续范围或尺度意图")
        steps=rule["steps"]
        require(set(steps)==set(ids[start:end+1]),name+" 区间内漏镜或多镜")
        pair=rule.get("pair")
        if pair is not None:
            require(pair in data.get("dimensions",{}).get("pairs",{}),name+" 未知尺寸关系")
        previous=None
        anchors=set()
        for sid in ids[start:end+1]:
            s=shots[sid]
            key=s["job"]
            r=steps[sid]
            why=name+" "+sid
            mode=r["mode"]
            location=(key,s["lane"],s["scene"])
            if mode=="pause":
                require(previous==location and sid!=rule["to"] and label(r.get("reason")),
                        why+" 暂离需有前镜、理由和后续重建")
                previous=None
                anchors=set()
                continue
            require(mode in ("establish","carry","reset"),why+" 尺度交接方式无效")
            require((sid==rule["from"])==(mode=="establish"),why+" 首镜须建立尺度")
            proof=r["proof"]
            refs=r["anchors"]
            require(label(proof) and proof in bodies[sid] and proof in data["jobs"][key]["prompt"],
                    why+" 本镜提交正文缺比例证据")
            require(isinstance(refs,list) and len(set(refs))>=2 and
                    all(label(x) and x in proof for x in refs) and
                    not any(x!=y and x in y for x in refs for y in refs),
                    why+" 需两个可区分且同在证据中的可见参照")
            if mode=="carry":
                require(previous==location,why+" 换生成段、跨场或暂离后须独立重建比例")
                require(anchors.intersection(refs),why+" 与前镜没有共用可见参照")
            if pair is not None:
                require(data["design"]["尺度_"+pair] in data["jobs"][key]["prompt"],
                        why+" 本生成段未继承尺寸")
            previous=location
            anchors=set(refs)
            target=name+" · "+sid
            flow=data.setdefault("flow",{})
            require(target not in flow,why+" 自动目标与 flow 重名")
            flow[target]=dict(job=key,shot=sid,cue=proof,keep=rule["keep"],
                              change=r.get("change","允许景别改变，保留本镜比较依据"),
                              mark=r.get("mark",target))


def order(data,table):
    """Do not let the edit reverse a declared progression of comparison shots."""
    for name,rule in data.get("shotmap",{}).get("scale_links",{}).items():
        last=-1
        for s in data["shotmap"]["shots"]:
            sid=s["id"]
            step=rule["steps"].get(sid)
            if step and step["mode"]!="pause":
                row=table[name+" · "+sid]
                a,b=row["at"]
                require(a>=last-1e-6,name+" "+sid+" 成片比例交接错序或重叠")
                last=b
