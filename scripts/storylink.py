"""Link supplied source excerpts to the actual request, performance and selected event."""
import promptcheck
from roughcut import require, label, span


def limits(body, beat):
    """Constrain ordered proof lookup to the declared shot, including repeated lines."""
    cuts=promptcheck.scene_cuts(body)
    if cuts:
        if "shot" not in beat:
            return cuts[0][0],cuts[-1][1]
        n=beat["shot"]
        require(type(n) is int and 1<=n<=len(cuts),beat["id"]+" 找不到镜次")
        return cuts[n-1][:2]
    if "shot" not in beat:
        return 0,len(body)
    marks = [m.start() for m in promptcheck.SHOT.finditer(body)] or [0]
    n = beat["shot"]
    require(type(n) is int and 1 <= n <= len(marks), beat["id"]+" 找不到镜次")
    return marks[n-1],(marks+[len(body)])[n]


def review_beat(data, b, job, beat, lanes):
    key = b["id"]
    if "shot" in b:
        body=job["prompt"].split("【逐镜演绎】")[-1].split("【全局约束】")[0]
        lo,hi=limits(body,b)
        require(b["proof"] in body[lo:hi], key+" 证据落错镜次")
        cuts=promptcheck.scene_cuts(body,job.get("seconds"))
        timing=(None,*cuts[b["shot"]-1][2:]) if cuts else promptcheck.RANGE.match(body[lo:hi])
        if timing:
            start,end=job["spans"][b["beat"]-1]
            require(max(start,float(timing[1]))<min(end,float(timing[2]))-1e-7,
                    key+" 指定镜次与表演拍时间不重叠")
            require(float(timing[1])<=start+1e-5 and end<=float(timing[2])+1e-5,
                    key+" 表演拍跨出镜次，请按 coverage 重新排时")
    if lanes or "lane" in b:
        lane = b.get("lane")
        require(label(lane) and lane in lanes, key+" 缺有效分线")
        require(set(lanes[lane]) <= set(b.get("expect",{})), key+" 同线入镜漏核状态")
        other = {s for k, keys in lanes.items() if k != lane for s in keys}
        require(not other.intersection(b.get("change",{})), key+" 越线改写状态")
        require(not other.intersection(b.get("expect",{})) and
                not any(other.intersection(group) for group in b.get("together",[])),key+" 越线读取状态")
    av = b.get("av", {})
    require(isinstance(av, dict) and not set(av).difference(
        ["light","color","frame","sound","voice"]), key+" 未知视听项")
    setup = job["prompt"].split("【逐镜演绎】")[0].split("【整体设定】")[-1]
    if "【整体设定】" not in job["prompt"]:
        setup = ""
    for channel, excerpt in av.items():
        evidence = [b["proof"]]
        if channel in ("color","light","sound"):
            evidence.append(setup)
        if channel == "voice":
            require(beat.get("line") or beat.get("voice"), key+" 缺发声事件")
            if beat.get("voice"):
                v = data["jobs"][beat["voice"]]
                evidence = [v.get("delivery",""),v.get("transcript","")]
            else:
                evidence.append(data["voices"][beat["speaker"]]["tone"])
        require(label(excerpt) and any(excerpt in part for part in evidence),
                key+" 缺视听证据 "+channel)


def lanes_for(book):
    lanes = book.get("lanes", {})
    require(isinstance(lanes,dict), "lanes 须为分线与状态键的映射")
    seen = set()
    for name, keys in lanes.items():
        require(label(name) and isinstance(keys,list) and keys and
                all(label(k) and k in book["world"] for k in keys), "分线缺起始事实")
        require(not seen.intersection(keys) and len(keys)==len(set(keys)), "分线状态键重复")
        seen.update(keys)
    return lanes


def check_cut(clip, key, spans, entries):
    """Compare only shared boundary declarations. A clip can cover several beats."""
    if not entries:
        return
    first, last = entries[0], entries[-1]
    if abs(clip["src"][0]-spans[first["beat"]-1][0]) < 1e-5:
        for field, val in clip.get("enter_state",{}).items():
            if field in first.get("expect",{}):
                require(first["expect"][field]==val,key+" 剪辑入态与关键拍矛盾 "+field)
    if abs(clip["src"][1]-spans[last["beat"]-1][1]) < 1e-5:
        ending = {**last.get("expect",{}),**last.get("change",{})}
        for field, val in clip.get("leave_state",{}).items():
            if field in ending:
                require(ending[field]==val,key+" 剪辑出态与关键拍矛盾 "+field)


def review_locks(data, spec, rows):
    jobs = data["jobs"]
    links = {b["id"]: b for b in data.get("direction",{}).get("beats",[])}
    for lock in data.get("locks",[]):
        asset, text = lock.get("asset"), lock.get("text")
        require(label(text) and label(asset) and asset in jobs, "缺少锁定原句或关联任务")
        job = jobs[asset]
        require(text in job.get("prompt",job.get("transcript","")), asset+" 锁定内容缺失 "+text)
        if "source" in lock:
            source = data.get("script",data.get("brief"))
            require(label(source) and label(lock["source"]) and lock["source"] in source,
                    asset+" 锁定出处与原稿不符")
            if "speaker" in lock:
                require(text in lock["source"],asset+" 锁定台词在原稿出处中缺失")
        if "source" in lock and job["kind"]=="video" and "file" not in job:
            require("at" in lock,asset+" 原稿映射缺关键拍")
        if "event" in lock:
            require(label(lock["event"]),asset+" 锁定事件名为空")
        ref = None
        if "at" in lock or "speaker" in lock:
            at = lock.get("at")
            require(label(at) and at in links, asset+" 锁定项缺对应关键拍")
            ref = links[at]
            beat = jobs[ref["asset"]]["beats"][ref["beat"]-1]
            if job["kind"] == "video":
                require(asset==ref["asset"] and text in ref["proof"],at+" 锁定内容未落实到对应拍")
                if "speaker" in lock:
                    require(label(lock["speaker"]) and lock["speaker"]==beat.get("speaker")
                            and text==beat.get("line"),at+" 原句或发声人错位")
            else:
                require(job["kind"]=="voice" and beat.get("voice")==asset,at+" 后配声源错位")
                if "speaker" in lock:
                    require(label(lock["speaker"]) and job.get("speaker")==lock["speaker"],
                            at+" 后配身份错位")
        if spec is None:
            continue
        selected = spec["clips"] + spec.get("voices",[])
        if job["kind"]=="music":
            import editfx
            selected=editfx.music_items(spec)
        items = [i for i in selected if i["asset"]==asset]
        if job["kind"] in ("voice","video","music"):
            require(items, "锁定内容未入剪 "+asset)
        if "event" not in lock:
            continue
        event = lock["event"]
        if ref and job["kind"]=="video":
            x,y = span(spec.get("observed_spans",{}).get(asset,job["spans"])[ref["beat"]-1])
            require(any(("clip" not in ref or i["id"]==ref["clip"]) and
                        i["src"][0]<=x and y<=i["src"][1] and any(
                        e[0]==event and min(y,e[2])-max(x,e[1])>1e-6 for e in i.get("events",[]))
                        for i in items), at+" 剪辑事件未落在锁定拍 "+event)
        elif ref and job["kind"]=="voice":
            video=jobs[ref["asset"]]
            x,y=span(spec.get("observed_spans",{}).get(ref["asset"],video["spans"])[ref["beat"]-1])
            picture=[r for c,r in zip(spec["clips"],rows) if c["asset"]==ref["asset"]
                     and ("clip" not in ref or c["id"]==ref["clip"]) and r["src_in"]<=x and y<=r["src_out"]]
            require(any(i.get("cue")==event and min(i["at"]+i["src"][1]-i["src"][0],y+r["dst_in"]-r["src_in"])
                        - max(i["at"],x+r["dst_in"]-r["src_in"])>1e-6 for i in items for r in picture),
                    at+" 声音事件未落在锁定拍 "+event)
        else:
            require(any(i.get("cue")==event or any(e[0]==event for e in i.get("events",[]))
                        for i in items),"锁定事件缺失或来源错误 "+event)

