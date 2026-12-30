"""Audience intent, adjacent shot evidence and a spoiler-free first viewing."""
from copy import deepcopy
import unicodedata
import roughcut
from roughcut import label, require, span
from production_plan import timeline

MODES = ("auto", "story", "sensory", "hybrid")


def validate(wf, story, observe):
    mode = wf.get("mode", "auto")
    if mode != "auto":
        require("spine" in story, "按放映顺序交 spine，纯感知片可无人物")
    if "experience" not in story and (wf.get("map_version", 0)<2 or "spine" not in story):
        return
    book = story.get("experience")
    require("spine" in story and isinstance(book,dict) and set(book)=={"turns","joins"},
            "缺 experience.turns 和 joins，需先排观众体验与接镜")
    beats = {b["id"]:b for b in story["spine"]["beats"]}
    order = list(beats)
    turns, joins = book["turns"], book["joins"]
    require(isinstance(turns,dict) and turns and turns.keys()<=beats.keys(), "体验转折需对应实际拍")
    require(isinstance(joins,dict) and joins.keys()<=beats.keys(), "接镜以承接拍编号登记，首拍键表示尾接首")
    kinds = set()
    for k,t in turns.items():
        observe(t, ["kind","before","after","signal","misread"])
        require(t["kind"] in ("story","sensory"), k+" 区分叙事或感知")
        kinds.add(t["kind"])
        require(len({t[n].strip() for n in ("before","after","misread")})==3,k+" 变化与反例不能相同")
        require(t["signal"] in beats[k]["proof"], k+" 观众判断缺声画证据")
        if t["kind"]=="sensory":
            observe(t, ["open"])
        if "setup" in t:
            require(t["setup"] in order[:order.index(k)], k+" 铺垫不能晚于感受变化")
    if mode!="auto":
        expected={"sensory","story"} if mode=="hybrid" else {mode}
        require(kinds==expected, "转折未覆盖所选叙事或感知类型")
    for k,j in joins.items():
        observe(j, ["kind","out","into","axis"])
        require(j["kind"] in ("接续","变形","断裂"),k+" 接镜类型不明")
        prev = beats[order[order.index(k)-1]]
        require(j["out"] in prev["proof"] and j["into"] in beats[k]["proof"],
                k+" 接镜两端必须落入前后演绎")
        if j["kind"]!="接续":
            observe(j, ["reason"])


def joins(story):
    """Playback edges only. An explicit join on the first beat closes the loop."""
    beats = story["spine"]["beats"]
    links = story["experience"]["joins"]
    for i, beat in enumerate(beats):
        k = beat["id"]
        if k in links:
            yield beats[i-1]["id"], k, links[k]


def loop_start(story):
    if "experience" in story:
        first = story["spine"]["beats"][0]["id"]
        if first in story["experience"]["joins"]:
            return first


def seams(story, linked):
    book = story.get("experience")
    if not book:
        return
    prev = None
    for b in story["spine"]["beats"]:
        k = b["id"]
        loc = linked[k]["asset"], linked[k]["shot"]
        if prev and prev!=loc:
            require(k in book["joins"], k+" 缺跨镜或跨生成段接缝")
        prev = loc


def local_basis(story,row):
    """Protect this take and both ends of its joins, not other takes' prose."""
    spine=story["spine"]
    ids={link["id"] for link in row["story_beats"]}
    beats=[b for b in spine["beats"] if b["id"] in ids]
    keys={k for b in beats for group in ("expect","change","entity_hidden") for k in b.get(group,{})}
    return dict(beats=beats,world=spine["world"],lanes=spine.get("lanes"),
                relations=[r for r in spine["relations"] if r["at"] in ids],
                rules={k:v for k,v in story.get("entity_states",{}).items() if k in keys},
                experience=prompts(story,ids))


def prompts(story, ids):
    book = story["experience"]
    needs = {b["id"]:{} for b in story["spine"]["beats"] if b["id"] in ids}
    for k in needs:
        if k in book["turns"]:
            needs[k]["effect"]=book["turns"][k]
    for prev,k,j in joins(story):
        if prev in ids:
            needs[prev]["tail"]=j
        if k in ids:
            needs[k]["head"]=j
    return needs


def footage(needs, seen, observe):
    for k,fields in needs.items():
        observe(seen[k],list(fields))
        for name,target in fields.items():
            value = seen[k][name].strip()
            require(value not in target.values() and value!=seen[k]["seen"].strip(),
                    k+" 按实际回片独立填写 "+name)


def cast_evidence(groups,seen,observe):
    for event,people in groups.items():
        entries=seen[event].get("actors")
        require(isinstance(entries,dict) and entries.keys()==people.keys(),
                event+" 多人同拍须分开记录人物与动作 actors")
        for who,action in people.items():
            row=entries[who]
            observe(row,["mark","action"])
            require(row["action"].strip() not in people.values() and
                    row["mark"].strip()!=row["action"].strip(),event+" 按实片区分人物与动作 "+who)
        marks=[axis_value(r["mark"]) for r in entries.values()]
        require(all(marks) and len(set(marks))==len(marks),event+" 同框识别依据重复，补站位或个体特征")


def axis_value(text):
    # Preserve signs, spaces between words, measurements and left/right distinctions.
    return " ".join(unicodedata.normalize("NFKC",text).split()).rstrip("。.!！").strip()


def check_pairs(story, records, shots, pending=None):
    if "experience" not in story:
        return
    actual={}
    for key,row in shots.items():
        if pending is not None and records[key].get("phase")!="approved":
            continue
        for item in row.get("story_beats",[]):
            actual[item["id"]]=records[key]["story_seen"][item["id"]]
    if pending is not None:
        actual.update(pending)
    for prev,k,j in joins(story):
        if k in actual and prev in actual:
            left,right=axis_value(actual[prev]["tail"]),axis_value(actual[k]["head"])
            require(left and right,k+" 缺接镜实见")
            if j["kind"]!="断裂":
                require(left==right, f"{prev} → {k} 实片{j['axis']}不接，核两端或回退")
            else:
                require(left!=right,k+" 计划断裂的维度没有改变")


def first_packet(cur,ticket,revision,strict,loop=False):
    # Do not forward decisions, filenames of sources, prompt, notes or intended readings.
    return dict(task="first_read",step="finish",stage=7,ticket=ticket,revision=revision,
                render={k:cur[k] for k in ("path","sha256","duration")},guides=[],
                independent_required=strict,
                instructions=("连放两轮，按单轮时间记录，覆盖片头与片尾。" if loop else "")+
                "仅交成片给未接触创作资料的观看者。首次通看后按成片秒记录变化、感受和疑点。"
                "提交 sha256、source(独立观众/隔离会话/创作侧复核)、basis、moments=[{span:[起,止],seen,felt,doubt}]。"
                "如已知创作意图只能标创作侧复核，明确要求独立时不可代替。无实际观看不得提交。")


def check_wrap(cur, rows):
    require(rows[0]["span"][0]<=.001 and rows[-1]["span"][1]>=cur["duration"]-.001,
            "循环接缝需引用覆盖成片开头和结尾的实看记录")


def read_first(cur, result, strict, observe, required=(), loop=False):
    require(result.get("sha256")==cur["sha256"],"首看版本不符")
    source=result.get("source")
    require(source in ("独立观众","隔离会话","创作侧复核"),"须标明观看者来源")
    require(not strict or source!="创作侧复核","缺独立观看者，不能由创作者代签")
    observe(result,["basis"])
    rows=result.get("moments")
    require(isinstance(rows,list) and rows,"缺首看记录")
    end=0
    for r in rows:
        observe(r,["seen","felt","doubt"])
        require(isinstance(r.get("span"),list) and len(r["span"])==2,"缺成片时间")
        x,y=span(r["span"])
        require(end<=x<y<=cur["duration"]+.001 and r["seen"].strip()!=r["felt"].strip(),
                "首看时段倒置、重叠或事实和感受混写")
        end=y
    for a,b in required:
        require(any(max(a,r["span"][0]) < min(b,r["span"][1]) for r in rows),
                "首看记录漏段，请按实际观看补足时间范围，未读清的保留疑点")
    if loop:
        check_wrap(cur, rows)
    cur["first_read"]=deepcopy(result)


def windows(pr):
    spec=timeline(pr.data,pr.records)
    rows=[r for r in roughcut.plan(spec,pr.base,False)[0] if r["track"]=="picture"]
    ranges={}
    assigned = {b["id"]:b for b in pr.data.get("direction",{}).get("beats",[])}
    for c,row in zip(spec["clips"],rows):
        for k,e in pr.records[c["asset"]].get("story_seen",{}).items():
            owner = assigned.get(k, {})
            if owner.get("asset",c["asset"]) != c["asset"] or owner.get("clip", c["id"]) != c["id"]:
                continue
            x,y=e["span"]
            if row["src_in"]<=x+.00001 and row["src_out"]>=y-.00001:
                delta=row["dst_in"]-row["src_in"]
                ranges[k]=[x+delta,y+delta]
    return ranges


def compare(cur,book,ranges,findings,observe,loop=None):
    first=cur["first_read"]
    require(first["sha256"]==cur["sha256"],"首看版本已失效")
    targets=book["turns"].keys() | book["joins"].keys()
    require(isinstance(findings,dict) and findings.keys()==targets,"逐项比对首看与接镜，缺项不能终验")
    cited={}
    for k,r in findings.items():
        observe(r,["decision","reason"])
        refs=r.get("moments")
        rows=first["moments"]
        require(isinstance(refs,list) and refs and all(type(i) is int and 1<=i<=len(rows) for i in refs),
                k+" 首看记录索引错误")
        require(k in ranges,k+" 缺成片实测定位")
        a,b=ranges[k]
        hits={i for i in refs if max(a,rows[i-1]["span"][0]) < min(b,rows[i-1]["span"][1])}
        require(hits,k+" 首看未覆盖成片中的该拍")
        if k==loop:
            check_wrap(cur, [rows[i-1] for i in sorted(refs)])
        if "at" in r:
            at=roughcut.number(r["at"])
            require(a<=at<b and any(rows[i-1]["span"][0]<=at<rows[i-1]["span"][1] for i in hits),
                    k+" 终审定位不在首看与该拍的交集")
        if len(hits)==1:
            cited.setdefault(next(iter(hits)),[]).append(k)
        if k in book["joins"]:
            observe(r,["cut"])
            require(r["cut"]!=book["joins"][k]["axis"], k+" 缺剪后接缝实见")
        t=book["turns"].get(k)
        if t:
            observe(r,["contrast"])
            require(r["contrast"] not in t.values(), k+" 缺对误读的实际辨别")
        require(r["decision"]=="成立" or (r["decision"]=="开放解读" and t and t["kind"]=="sensory"),
                k+" 待核或误读，退回最早失真层")
    for group in cited.values():
        if len(group)>1:
            require(all("at" in findings[k] for k in group) or
                    max(ranges[k][0] for k in group)<min(ranges[k][1] for k in group),
                    "多处独立证据共用同一首看段，逐项补成片秒 at "+str(group))
    cur["comparison"]=deepcopy(findings)
