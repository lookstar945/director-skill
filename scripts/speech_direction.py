"""Decide where each utterance is made. Handles no media, identities or credentials."""
import re
from roughcut import require, label, number, span

KINDS={"dialogue":"adr","offscreen":"adr","inner":"inner","narration":"narration"}
GUIDE={
    "scope":"区分静音、无对白与无配乐。保留用户指定的原声、母带和发声方式。核对当前入口的语言、口型和画外表现，不能从模型名或有声开关推断。",
    "story":"按实际语境区分现场开口、剧内画外声、心声和讲述。不要把心理说明自动念出来。讲述主导先估读或听现有录音，标出重音与换气，再安排动作。",
    "shots":"同一次发声只排一路。可在镜段行用 speech_plan 标明已核实的能力和逐句分配。只要音效的片段不添人声。给跨镜声音留完整气口。",
    "plan":"核对真实入口和分镜，逐句按原生 line 或独立 voice 交付。声线参考只管音色，不承担朗读。不把后配句写进视频词。原生保留动作声与现场空间，音乐遵照项目约定。",
    "preflight":"逐人核对样本归属、谁动嘴、谁听见和何时发声。区分题字和朗读。原生句只说一次，后配连半句也别让原声重念。样本不进成片。",
    "review":"只按实物判断。听原声有没有串人、漏字、重念、误配乐或吞尾字。心声不带动嘴形或旁人的反应。缺陷先定位到句，能保留的原声不整轨覆盖。",
    "edit":"检查实听发声区间，保住起音与尾气。跨镜旁白在成片排一遍。保留同期对白与动作声，只给独立轨留窗口。先处理重复或错位，再按实听压低配乐。",
}
POLICY=("确认入口能说目标语言并完成所需表演时，现场对白、争吵、喊招与随动作的喘息优先随视频生成。"
        "短心声仅在本段内收完、能保持本人音色与闭口时随片。跨段独白、解说与叙述旁白默认独立，"
        "原有录音、静音和明确指定优先。不支持或未确认时另排语音，别默认二次配音。")
FIELDS={"kind","text","speaker","via","short","continuous","sample"}


def check_h3(key,job,jobs,profile):
    """Verify planned native lines against actual performance, never a summary or soundtrack."""
    if profile.get("driver")!="agent" or profile.get("syntax")!="h3" or job.get("kind")!="video":
        return
    import promptcheck
    text=job["prompt"]
    beats=[(i,b) for i,b in enumerate(job["beats"]) if b.get("line")]
    cuts=promptcheck.scene_cuts(text,job["seconds"]) if beats else []
    if not cuts:
        return
    events=[]
    copied=re.findall(r"(?m)^[ \t]*(@音频\d+|@视频\d+\[原声\d+\])\s*:\s*(?:fully|partially)_copy\b",
                      text[:cuts[0][0]])
    for first,stop,start,end in cuts:
        part=text[first:stop]
        cursor=0
        for m in re.finditer(r"(?s)<d>\s*\[[^\]\n]+\]\s*(.*?)\s*</d>",part):
            cue=re.sub(r'"[^"]*"',"",part[cursor:m.start()])
            cursor=m.end()
            ids=set(re.findall(r"\(S([1-9]\d*)\)",cue))
            if not ids and any(re.search(re.escape(tag)+r"(?!\d)",cue) for tag in copied):
                continue  # An audible cue in a reused recording, not an extra performer.
            ident=next(iter(ids)) if len(ids)==1 else None
            events.append((m[1],ident,start,end,cue))
    require(len(events)==len(beats),key+" 演绎内 <d> 发声次数与排演不符")
    voices={}
    simple=all(e[1] for e in events)
    carry=None
    marker="<scenetrans>"
    for (i,beat),(line,number,a,b,cue) in zip(beats,events):
        if line.startswith(marker):
            require(carry==(beat["speaker"],a),key+" 接句须来自上一镜同一发声人")
            line=line[len(marker):].lstrip()
        else:
            require(not carry,key+" 跨镜发声在切点两边都要衔接")
        carry=(beat["speaker"],b) if line.endswith(marker) else None
        if carry:
            line=line[:-len(marker)].rstrip()
        if line.endswith("<cutoff>"):
            require(b==job["seconds"] and i==beats[-1][0],key+" 截断标记只用于片尾")
            line=line[:-len("<cutoff>")].rstrip()
        if "says in an off-screen voiceover" in cue:
            require(beat.get("mouth","画外")=="画外",key+" 画外音不应安排可见口型")
        require(line==beat["line"],key+" 演绎内发声顺序或原句不符")
        lo,hi=job["spans"][i]
        require(min(hi,b)-max(lo,a)>=beat["speech"]-1e-6,key+" 镜内没有留够本句发声时间")
        if simple:
            ident=voices.setdefault(beat["speaker"],str(len(voices)+1))
            require(number==ident,key+" S 编号按首次发声顺序，复现须沿用")
    require(not carry,key+" 跨镜发声缺后半句")
    if not simple:
        return
    definitions=text[:cuts[0][0]].partition("subject_definitions:")[2]
    definitions=re.split(r"(?m)^[ \t]*(?:summary|retention_analysis|detailed_description|integrated_multimodal_description)\s*:",definitions)[0]
    for row in definitions.splitlines():
        tags=set(re.findall(r"@音频\d+",row))
        ids=set(re.findall(r"\(S([1-9]\d*)\)",row))
        if len(tags)==len(ids)==1:
            slot=tags.pop()
            speaker=jobs.get(job["refs"].get(slot),{}).get("speaker")
            if speaker:
                require(voices.get(speaker) in ids,key+" "+slot+" 所借音色与发声人不符")


def route(plan):
    """One clip. 'spoken' confirms the requested performance, not merely native audio."""
    require(isinstance(plan,dict) and set(plan)<={"spoken","offscreen","events"},
            "speech_plan 用 spoken、offscreen 和 events")
    spoken=plan.get("spoken",False)
    off=plan.get("offscreen",False)
    require(type(spoken) is bool and type(off) is bool and (not off or spoken),
            "先核实当前入口能否完成本句，再确认画外与闭口能力")
    events=plan.get("events")
    require(isinstance(events,list),"events 应按发声顺序列出")
    out=[]
    for num,e in enumerate(events,1):
        require(isinstance(e,dict) and set(e)<=FIELDS and label(e.get("text")) and label(e.get("speaker"))
                and label(e.get("kind")) and e["kind"] in KINDS,"发声事件需要 kind、speaker 和原句 text")
        kind=e["kind"]
        via=e.get("via","auto")
        require(via in ("auto","native","separate","recording"),"via 未知")
        short=e.get("short",False)
        across=e.get("continuous",False)
        require(type(short) is bool and type(across) is bool,"short 和 continuous 用布尔值")
        can=spoken and (kind=="dialogue" or off)
        if via=="native":
            require(can,"指定原生但尚未核实对应的对白或画外能力，先核入口，不自动改用其他服务")
        if via=="recording":
            path,why="recording","沿用指定实录"
        elif via=="separate":
            path,why="separate","已选独立配音"
        elif via=="native":
            path,why="native","指定同出，完整一句只由一个片段生成"
        elif across or kind=="narration":
            path,why="separate","按完整语气连录，跨镜连续排一次"
        elif kind=="inner" and not short:
            path,why="separate","长心声或气口不确定，保留调整空间"
        elif can:
            path,why="native","已核实本句可与画面同出"
        else:
            path,why="separate","所需人声或闭口表现尚不具备，独立制作"
        item={"index":num,"kind":kind,"speaker":e["speaker"],"text":e["text"],
              "via":path,"track":"native" if path=="native" else KINDS[kind],"why":why}
        if across:
            item["continuous"]=True
        if kind!="dialogue":
            item["mouth"]="画外"
        if "sample" in e:
            require(label(e["sample"]) and path=="native","sample 仅绑定原生发声的已授权音色参考")
            item["sample"]=e["sample"]
        out.append(item)
    return out


def check_shot(key,plan,job,jobs):
    """Respect approved choices and line order. Do not rewrite or order a fallback."""
    expected=route(plan)
    require("file" not in job,key+" speech_plan 用于拟生成的镜段，既有片段按实物处理")
    scheduled=[b for b in job["beats"] if b.get("voice") or b.get("line")]
    require(len(scheduled)==len(expected),key+" 缺少或多排了发声，核对 speech_plan")
    for event,beat in zip(expected,scheduled):
        tag=f'{key} 第{event["index"]}句'
        if "mouth" in event:
            require(beat.get("mouth")=="画外",tag+" 画外人声不能指给画内人物动嘴")
        if event["via"]=="native":
            require(job["native"] and beat.get("line")==event["text"] and
                    beat.get("speaker")==event["speaker"] and not beat.get("voice"),
                    tag+" 原生台词、声音阶段或分配与排练不符")
            if "sample" in event:
                sample=event["sample"]
                j=jobs.get(sample,{})
                slots=[s for s,v in job.get("refs",{}).items() if v==sample and s.startswith("@音频")]
                require(j.get("kind")=="voice" and j.get("track")=="reference" and len(slots)==1
                        and slots[0] in job["prompt"] and j.get("speaker")==event["speaker"],
                        tag+" 音色样本的说话人、用途或实传槽位不符")
        else:
            v=jobs.get(beat.get("voice"),{})
            require(v.get("kind")=="voice" and v.get("track")==event["track"] and
                    v.get("speaker")==event["speaker"] and (v.get("prompt") or v.get("transcript"))==event["text"]
                    and not beat.get("line"),tag+" 独立声轨、说话人或完整原句不符")
            require(event["via"]!="recording" or "file" in v,tag+" 指定实录不可重新合成")
            require(beat["voice"] not in job.get("refs",{}).values() or event["track"]=="adr",
                    tag+" 正式心声或旁白不能充当音色样本")


def check_runs(wf,jobs,edit=None):
    """A marked utterance has one source clock, independent of picture cuts."""
    if not wf or wf.get("prompt_version")!=2:
        return set()
    shots=wf["decisions"].get("shots",{}).get("shots",{})
    linked={}
    for key,row in shots.items():
        events=row.get("speech_plan",{}).get("events",[])
        if not events:
            continue
        spoken=(b for b in jobs[key]["beats"] if b.get("voice") or b.get("line"))
        for event,beat in zip(events,spoken):
            if not event.get("continuous") or event["kind"] not in ("inner","narration"):
                continue
            line=event["kind"],event["speaker"],event["text"]
            asset=beat.get("voice")
            require(line not in linked or (asset and linked[line]==asset),
                    key+" 跨镜同一句须复用同一人声任务，不能各自重录")
            linked[line]=asset
    active=set(linked.values())-{None}
    if edit is None:
        return active
    for asset in active:
        primary=[v for v in edit.get("voices",[]) if v["asset"]==asset and v.get("intentional_echo") is not True]
        last=None
        for item in sorted(primary,key=lambda v:number(v["at"])):
            a,b=span(item["src"])
            at=number(item["at"])
            if last:
                end,stop=last
                require(a>=end-.001,asset+" 连续人声发生重播或倒序，请核对录音源秒")
                require(abs(at-stop)<=.001 and (abs(a-end)<=.001 or label(item.get("trim_reason"))),
                        asset+" 跨镜人声须接续，删去源录音中的停顿需注明裁切依据")
            last=b,at+b-a
    return active


def voice_slice(beat,voice,duration=None):
    """A narration can continue through a cut without being generated twice."""
    src=beat.get("voice_src")
    if "voice_src" not in beat:
        return None
    require(beat.get("voice") and voice.get("track") in ("inner","narration") and
            isinstance(src,list) and len(src)==2,"voice_src 仅用于独立心声或旁白，填写源音频起止秒")
    a,b=span(src)
    require(b-a<=number(beat.get("speech",0))+number(beat.get("pause",0))+.001,
            "所用人声区间超过本拍可听时长")
    if duration is not None:
        require(b<=number(duration)+.001,"旁白或心声区间超出实际录音")
    return a,b


def check_slice(beat,items,left,right):
    """Confirm the exact recording excerpt is audible inside the adopted beat."""
    start,end=span(beat["voice_src"])
    # A level change can split a recording anywhere, including inside a beat.
    # Join only adjacent excerpts on the same source-to-timeline mapping.
    spans=sorted((number(i["at"]),*span(i["src"])) for i in items if i["asset"]==beat["voice"])
    for n,(at,a,b) in enumerate(spans):
        shift=at-a
        if not (a<=start+.001 and b>start and left<=start+shift+.001 and end+shift<=right+.001):
            continue
        if b>=end-.001:
            return
        for dst,x,y in spans[n+1:]:
            if abs(x-b)>.001 or abs(dst-x-shift)>.001 or abs(dst-(at+b-a))>.001:
                break
            if y>=end-.001:
                return
            at,a,b=dst,x,y
    raise ValueError(beat["voice"]+" 未按本拍的 voice_src 连续采用指定人声区间")


def attach(packet,wf,job=None):
    task=packet["task"]
    if task not in GUIDE or (task=="review" and (job or {}).get("kind") not in ("voice","video")):
        return
    shots=wf["decisions"].get("shots",{}).get("shots",{})
    if task in ("preflight","review"):
        key=packet.get("key")
        shots={key:shots[key]} if key in shots else {}
    notes={"policy":POLICY}
    if task in ("plan","preflight","review","edit"):
        selected={k:route(row["speech_plan"]) for k,row in shots.items() if "speech_plan" in row}
        if selected:
            notes["by_shot"]=selected
    if task=="shots":
        notes["format"]=("speech_plan 可选，spoken 和 offscreen 为已核实的原生口播与闭口画外能力布尔值。"
                         "events 按顺序列 kind(dialogue/offscreen/inner/narration)、speaker 声音阶段键、text 全句。"
                         "可选 via(auto/native/separate/recording)、short、continuous、sample。"
                         "short 仅用于能在本段自然收完的短心声。continuous 是跨生成段的连续发声。")
    if task=="plan":
        notes["placement"]=("原生用 native=true 和 beats 的 line、speaker、speech，首次发声前绑定 {{voice:阶段键}}。"
                          "独立用 voice 指向 voice 任务，原句仅放 prompt 或实录 transcript。"
                          "画外人声标 mouth=画外。连续心声旁白复用同一任务，各拍按顺序取 voice_src=[录音入秒,录音出秒]。")
    if task=="review" and (job or {}).get("kind")=="voice":
        notes["track"]=job.get("track","按实际音频")
    packet["speech"]=notes
    packet["instructions"]+=" "+GUIDE[task]+" speech 是导演提示，不得写入生成词。"
