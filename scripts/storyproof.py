"""Validate explicit direction notes against compiled prompts and actual cut selections."""
import storylink
from roughcut import label, number, require, span


def facts(value, where):
    require(isinstance(value, dict) and all(label(k) and label(v) for k, v in value.items()),
            where + " 状态须为命名的非空文字")
    return value


def review(data, rows=None):
    if "direction" not in data:
        return
    book = data["direction"]
    require(isinstance(book, dict) and set(book) - {"lanes"} == {"world", "beats"}, "direction 需 world 与 beats")
    state = facts(book["world"], "world").copy()
    beats = book["beats"]
    require(isinstance(beats, list) and beats, "direction 缺关键拍")
    lanes = storylink.lanes_for(book)
    chosen = {}
    seen, cited, end_times = set(), {}, {}
    last = -1
    if rows is not None:
        spec = data["edit"]
        clips = spec["clips"]
        rows = [r for r in rows if r["track"]=="picture"]
        require(len(rows)==len(clips), "剪辑画面轨不完整")
    for b in beats:
        require(isinstance(b, dict) and label(b.get("id")), "关键拍缺 id")
        key = b["id"]
        def check(ok, msg):
            require(ok, key + " · " + msg)
        check(key not in seen, "标识重复")
        check(not set(b).difference("id asset beat proof after expect change cause visible business "
                                   "absent mouth min_time clip together lane shot av".split()), "未知检查字段")
        job = data["jobs"].get(b["asset"])
        idx = b["beat"]
        check(job and job["kind"] == "video" and type(idx) is int and
              1 <= idx <= len(job.get("beats", [])), "找不到生成任务或表演拍")
        i = idx - 1
        beat = job["beats"][i]
        proof = b["proof"]
        check(label(proof), "需引用可见或可听证据")
        prompt = job["prompt"].split("【逐镜演绎】")[-1].split("【全局约束】")[0]
        cited.setdefault(b["asset"], []).append((i, proof, key, b))
        check(proof in prompt, "逐镜正文未承载证据 " + proof)
        after = b.get("after", [])
        check(isinstance(after, list) and all(label(k) and k in seen for k in after),
              "铺垫尚未出现 " + str(after))
        for name, value in facts(b.get("expect", {}), key).items():
            check(state.get(name) == value, f"{name} 应接 {state.get(name, '未交代')}，却写成 {value}")
        change = facts(b.get("change", {}), key)
        if change:
            check(label(b.get("cause")) and b["cause"] in proof, "状态变化缺正文动作或时间依据")
        for group in b.get("together", []):
            check(isinstance(group,list) and len(group)>=2 and all(label(f) for f in group),
                  "接触组须列两个以上世界位置键")
            check(all(f in state for f in group), "接触前缺位置")
            check(len({state[f] for f in group})==1, "接触双方未到同一位置 "+str(group))
        storylink.review_beat(data, b, job, beat, lanes)
        state.update(change)
        visible, absent = b.get("visible", []), b.get("absent", [])
        for actors in (visible, absent):
            check(isinstance(actors, list) and all(label(w) for w in actors), "人物列表格式错误")
        check(not set(visible).intersection(absent), "禁入人物被列在画内")
        business = facts(b.get("business", {}), key)
        check(set(business)==set(visible), "画内关键人物需各有表演或有意静止")
        for actor, action in business.items():
            check(action in proof, actor+" 的表演未写进正文")
        if beat.get("voice") and data["jobs"][beat["voice"]].get("track") in ("inner","narration"):
            check(b.get("mouth","画外")=="画外","心声或旁白声源不能分配可见口型")
        if "mouth" in beat and "mouth" in b:
            check(beat["mouth"]==b["mouth"],"表演拍与镜头证据的口型归属冲突")
        if beat.get("line") or "mouth" in b:
            mouth = b.get("mouth")
            check(label(mouth), "声明可见口型，或填画外")
            if beat.get("line"):
                check(beat["line"] in proof, "此拍对白不在证据中")
                actor = data["voices"][beat["speaker"]].get("actor",beat["speaker"])
                check(mouth == "画外" or (mouth == actor and mouth in visible),
                      "动嘴者与说话人不符")
            else:
                who = data["jobs"][beat["voice"]].get("speaker") if beat.get("voice") else None
                actor = data.get("voices",{}).get(who,{}).get("actor",who)
                check(mouth == "画外" or (mouth in visible and actor==mouth), "缺对应声源")
        minimum = number(b.get("min_time", 0))
        check(minimum >= 0, "最短时间不可为负")
        start, end = job["spans"][i]
        check(end-start+.00001 >= minimum, "计划时间吞掉表演或余韵")
        if rows is not None:
            x,y = span(spec.get("observed_spans",{}).get(b["asset"],job["spans"])[i])
            hits = []
            for j,(clip,row) in enumerate(zip(clips, rows)):
                if clip["asset"]!=b["asset"] or ("clip" in b and clip["id"]!=b["clip"]):
                    continue
                if row["src_in"] > x+.00001 or row["src_out"] < y-.00001:
                    continue
                offset = row["dst_in"]-row["src_in"]
                # A protected hold must survive the adjacent dissolves.
                clear_in = max(x+offset, rows[j-1]["dst_out"] if j else 0)
                clear_out = min(y+offset, rows[j+1]["dst_in"] if j+1<len(rows) else y+offset)
                if clear_out>clear_in and clear_out-clear_in+.00001 >= minimum:
                    hits.append((x+offset,y+offset,clip))
            check(len(hits)==1, "未完整入剪、净时长不足或重复出现，请核区间或指定 clip")
            a,z,used = hits[0]
            if lanes:
                check(used.get("lane","主线")==b["lane"], "关键拍与剪辑分线矛盾")
                chosen.setdefault(used["id"],[]).append(b)
            check(a+.00001>=last, "放映顺序与申报不符")
            check(all(end_times[k] <= a+.00001 for k in after), "揭示早于铺垫结束")
            end_times[key],last=z,a
        seen.add(key)
    if rows is not None and lanes:
        for clip in clips:
            asset = clip["asset"]
            if clip["id"] in chosen:
                spans = spec.get("observed_spans",{}).get(asset,data["jobs"][asset]["spans"])
                storylink.check_cut(clip,clip["id"],spans,chosen[clip["id"]])
    for asset, parts in cited.items():
        prompt=data["jobs"][asset]["prompt"].split("【逐镜演绎】")[-1].split("【全局约束】")[0]
        cursor=0
        for _, text, name, b in sorted(parts,key=lambda x:x[0]):
            lo,hi=storylink.limits(prompt,b)
            start=prompt.find(text,max(lo,cursor),hi)
            require(start>=0,name+" 证据顺序、重复次数与源片表演拍不符")
            cursor=start+len(text)


