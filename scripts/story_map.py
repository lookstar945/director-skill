"""Trace the supplied text into a rehearsal, then the existing direction/beat and edit checks."""
from copy import deepcopy
import re
from production_plan import ID
from roughcut import label, number, require, span
from storyproof import facts
import script_continuity
from visual_gate import endpoint, layout_only


def names(items):
    return isinstance(items,list) and all(label(s) for s in items) and len(set(items))==len(items)


def need_map(wf):
    return bool(wf.get("source_text") or (wf.get("map_version") and wf["until"]=="film" and
                any(a["role"]=="character" for a in wf["required"].values())))


def details(look):
    return [s.strip() for s in re.split(r"[,，;；。\n]",look) if s.strip()]


def validate(wf,story,observe):
    creative = wf.get("prompt_version") == 2 and wf.get("adaptation") == "creative"
    if "spine" not in story:
        require(not need_map(wf) and not (wf.get("map_version") and wf["until"]=="film"
                and len(story["context"].get("people",{}))>=2),"原故事尚未逐项排演，缺 story.spine")
        return
    spine=story["spine"]
    require(isinstance(spine,dict) and set(spine)-{"lanes","carry_lane"}=={"parts","world","relations","beats"},
            "spine 需原文 parts、初态 world、人物关系 relations 和顺序 beats")
    people=story["context"].get("people",{})
    for who,person in people.items():
        observe(person,["look"])
    state=facts(spine["world"],"world").copy()
    require(state,"缺世界初态")
    import storylink
    lanes=storylink.lanes_for(spine)
    if lanes or "carry_lane" in spine:
        require(spine.get("carry_lane") in lanes,"分线须用 carry_lane 指明跨集沿用哪一条线")
    events=spine["beats"]
    require(isinstance(events,list) and events,"缺剧情拍")
    by_id={}
    cursor=0
    for i,b in enumerate(events):
        observe(b,["id","proof","view"])
        key=b["id"]
        require(ID.fullmatch(key) and key not in by_id,key+" 剧情编号无效或重复")
        require(number(b.get("seconds"))>0,key+" 缺预排秒数")
        require(0<=number(b.get("min_time",0))<=b["seconds"],key+" 读清时长超过预排")
        if i:
            observe(b,["bridge"])
        pos=story["剧本"].find(b["proof"],cursor)
        require(pos>=0,key+" 剧本漏拍、重复引用或演出顺序不符")
        cursor=pos+len(b["proof"])
        needs=facts(b.get("need",{}),key)
        require(all(ID.fullmatch(k) for k in needs),key+" 素材 ID 不合法")
        if not needs and not creative:
            observe(b,["no_asset"])
        actions=facts(b.get("business",{}),key)
        require(actions.keys()<=people.keys() and all(v in b["proof"] for v in actions.values()),
                key+" 未登记角色或人物动作没有进入剧本")
        after=b.get("after",[])
        require(names(after) and set(after)<=by_id.keys(),key+" 铺垫未出现")
        expected=facts(b.get("expect",{}),key)
        if lanes:
            lane=b.get("lane")
            require(label(lane) and lane in lanes,key+" 缺分线")
            local=set(lanes[lane])
            require(local<=expected.keys(),key+" 分线入态不完整")
            foreign={field for name,keys in lanes.items() if name!=lane for field in keys}
            require(not foreign.intersection(expected) and not foreign.intersection(b.get("change",{}))
                    and not any(foreign.intersection(group) for group in b.get("together",[])),
                    key+" 越线读取或改写状态")
        for field,val in expected.items():
            require(state.get(field)==val,f"{key} {field} 前态应为 {state.get(field,'未交代')}，不能接 {val}")
        for group in b.get("together",[]):
            require(names(group) and len(group)>1 and set(group)<=state.keys()
                    and len({state[f] for f in group})==1,key+" 接触双方未到同一位置")
        change=facts(b.get("change",{}),key)
        if change:
            require(label(b.get("cause")) and b["cause"] in b["proof"],key+" 状态改变缺动作证据")
        state.update(change)
        by_id[key]=b
    parts=spine["parts"]
    # A brief with no script need not be transcribed as a fictional source.
    free = creative and not wf.get("source_text") and parts == []
    require(isinstance(parts,list) and (parts or free),"缺原文逐段对应")
    source="" if free else wf.get("source_text") or wf["brief"]
    offset=0
    mapped=set()
    for part in parts:
        observe(part,["text"])
        text=part["text"]
        require(source.startswith(text,offset),f"原文缺失、重复或改写，从第 {offset+1} 字核对")
        offset+=len(text)
        ids=part.get("to")
        if "omit" in part:
            require(creative and ids == [] and "quotes" not in part and "merge" not in part,
                    "仅创意改编可省略未锁定的段落，须填 to 为空列表，不得带 quotes 或 merge")
            observe(part,["omit"])
            for lock in wf.get("locks", []):
                # Also protect literal locks that straddle a part boundary.
                start = source.find(lock, max(0, offset-len(text)-len(lock)+1))
                require(start < 0 or start >= offset, "省略段涉及已锁原句 "+lock)
            continue
        require(names(ids) and ids and set(ids)<=by_id.keys(),"原文没有对应的剧情拍 "+text[:32])
        if set(ids)<=mapped and not creative:
            observe(part,["merge"])
        mapped.update(ids)
        require(names(part.get("quotes",[])),"quotes 须为保留原句的列表")
        for quote in part.get("quotes",[]):
            require(label(quote) and quote in text and any(quote in by_id[k]["proof"] for k in ids),
                    "原句未在对应拍保留 "+str(quote))
    require(offset==len(source),"原文尾部漏掉 "+source[offset:offset+32])
    if not free:
        require(mapped, "改编须保留原作依据，不能省略全部原文")
        for k in by_id.keys()-mapped:
            observe(by_id[k],["added"])
    relations=spine["relations"]
    require(isinstance(relations,list),"关系须为列表")
    involved=set()
    for r in relations:
        observe(r,["link","at","signal","origin"])
        pair=r.get("pair")
        require(names(pair) and len(pair)==2 and set(pair)<=people.keys(),"关系的双方须在 context.people")
        require(r["at"] in by_id and r["signal"] in by_id[r["at"]]["proof"],"关系缺可见或可听的表演证据")
        involved.update(pair)
    active={a for b in events for a in b.get("business",{})}
    for who in people.keys()-active:
        observe(people[who],["offscreen"])
    if len(active)>1:
        require(active<=involved,"缺人物关系 "+str(sorted(active-involved)))


def preview(story):
    rows=[]
    t=0
    state=story["spine"]["world"].copy()
    sources={}
    for n,part in enumerate(story["spine"]["parts"],1):
        for k in part["to"]:
            sources.setdefault(k,[]).append(n)
    for b in story["spine"]["beats"]:
        end=round(t+b["seconds"],6)
        touched=set(b.get("expect",{})) | set(b.get("change",{}))
        before={k:state[k] for k in sorted(touched) if k in state}
        state.update(b.get("change",{}))
        rows.append(dict(id=b["id"],time=[t,end],view=b["view"],action=b["proof"],
                         parts=sources.get(b["id"],[]),added=b.get("added"),enter=before,
                         leave={k:state[k] for k in sorted(touched)},
                         bridge=b.get("bridge","开场"),need=b.get("need",{})))
        if "lane" in b:
            rows[-1]["lane"]=b["lane"]
        t=end
    return rows


def cues(story):
    out={}
    for b in story.get("spine",{}).get("beats",[]):
        for name,cue in b.get("need",{}).items():
            out.setdefault(name,{})[b["id"]]=cue
    return out


def design(wf,story,assets):
    if "spine" not in story:
        require(not (wf.get("map_version") and wf["until"]=="film" and
                     any(a["role"]=="character" for a in assets.values())),
                "新增剧情角色，回到 story 补原文与表演预演")
        return
    required=cues(story)
    require(required.keys()<=assets.keys(),"剧情缺素材设计 "+str(sorted(required.keys()-assets.keys())))
    cast={a["subject"] for a in assets.values() if a["role"]=="character"}
    for event in story["spine"]["beats"]:
        bound={assets[k]["subject"] for k in event.get("need",{}) if assets[k]["role"]=="character"}
        missing=(event.get("business",{}).keys() & cast) - bound
        require(not missing,event["id"]+" 缺出场人物的造型依据 "+str(sorted(missing)))
    for k,items in required.items():
        for event,cue in items.items():
            require(cue in assets[k]["design"],f"{k} 的设计未支撑剧情拍 {event}，缺 {cue}")
    for k,a in assets.items():
        if a["role"]=="character":
            require(a["subject"] in story["context"].get("people",{}),k+" 角色不在故事人物表")
            look=story["context"]["people"][a["subject"]]["look"]
            require(look in a["design"],k+" 角色设计丢失跨镜识别点 "+look)


def attributed(proof, actions, who, cue):
    """Carry a named subject across commas but not a new subject or sentence."""
    if cue in actions[who]:
        return True
    for sentence in re.split(r"[。？！!?;；\n]",proof):
        subject=set()
        for clause in re.split("[，,]",sentence):
            subject={name for name in actions if name in clause} or subject
            if subject=={who} and cue in clause:
                return True
    return False


def check_actors(story,b,refs,assets,text,link=None):
    visible=(link or {}).get("visible_look",{})
    bound={assets[k]["subject"] for k in refs & assets.keys() if assets[k]["role"]=="character"}
    for who in b.get("business",{}).keys()-bound:
        local=visible.get(who)
        look=local or story["context"]["people"][who]["look"]
        action=b["business"][who]
        # The same performer's action may put movement between two visible details.
        if look not in text:
            parts=details(look)
            require(len(parts)>1 and action in text and all(s in action for s in parts),
                    b["id"]+" 无对应角色参考，正文漏掉 "+who+" 的 "+look)
        if local and len(b["business"])>1:
            require(attributed(b["proof"],b["business"],who,local),
                    b["id"]+" 多人局部特征要和本人姓名或动作放在一起 "+who+" "+local)


def screen_beat(story, beat, link):
    """Bind evidence in a new shot without altering the source beat or its state."""
    key = beat["id"]
    if "visible_look" in link:
        local = facts(link["visible_look"],key)
        require(local and local.keys()<=beat.get("business",{}).keys(),
                key+" visible_look 只选本拍有表演的人物")
        for who,cue in local.items():
            require(cue in details(story["context"]["people"][who]["look"]),
                    key+" 取景识别点须是 "+who+" 的 look 中一项完整特征")
    if "screen" not in link:
        return beat
    screen = link["screen"]
    require(isinstance(screen, dict) and label(screen.get("proof")) and
            screen.keys() - {"proof"} <= (beat.keys() & {"business", "cause", "av"}),
            key+" screen 只能改写本拍已有的表演和视听措辞")
    current = {**beat, **screen}
    proof = current["proof"]
    for field in ("business", "av"):
        values = facts(current.get(field, {}), key)
        require(values.keys() == beat.get(field, {}).keys(), key+" screen 不可增删 "+field)
    require(all(v in proof for v in current.get("business", {}).values()),
            key+" 人物动作须可在改写后的镜头中定位")
    if "cause" in current:
        require(label(current["cause"]) and current["cause"] in proof,
                key+" 变化原因须在改写后的镜头中可见")
    for part in story["spine"]["parts"]:
        if key in part["to"]:
            for quote in part.get("quotes", []):
                require(quote not in beat["proof"] or quote in proof, key+" 不可改写指定原句 "+quote)
    return current


def reference_scope(row, frames, assets):
    """Time of attachments and the visible features they can establish."""
    visible, opening, closing = set(), set(), set()
    for key in row["refs"]:
        frame = frames.get(key)
        inputs = frame["refs"] if frame else [key]
        if frame and row.get("video_mode") in ("ends", "last", "keyframes"):
            when = endpoint(row, key, frames)
            require(row["video_mode"]!="last" or when=="尾帧",key+" 单尾帧须标尾帧")
            if when in ("尾帧","首尾帧"):
                closing.update(inputs)
            if when in ("尾帧","中间帧"):
                continue
        opening.update(inputs)
        for ref in inputs:
            if assets.get(ref, {}).get("role") in ("character", "prop") and (
                    layout_only(row, key) or (frame and layout_only(frame, ref))):
                continue
            visible.add(ref)
    return visible, opening, closing


def map_shots(story,shots,frames,assets=None):
    if "spine" not in story:
        require(not any("story_beats" in row for row in shots.values()),"请先回 story 登记 spine")
        return {}
    events={e["id"]:e for e in story["spine"]["beats"]}
    linked={}
    adapted={}
    final = None
    for asset,row in shots.items():
        order=0
        cursor=0
        refs, opening, closing = reference_scope(row, frames, assets or {})
        require(isinstance(row.get("story_beats",[]),list),asset+" 的 story_beats 须为列表")
        for item in row.get("story_beats",[]):
            require(isinstance(item,dict) and item.keys()<={"id","beat","shot","screen","visible_look"},"story_beats 字段错误")
            k=item.get("id")
            require(label(k) and k in events and k not in linked,asset+" 剧情拍不存在或重复 "+str(k))
            b=screen_beat(story,events[k],item)
            if "screen" in item:
                adapted[k]=b
            beat=item.get("beat")
            require(type(beat) is int and beat>order and type(item.get("shot")) is int and item["shot"]>=1,
                    k+" 需按表演拍顺序给出 beat 和 shot")
            order=beat
            if b.get("bridge"):
                require(b["bridge"] in row["continuity"],k+" 镜间承接漏掉预演切点 "+b["bridge"])
            if row.get("coverage"):
                n=item["shot"]-1
                require(n<len(row["coverage"]),k+" 镜号超出分镜")
                start=sum(c["beats"] for c in row["coverage"][:n])
                require(start<beat<=start+row["coverage"][n]["beats"],k+" 表演拍落错镜")
            pos=row["action"].find(b["proof"],cursor)
            require(pos>=0,k+" 分镜 action 丢失、改写或倒置了剧情动作")
            cursor=pos+len(b["proof"])
            check_actors(story,b,refs,assets or {},row["action"]+" "+row["camera"],item)
            for name,cue in b.get("need",{}).items():
                require(name in refs or cue in row["action"] or cue in row["camera"],
                        k+" 缺少已验参考或可见文字依据 "+name)
            linked[k]=dict(asset=asset,beat=beat,shot=item["shot"])
        script_continuity.match_refs(story,row,opening,assets or {})
        if closing or row.get("video_mode")=="keyframes":
            if final is None:
                final = script_continuity.states(story)
            if closing:
                script_continuity.match_refs(story,row,closing,assets or {},final=final)
            if row.get("video_mode")=="keyframes" and final:
                middle=[(row["frame_times"][k],frames[k]["refs"]) for k in row["refs"]
                        if endpoint(row,k,frames)=="中间帧"]
                script_continuity.match_middle(story,row,middle,assets or {},final)
    require(events.keys()==linked.keys(),"分镜漏演 "+str(sorted(events.keys()-linked.keys())))
    if adapted and story.get("entity_states"):
        # Repeat physical/held-object checks against the actual shot wording.
        revised = dict(story["spine"], beats=[adapted.get(k, b) for k,b in events.items()])
        script_continuity.states(dict(story, spine=revised), assets)
    return linked


def bind(story,seq,plan):
    spine=story["spine"]
    linked=map_shots(story,seq["shots"],seq.get("frames",{}),plan["jobs"])
    book=plan.setdefault("direction",dict(world={},beats=[]))
    require(isinstance(book,dict) and isinstance(book.get("world"),dict) and
            isinstance(book.get("beats"),list),"direction 须有 world 和 beats，或省略由导演生成")
    for key,value in spine["world"].items():
        require(book["world"].setdefault(key,value)==value,key+" 世界初态冲突")
    if spine.get("lanes"):
        require(book.setdefault("lanes",deepcopy(spine["lanes"]))==spine["lanes"],"分线与预演不符")
    rows=[]
    links={link["id"]:link for row in seq["shots"].values() for link in row.get("story_beats",[])}
    for original_beat in spine["beats"]:
        e=screen_beat(story, original_beat, links[original_beat["id"]])
        asset=linked[e["id"]]["asset"]
        require("file" not in plan["jobs"].get(asset,{}),
                asset+" 已有成片没有生成表演拍，须按原片实测剪辑，不能虚构生成词")
        entry={k:deepcopy(e[k]) for k in ("id","proof","after","expect","change","cause","together",
                                      "business","mouth","min_time","lane","absent","av") if k in e}
        if "business" in e:
            entry["visible"]=list(e["business"])
        entry.update(linked[e["id"]])
        rows.append(entry)
    if not book["beats"]:
        book["beats"]=rows
    else:
        original={b["id"]:b for b in book["beats"]}
        ids=[r["id"] for r in rows]
        require([b["id"] for b in book["beats"] if b["id"] in linked]==ids,"direction 漏拍或放映次序不符")
        for row in rows:
            require(all(original[row["id"]].get(k)==v for k,v in row.items()),row["id"]+" 计划与剧本不一致")


def audit_job(story,key,job,performance,sequence,assets=None):
    if "spine" not in story:
        return
    if job["kind"]=="image" and "file" not in job:
        for event,cue in cues(story).get(key,{}).items():
            require(cue in job["prompt"],f"{key} 素材提示词漏掉 {event} 的 {cue}")
        if job["role"]=="character":
            look=story["context"]["people"][job["subject"]]["look"]
            require(look in job["prompt"],key+" 生成词漏角色识别点 "+look)
    if key not in sequence.get("shots",{}) or "file" in job:
        return
    row=sequence["shots"][key]
    script_continuity.compiled(story,row,performance[key])
    events={b["id"]:b for b in story["spine"]["beats"]}
    refs, _, _ = reference_scope(row, sequence.get("frames", {}), assets or {})
    import storylink
    for item in row.get("story_beats",[]):
        b=screen_beat(story,events[item["id"]],item)
        body=performance[key]
        lo,hi=storylink.limits(body,item)
        check_actors(story,b,refs,assets or {},body[lo:hi],item)
        check_actors(story,b,refs,assets or {},job["prompt"],item)
        require(b["proof"] in job["prompt"] and b["proof"] in body[lo:hi],b["id"]+" 实际请求漏拍")
        for ref,cue in b.get("need",{}).items():
            if ref not in refs:
                require(cue in body[lo:hi] and cue in job["prompt"],b["id"]+" 对应镜头缺少 "+cue)


def evidence(entries,result,record,observe,coverage=False):
    seen=result.get("story_seen")
    require(isinstance(seen,dict) and seen.keys()==entries.keys(),"逐项回看 story_seen，缺拍不可通过")
    end=0
    for k,item in sorted(entries.items(),key=lambda pair:pair[1]["beat"]):
        observe(seen[k],["seen"])
        require(isinstance(seen[k].get("span"),list) and len(seen[k]["span"])==2,k+" 缺实测起止秒")
        x,y=span(seen[k]["span"])
        require(end<=x<y<=record["duration"] and y-x+1e-6>=item.get("min_time",0),k+" 实测时间倒置、过短或越界")
        if coverage:
            shot=result["coverage_seen"][item["shot"]-1]
            require(shot["in"]<=x and y<=shot["out"],k+" 实测动作未落在对应实镜")
        require(seen[k]["seen"].strip()!=item["proof"].strip(),k+" 须写实际表演，不可复制剧本")
        end=y


def edit(dec,db,spec):
    for key,row in dec["shots"]["shots"].items():
        if not row.get("story_beats"):
            continue
        seen=db["records"][key].get("story_seen",{})
        spans=spec.setdefault("observed_spans",{})
        if key not in spans:
            require(len(seen)==len(db["plan"]["jobs"][key]["beats"]),key+" 有非剧情拍，需补全实测 observed_spans")
            spans[key]=[seen[b["id"]]["span"] for b in row["story_beats"]]
        for b in row["story_beats"]:
            n=b["beat"]-1
            require(n<len(spans[key]) and b["id"] in seen and
                    span(spans[key][n])==span(seen[b["id"]]["span"]),b["id"]+" 剪辑不可改写实测时间")
