"""Film-only timing rehearsal and pilot selection. No orders, grants or media here."""
from collections import Counter
from roughcut import label, number, require


def validate(sequence):
    shots = sequence["shots"]
    if "pilot" in sequence:
        pilot = sequence["pilot"]
        require(isinstance(pilot, dict) and set(pilot) == {"shot", "test", "fallback"}
                and all(label(v) for v in pilot.values()) and pilot["shot"] in shots
                and pilot["test"].strip() != pilot["fallback"].strip(),
                "pilot 需已登记的 shot、可观察的 test 和不同的简化拍法 fallback")
    if "rough_cut" not in sequence:
        return
    cut = sequence["rough_cut"]
    require(isinstance(cut, dict) and set(cut) == {"target", "clips"}
            and number(cut["target"]) > 0 and isinstance(cut["clips"], list) and cut["clips"],
            "rough_cut 需目标秒数 target 和非空 clips")
    total = 0
    for i, clip in enumerate(cut["clips"], 1):
        require(isinstance(clip, list) and len(clip) == 2 and label(clip[0])
                and clip[0] in shots and number(clip[1]) > 0,
                f"rough_cut 第{i}段需 [已登记的镜段ID, 净占时秒数]")
        total += number(clip[1])
    require(abs(total - cut["target"]) <= 0.001,
            f"粗排合计 {total:g} 秒，目标 {cut['target']} 秒。按成片净时间核对漏段或重叠。")


def asset_priority(pr, preferred):
    """Promote the inputs of a priority asset without adding a synthetic dependency."""
    rank = {key:i for i,key in enumerate(preferred)}
    if rank:
        for key in reversed(pr.order):
            if key in rank:
                for parent in pr.graph[key]:
                    rank[parent] = min(rank.get(parent,len(preferred)),rank[key])
    return rank


def pilot_chain(pr, pilot):
    """Return outstanding prerequisites, including soft joins checked at review time."""
    if not pilot:
        return set()
    stack = [pilot["shot"]]
    active = set()
    shared = pr.data.get("shotmap", {}).get("shared_frames", {})
    while stack:
        key = stack.pop()
        if key in active or (pr.records[key]["phase"] == "approved" and not pr.watch_wait.get(key)):
            continue
        active.add(key)
        stack.extend(pr.graph[key])
        stack.extend(pr.watch_wait.get(key, ()))
        if key in shared:
            stack.append(shared[key]["source"])
    return active


def timing(sequence, pr=None, edit=None):
    """Net editorial occupancy. Source headroom is advisory, never proof of usable footage."""
    cut = sequence["rough_cut"]
    cursor = 0.0
    rows = []
    needs = Counter()
    windows = Counter()
    for key, seconds in cut["clips"]:
        stop = cursor + seconds
        rows.append({"shot":key, "at":[round(cursor, 6), round(stop, 6)]})
        cursor = stop
        needs[key] += seconds
        windows[key] = max(windows[key], seconds)
    result = dict(target=cut["target"], timeline=rows, reserves=sorted(sequence["shots"].keys() - needs.keys()))
    if pr is not None:
        limits = {}
        for key, seconds in needs.items():
            job, record = pr.jobs[key], pr.records[key]
            available = record.get("duration")
            source = "回片时长"
            if available is None:
                available = None if "file" in job else job.get("seconds")
                source = "待核" if available is None else "计划时长"
            stats = dict(needed=round(seconds, 6), basis=source, phase=record["phase"])
            if available is not None:
                handles = 0 if "file" in job else sum(job.get("handles", []))
                net = max(0, available - handles)
                stats.update(net=round(net,6), gap=round(max(0, seconds - net),6))
            # A long file is no help if every planned window cuts through the performance.
            for i, (beat, (start, stop)) in enumerate(zip(job.get("beats", []), job.get("spans", [])), 1):
                if not beat.get("trimmable") and stop - start > windows[key] + .001:
                    stats.setdefault("keep_risks", []).append(dict(
                        beat=i, seconds=round(stop-start,6), longest=windows[key]))
            limits[key] = stats
        result["source_limits"] = limits
    if edit is not None:
        actual = [row["asset"] for row in edit["clips"]]
        result["edit_check"] = dict(target=edit["target"], same_order=actual == [r["shot"] for r in rows],
                                    omitted=sorted(needs.keys() - set(actual)),
                                    added=sorted(set(actual) - needs.keys()))
    return result


def attach(packet, wf, pr):
    """Direct the existing tasks. Keep the preview out of transports and blind first reads."""
    task = packet["task"]
    decisions = wf["decisions"]
    seq = decisions.get("shots", {})
    if task == "scope":
        packet["instructions"] += " 先分清现成可剪、必须实录和需要新做的部分。沿用已定稿、已有素材和明确的交付范围。"
    elif task == "story":
        chosen = decisions["scope"].get("craft", [])
        if "MV" in chosen or "静帧" in chosen:
            packet["instructions"] += " 音乐驱动时按已知时点或实听乐句排全片，未定处可平移。有原图先试剪。"
        elif any(k in chosen for k in ("纪实","产品","教程","图解")):
            packet["instructions"] += " 先对照可用原片确定演示结果和证据缺口，再补允许创作的段落。"
        packet["instructions"] += " 做素材前先把开头、最难读的变化、接缝和结尾连起来试排。"
    elif task == "design":
        packet["instructions"] += (" 从试排反推必要的共用图。已有原件先核，最影响后续的图用 prefer 提前。"
                                   "只为某一镜服务的姿态留到 shots.frames，能靠原片或纯文字完成就不制图。")
    elif task == "shots":
        packet["instructions"] += (
            ' 多段且需控时，可在结果顶层用 rough_cut={"target":8,"clips":[["a",3],["b",5]]} 粗排成片净秒，'
            '只用真实镜段 ID。若其他新生成镜段取决于一处难点，选已有镜段作 pilot={"shot":"b","test":"要看清什么","fallback":"不成立时的简化拍法"}。'
            '先验它及必要上游，不加单。独立镜头不必串行，未选入粗排的备选仍是生产任务，不需制作就删去。')
    if task not in {"plan","preflight","authorize","claim","order","poll","ingest","review","repair",
                    "blocked","edit","render","finish","done"} or not seq:
        return
    # When revising a plan the previous media graph may describe a different set of shots.
    live = pr if "plan" in decisions else None
    pilot = seq.get("pilot")
    if pilot:
        key = pilot["shot"]
        card = dict(pilot)
        if live:
            record = live.records[key]
            card["phase"] = record["phase"]
            card["pending"] = sorted(pilot_chain(live,pilot))
            if record.get("note"):
                card["observation"] = record["note"]
        packet["pilot"] = card
        if task == "review" and packet.get("key") == key:
            packet["instructions"] += " 对照 pilot.test 在原有 note 记具体源秒和实见结果。失败就退回，先评估简化拍法。"
        elif task == "repair" and packet.get("key") == key:
            packet["instructions"] += " 对照实见与 pilot.fallback，回到最早出错处。只改词回 plan，改分镜回 shots。"
        elif task == "plan":
            packet["instructions"] += " pilot 使用正片任务，按真实依赖绑定。不要为试拍额外建单或伪造 wait_for。"
    if "rough_cut" in seq:
        edit = live.source.get("edit") if live and "edit" in decisions else None
        preview = timing(seq, live, edit)
        if task not in ("plan","edit","render","finish","done"):
            # Show shortages across the film before the first order without resending every cut.
            preview.pop("timeline")
            preview["source_limits"] = {k:r for k,r in preview.get("source_limits",{}).items()
                                        if k == packet.get("key") or r.get("gap",0)>0 or "net" not in r or "keep_risks" in r}
        packet["assembly"] = preview
        packet["instructions"] += (" assembly 是纸上粗排。gap 按原速、不复用、扣剪余估算，keep_risks 为比最长窗口还长的受保护表演。"
                                   "新拍前核对缺口、保留段、备选 reserves 与有意复用。实际剪点按实物调整，变动有据即可。")
