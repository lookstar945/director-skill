"""Compare a managed take with its signed-off shot plan, before any tool is authorized."""
from collections import Counter
from itertools import combinations
import re

import promptcheck
import providers
import creative_lab
import speech_direction
import experience
from production_plan import digest
from roughcut import require
from visual_gate import compact, endpoint


def split_shots(body):
    return list(promptcheck.shot_bodies(body))


def model_check(key, dec, model, previous=None):
    row = dec["shots"]["shots"][key]
    target = dec["scope"].get("video_model")
    if target is None:
        target = row.get("video_model", previous)
    require(target is None or model == target,
            f"{key} 模型与已定版本不符，应为 {target}，实为 {model}。核实委托后回 scope 或 shots")


def references(key, job, jobs, dec, body):
    if job.get("mode") == "keyframes":
        row = dec["shots"]["shots"][key]
        times={v:job["frame_times"][s] for s,v in job["refs"].items()}
        require(row.get("video_mode")=="keyframes" and times==row.get("frame_times"),
                key+" 关键帧时点或图片与分镜不符")
        for asset,at in times.items():
            expected="首帧" if at==0 else "尾帧" if at==job["seconds"] else "中间帧"
            require(endpoint(row,asset,dec["shots"].get("frames"))==expected,
                    f"{key} {asset} 在 {at} 秒应为{expected}")
    elif job.get("mode") == "last":
        row = dec["shots"]["shots"][key]
        role = endpoint(row,job["refs"]["@图片1"],dec["shots"].get("frames"))
        require(row.get("video_mode")=="last" and role=="尾帧",key+" 单尾帧须在分镜选 last 并标尾帧")
    elif job.get("mode") in ("first", "ends"):
        row = dec["shots"]["shots"][key]
        for slot, expected in (("@图片1", "首帧"), ("@图片2", "尾帧")):
            asset = job["refs"].get(slot)
            if asset:
                role = endpoint(row, asset, dec["shots"].get("frames"))
                if job["mode"]=="ends" and job["refs"].get("@图片1")==job["refs"].get("@图片2"):
                    require(row.get("video_mode")=="ends" and role=="首尾帧",
                            key+" 同图首尾须在分镜选 ends 并在同一图的 uses 标首帧和尾帧")
                else:
                    require(not role or role == expected,
                            f"{key} {slot} 应为{expected}，却绑定了{role} {asset}")
    # Check the explanation next to each numbered image, not the set of attachments.
    header = job["prompt"].partition(body.strip())[0]
    if "【参考素材】" in header:
        header = header.split("【参考素材】",1)[1].split("【整体设定】")[0]
    elif not header.strip():
        header = body  # A plain job can bind references inside its actual sentence.
    cast = job.get("cast", {})
    tags = list(promptcheck.REF.finditer(header))
    seen = set()
    actors = dec["story"].get("context",{}).get("people",{})
    names = sorted(set(cast) | set(actors), key=len, reverse=True)
    for n, tag in enumerate(tags):
        slot = tag[0]
        asset = job["refs"].get(slot)
        if not asset or jobs[asset].get("role") != "character":
            continue
        subject = jobs[asset]["subject"]
        end = tags[n+1].start() if n+1 < len(tags) else len(header)
        desc = re.split(r"[。；;\n【]", header[tag.end():end],1)[0].strip(" ：:·-，、")
        who = next((name for name in names if desc.startswith(name)), None)
        if who:
            require(who == subject, f"{key} {slot} 实绑 {subject}，说明却是 {who}")
            seen.add(asset)
        if who != subject:
            continue
        design = dec["design"]["assets"].get(asset,{})
        look = design.get("ground",{}).get(subject)
        # A bare face/identity caption may omit clothes. Check a named garment when
        # the accepted cue is itself a garment, not an action or a facial feature.
        garment = r"长衫|短衫|长袍|短袍|窄袖|宽袖|盔甲|战甲|夹克|风衣|西装|制服|长裙|短裙|外套|衬衫"
        if not look or not re.search(garment,look):
            cue=actors.get(subject,{}).get("look")
            look=cue if cue and cue in design.get("design","") else None
        if look and re.search(garment,look) and re.search(garment,desc):
            require(compact(look) in compact(desc),f"{key} {slot} 服装说明需与该版识别点一致 {look}")
    if len(cast)>1:
        require(seen == set(cast.values()),key+" 多人参考须在每个图片编号后先写对应姓名，逐张核绑定")


def sample_names(key,job,jobs,voices,people):
    """Only an explicit owner of the timbre can contradict the bound slot."""
    samples={slot:jobs[k]["speaker"] for slot,k in job.get("refs",{}).items()
             if slot.startswith("@音频") and jobs[k].get("track")=="reference" and jobs[k].get("speaker")}
    if not samples:
        return
    actors={s:voices.get(s,{}).get("actor",s) for s in samples.values()}
    names=sorted(set(people)|set(actors)|set(actors.values()),key=len,reverse=True)
    person="("+"|".join(map(re.escape,names))+")"
    credit=person+r"(?:的)?(?:音色|声线)"
    after=re.compile(r"^(?:只|仅)?(?:用于|用作|参考|取|用|提供|绑定|作为)?"+credit)
    before=re.compile(r"(?:^|[。，,：:；;\n])"+person+r"(?:(?:的)?(?:音色|声线)|说话|开口|接话)?(?:只|仅)?(?:取自|来自|参考|用|由|绑定)[:：]?$")
    text=re.sub(r"\s+","",job["prompt"])
    for tag in promptcheck.REF.finditer(text):
        speaker=samples.get(tag[0])
        if not speaker:
            continue
        match=before.search(text[:tag.start()]) or after.match(text[tag.end():].lstrip("：:，,·-"))
        if match:
            require(match[1] in (speaker,actors[speaker]),f"{key} {tag[0]} 音色实绑 {speaker}，正文却指给 {match[1]}")


_QUOTE = re.compile(r'「[^」]+」|“[^”]+”|『[^』]+』|‘[^’]+’|"[^"\n]+"'
                    r"|(?<![A-Za-z0-9])'[^'\n]+'(?![A-Za-z0-9])")
_FOLLOW = re.compile(r"跟读|复诵|跟着念|跟着说|齐声(?:说|念)|异口同声|一同开口")
_NEG = re.compile(r"不(?!由|禁|约而同|自觉|知不觉)|无须|禁止|避免|切勿|没有|并未|未曾")
_OFF = re.compile(r"画外(?:音|声)?|旁白|内心独白|心声|(?<![A-Za-z])(?:VO|OS)(?![A-Za-z])",re.I)
_SAY = re.compile(r"(?:说|喊|问|回答|答|开口|念|应|低语|耳语|叫|读|播)(?:道|出)?[：:，, ]*$")
_TEXT = re.compile(r"(?:写着|写有|写的是|刻着|印着|显示|字幕|字样|题字)[：:，, ]*$")


def quoted_cues(row, shots, job):
    """A quoted sign might be the intended image. Flag it for review, never infer."""
    def only_quoted(cue, text):
        return (cue in text and creative_lab.action_pos(_QUOTE.sub("\0",text),cue)<0
                and any(cue in m[0][1:-1] for m in _QUOTE.finditer(text)))
    marks=row.get("landmarks",[])
    fx=row.get("effect",{})
    if not (marks or fx):
        return []
    pictures=[visible_action(s,job) for s in shots]
    flagged=[m["cue"] for m in marks if m["shot"]<=len(pictures)
             and only_quoted(m["cue"],pictures[m["shot"]-1])]
    body="\n".join(pictures)
    flagged.extend(fx[k] for k in ("form","lead","signal","tail","view")
                   if k in fx and only_quoted(fx[k],body))
    return list(dict.fromkeys(flagged))


def visible_action(piece, job):
    """Mask direct speech only for visual checks. Preserve offsets, signs and timing."""
    speakers={b["line"]:b.get("speaker","") for b in job.get("beats",()) if b.get("line")}
    def blank(m):
        return "\0"*len(m[0])
    piece=re.sub(r'(?is)<d>.*?</d\s*>',blank,piece)
    def mask(m):
        prefix=piece[:m.start()].rstrip()
        if _TEXT.search(prefix):
            return m[0]
        speaker=speakers.get(m[0][1:-1] if m[0][0] not in ":：" else m[0][1:].lstrip())
        if (_SAY.search(prefix) or
            re.search(r"(?i)(?:心声|画外[音声]|独白|旁白|台词|对白|voiceover|\bsays?|\bshouts?)\s*[：:,，]?\s*$",prefix) or
            (speaker and prefix.rstrip("：: ").endswith(speaker))):
            return blank(m)
        return m[0]
    piece=_QUOTE.sub(mask,piece)
    if speakers:
        # For unquoted lines keep the action following the last spoken word.
        pattern=r"[：:]\s*(?:"+"|".join(map(re.escape,sorted(speakers,key=len,reverse=True)))+r")"
        piece=re.sub(pattern,mask,piece)
    return piece


def voice_cue(prefix, names):
    """A direct speaker label is evidence. A person addressed by the speaker isn't."""
    phrase = re.split(r"""[。！？；;\n」”』’"]""",prefix)[-1].strip()
    clause = re.split(r"[，,]",phrase.rstrip("，, "))[-1].strip()
    label = re.sub(r"^画外(?:音|声)?(?:是|来自|为|[：:])?", "",clause)
    actor = next((n for n in names if label.startswith(n)),None)
    say = bool(_SAY.search(clause))
    if actor:
        rest = _OFF.sub("",label[len(actor):]).strip(" 的·()（）【】[]：:")
        own=re.match(r"的?(?:心声|内心独白|画外音|旁白)",label[len(actor):])
        if rest and not own and (not say or re.search(r"(?:让|请|听见|听到|听着|等着|示意).+?(?:说|喊|问|念|回答)",rest)):
            actor = None
    return actor, bool(_OFF.search(clause)), say, clause


def utterances(piece,names,lines):
    """A colon alone might introduce staging. Only read a named or spoken line."""
    for m in _QUOTE.finditer(piece):
        cue=voice_cue(piece[:m.start()],names)
        if not _TEXT.search(cue[-1]) and not re.search(r"不要|不得|禁止|避免|不许|(?:没[有]?|不|未)(?:喊|念|读|播|说)",cue[-1]):
            yield m[0][1:-1],cue
    plain=_QUOTE.sub("「」",piece)
    for m in re.finditer(r"[：:][ \t]*([^「：:。\n！？；;\s][^「：:。\n！？；;]*)",plain):
        cue=voice_cue(plain[:m.start()+1],names)
        who,off,say,clause=cue
        if say and (who or off) and not _NEG.search(clause):
            heard=spoken(m[1])
            # A comma can resume the action after an unquoted line.
            yield (heard if heard in lines else max((t for t in lines if heard.startswith(t+",")),key=len,default=heard)),cue


def spoken(text):
    return compact(text).rstrip("。.!?,，；;")


def dialogue(key, job, pieces, voices=None, people=(), plan=None):
    beats = job["beats"]
    voices = voices or {}
    schedule=(b for b in beats if b.get("line") or b.get("voice"))
    kinds={id(b):e["kind"] for b,e in zip(schedule,(plan or {}).get("events",[]))}
    def actor(b):
        return voices.get(b["speaker"],{}).get("actor",b["speaker"])
    names = sorted(set(people) | set(job.get("cast",{})) |
                   {actor(b) for b in beats if b.get("line")},key=len,reverse=True)
    all_lines = {spoken(b["line"]) for b in beats if b.get("line")}
    rows = job.get("coverage")
    if not rows:
        pieces, rows = ["\n".join(pieces)], [{"beats":len(beats)}]
    pos = 0
    for i,(piece,row) in enumerate(zip(pieces,rows),1):
        group = beats[pos:pos+row["beats"]]
        pos += row["beats"]
        expected = Counter(spoken(b["line"]) for b in group if b.get("line"))
        heard=[(spoken(s),cue) for s,cue in utterances(piece,names,all_lines)]
        counts = Counter(line for line,_ in heard)
        for line in counts.keys() & all_lines:
            require(counts[line] <= expected[line], f"{key} 镜{i} 台词重复或错镜 {line}")
        occurrences = Counter()
        for line,(who,off,say,clause) in heard:
            if who or say or off:
                require(line in expected, f"{key} 镜{i} 新增未排演的台词")
            if line not in expected:
                continue
            scheduled = [b for b in group if b.get("line") and spoken(b["line"])==line]
            beat = scheduled[occurrences[line]]
            occurrences[line]+=1
            require(not who or who==actor(beat), f"{key} 镜{i} 正文发声人 {who} 与排演 {actor(beat)} 不符")
            require(not off or beat.get("mouth")=="画外",f"{key} 镜{i} 画内对白被写成画外声")
            if beat.get("mouth")=="画外" and not _NEG.search(clause):
                if who and not off and say:
                    require(not re.search(r"张嘴|张口|开口|动嘴|对口型",clause),f"{key} 镜{i} 画外声写成画内开口")
                if kinds.get(id(beat))=="inner":
                    require(not re.search(r"(?<!内心)旁白",clause),f"{key} 镜{i} 心声写成旁白")
        if expected and len({b.get("speaker") for b in group if b.get("line")}) == 1:
            for phrase in re.split(r"[。！？，,；;\n]", _QUOTE.sub("",piece)):
                m = _FOLLOW.search(phrase)
                if m and not _NEG.search(phrase[:m.start()]):
                    raise ValueError(f"{key} 镜{i} 存在未排演的跟读或合声 {phrase}")


def seats(text, who):
    name = re.escape(who)
    text = re.sub(r"\s+", "", text)
    return {a or b for a,b in re.findall(
        rf"{name}(?:始终|一直)?(?:居|坐在|在|位于|落座于)(?:画面?|桌)?([左右])(?:边|侧|端|座|面向|方|[，。；、]|$)"
        rf"|(?:画面?|桌|^|[，。；、：:])([左右])(?:边|侧|端|座)?(?:坐着|坐的是|是|的)?{name}",text)}


def lights(text):
    return {a or b for a,b in re.findall(
        r"(?:油灯|灯盏|桌灯|台灯|烛台)(?:固定|始终)?(?:放在|在|移到|摆在|置于|靠|位于)(?:木?桌面?|桌子)的?([左右])"
        r"|(?:木?桌面?|桌子)([左右])(?:侧|端|边)?(?:的|放着|摆着)?(?:油灯|灯盏|桌灯|台灯|烛台)",text)}


def opposite(key, field, expected, actual):
    if len(expected)==1:
        require(actual <= expected, f"{key} {field}与本镜依据相反，预排为{next(iter(expected))}")


def check_gaze(name,view,action,current,people):
    """Separate the reverse look of a listener from the planned subject's look."""
    gaze = re.compile(r"(?:目光|视线|眼神)(?:看|朝|向|望|转向|看向|望向)(?:画面?)?([左右])")
    def owner(text):
        matches=[(text.index(p),-len(p),p) for p in people if p in text]
        return min(matches)[2] if matches else None
    subject = owner(view) or owner(action)
    actual=set()
    for clause in re.split(r"[，。；,\n]",current):
        for m in gaze.finditer(clause):
            before=clause[:m.start()]
            if _NEG.search(before) or owner(before) not in (None,subject):
                continue
            actual.add(m[1])
    opposite(name,"视线",set(gaze.findall(view)),actual)


def check_looks(name, actors, beat, current, local):
    # Only literal, reciprocal assignments. Shared clothing, dialogue and
    # changes of state need the director, not a guess from a screen position.
    cast=beat.get("business",{})
    if len(cast)<2 or beat.get("change"):
        return
    looks={who:local.get(who, actors.get(who,{}).get("look"))
           for who in cast}
    def named(who,look,text):
        return re.search(r"(?:^|[。！？，,；;\n])\s*"+re.escape(who)+r"的?"+re.escape(look),text)
    for (a,x),(b,y) in combinations(looks.items(),2):
        if not x or not y or x in y or y in x:
            continue
        if named(a,y,current) and named(b,x,current):
            require(named(a,y,beat["proof"]) and named(b,x,beat["proof"]),
                    f"{name} {a} 与 {b} 的识别点互换，核人物归属或先排演换装")


def staging(key, job, dec, pieces, intro):
    row = dec["shots"]["shots"][key]
    story = dec["story"]
    events = {b["id"]:b for b in story.get("spine",{}).get("beats",[])}
    links = row.get("story_beats",[])
    visible = {r["id"]:r.get("visible_look",{}) for r in links}
    established = set()
    # Compare only the corresponding setup, never force one screen side across cuts.
    for i,piece in enumerate(pieces,1):
        here = [events[r["id"]] for r in links if r.get("shot")==i]
        if not here:
            continue
        view = "。".join(b["view"] for b in here)
        action = "。".join(b["proof"] for b in here)
        basis = view+"。"+action
        current = _QUOTE.sub("",piece)
        name = f"{key} 镜{i}"
        people = set(job.get("cast", {})) | {who for b in here for who in b.get("business", {})}
        for b in here:
            check_looks(name,story.get("context",{}).get("people",{}),b,current,visible[b["id"]])
        for who in sorted(people):
            positions=seats(basis,who)
            if positions:
                screen=current if who in established else intro+"。"+current
                opposite(name,who+"画面位置",positions,seats(screen,who))
                established.add(who)
        opposite(name,"桌灯位置",lights(basis),lights(current))
        check_gaze(name,view,action,current,people)
        if re.search(r"空(?:凳|椅|座|位)",action) and not re.search(r"坐下|落座|入座|坐上|坐在",basis):
            for part in re.split(r"[，。；,\n]",current):
                fill = re.search(r"(?:坐在|坐上|落座于|坐到)(?:了)?(?:那[把张条])?(?:后侧?|空)(?:凳|椅|座|位)",part)
                require(not fill or _NEG.search(part[:fill.start()]) or part[:fill.start()].endswith(("没","无人","没人")),
                        name+" 预排空位被占用")
        tone = dec["design"].get("tones",{}).get(row.get("tone"),{})
        light = str(tone.get("基调",""))+str(tone.get("光源",""))
        noon = r"(?:已是|到(?:了)?|变成|切至|正值)(?:正午|中午|白昼)|白昼强光|日光直射"
        if re.search(r"夜|月光|油灯|烛光|灯笼",light) and not re.search(r"日光|天亮|白昼|天明|正午|中午|日出|清晨|白天|晨光|日夜交替",light+basis):
            require(not any(re.search(noon,part) and not _NEG.search(part)
                            for part in re.split(r"[，。；,\n]",current)),
                    name+" 夜间灯光下新增白昼，先排演换光")


def check(key, job, jobs, dec, body, voices=None):
    if job["kind"]!="video" or "file" in job:
        return
    pieces = split_shots(body)
    row=dec["shots"]["shots"][key]
    bounds={}
    if "landmarks" in row:
        bounds=creative_lab.check_landmarks(key,row,[visible_action(s,job) for s in pieces])
    references(key,job,jobs,dec,body)
    people=dec["story"].get("context",{}).get("people",{})
    sample_names(key,job,jobs,voices or {},people)
    dialogue(key,job,pieces,voices,people,dec["shots"]["shots"][key].get("speech_plan"))
    intro = job["prompt"].partition(body.strip())[0].split("【整体设定】")[-1].strip()
    staging(key,job,dec,pieces,intro)
    return {str(n):pieces[n-1][a:b] for n,(a,b) in bounds.items()}


def handoffs(pr, key, dec, shots):
    """Show a changed or looping edge at the point of review, never in model text."""
    story = dec["story"]
    if "experience" not in story:
        return {}
    index = {b["id"]:(k,b) for k,row in dec["shots"]["shots"].items()
             for b in row.get("story_beats",[])}
    bodies = {key:shots}

    def at(k):
        name,link = index[k]
        n = link["shot"]
        job = pr.jobs[name]
        if name not in bodies:
            body = pr.performance.get(name, "")
            if body:
                body = providers.wire_prompt(pr.profiles[job["route"]],body,job["refs"],partial=True)
            bodies[name] = split_shots(body)
        parts = bodies[name]
        text = parts[n-1] if n<=len(parts) else ""
        point = dict(id=k,job=name,shot=n)
        if name!=key:
            point.update(text=text,refs=job.get("refs",{}))
        if "screen" in link:
            # The same words on another beat of this shot do not prove this cut.
            proof=providers.wire_prompt(pr.profiles[job["route"]],link["screen"]["proof"],job["refs"],partial=True)
            point.update(beat=link["beat"],proof=proof)
            text=proof if proof in text else ""
        return point,text

    local = {k for k,(name,_) in index.items() if name==key}
    loop = experience.loop_start(story)
    edges,signals,covered = [],[],set()
    for a,b,j in experience.joins(story):
        if a not in local and b not in local:
            continue
        left,x = at(a)
        right,y = at(b)
        if b==loop or j["out"] not in x or j["into"] not in y:
            edge = dict(kind=j["kind"],axis=j["axis"],out=dict(left,cue=j["out"]),
                        into=dict(right,cue=j["into"]))
            if b==loop:
                edge["loop"]=True
            edges.append(edge)
            covered.update(((a,j["out"]),(b,j["into"])))
    for k,t in story["experience"]["turns"].items():
        if k in local and (k,t["signal"]) not in covered:
            point,text = at(k)
            if t["signal"] not in text:
                signals.append(dict(point,cue=t["signal"],misread=t["misread"]))
    return {k:v for k,v in (("joins",edges),("turns",signals)) if v}


def checklist(pr, key, bindings):
    job = pr.jobs[key]
    wf = pr.db["workflow"]
    model = pr.profiles[job["route"]]["model"]
    model_check(key,wf["decisions"],model)
    body = pr.performance[key]
    marks=check(key,job,pr.jobs,wf["decisions"],body,pr.data.get("voices"))
    # Bind the assessment to the actual expanded text, scope, shot, model and bytes.
    # A repair may invalidate a take without changing plan revision or attached bytes.
    attempt = sum(k==key for k,_ in pr.db.get("history",[]))
    profile = pr.profiles[job["route"]]
    speech_direction.check_h3(key,job,pr.jobs,profile)
    preview = providers.wire_view(job,profile)
    wire = preview.get("wire_prompt",job["prompt"])
    inputs = [pr.db["revision"],key,job,model,bindings,attempt]
    credits={s:{f:pr.jobs[k][f] for f in ("speaker","track") if f in pr.jobs[k]}
             for s,k in job["refs"].items() if s.startswith("@音频") and pr.jobs[k].get("kind")=="voice"}
    dubs={}
    if "speech_plan" not in wf["decisions"]["shots"]["shots"][key]:
        for beat in job["beats"]:
            if beat.get("voice"):
                v=pr.jobs[beat["voice"]]
                dubs[beat["voice"]]=dict(speaker=v.get("speaker"),track=v.get("track"),
                                         text=v.get("prompt") or v.get("transcript"))
    if credits or dubs:
        inputs.append([credits,dubs])
    if wire != job["prompt"]:
        inputs.append(wire)
    shots = split_shots(providers.wire_prompt(profile,body,job["refs"],partial=True))
    # Cite the actual take, never a duplicate in dialogue, a caption or an exclusion.
    quotes={}
    for number,fragment in (marks or {}).items():
        text=shots[int(number)-1]
        try:
            quote=providers.wire_prompt(profile,fragment,job["refs"],partial=True)
        except ValueError:
            # The full shot is already valid. A fragment can split an attachment token.
            quote=text
        quotes[number]=quote if text.count(quote)==1 else text
    if quotes:
        inputs.append([quotes,wf["decisions"]["shots"]["shots"][key]["action"]])
    # A pre-upgrade review of an entire untimed block did not examine each shot.
    cuts=promptcheck.scene_cuts(body)
    if cuts or (promptcheck.SHOT.search(body) and not promptcheck.RANGE.search(body)):
        inputs.append(shots)
    cross = handoffs(pr,key,wf["decisions"],shots)
    if cross:
        inputs.append(cross)
    version = digest(inputs)
    if wf.get("preflight",{}).get(key,{}).get("version")==version:
        return None
    slots = {s:dict(asset=k, subject=pr.jobs[k].get("subject"),sha256=bindings[s])
             for s,k in job["refs"].items()}
    for tag, label in preview.get("labels",{}).items():
        slots[tag]["label"]=label
    for label,tag in providers.source_audio(job["prompt"],job["refs"],profile.get("syntax"),profile.get("mode")).items():
        slots[tag]["source_audio"]=label
    for tag, slot in slots.items():
        if "frame_times" in job:
            slot["at"]=job["frame_times"][tag]
        if tag in credits:
            slot.update(credits[tag])
        if tag.startswith("@视频"):
            rec = pr.db.get("records", {}).get(slot["asset"], {})
            if rec.get("phase") == "approved" and rec.get("sha256") == slot["sha256"]:
                slot.update({k:rec[k] for k in ("path", "duration", "note") if k in rec})
    result = dict(version=version, model=model, slots=slots, shots=shots)
    if quotes:
        result["action_quotes"]=quotes
    if dubs:
        result["dubs"]=dubs
    if cross:
        result["handoffs"] = cross
    if cuts or wire != job["prompt"]:
        result["wire_prompt"] = wire
    return result


_REJECT = re.compile(
    r"(?:^|[。！？!?\n])\s*(?:(?:本镜|本段|复核|审核|结论|判定|结果)\s*[：: ]*\s*)?"
    r"(?:不通过|未通过|退回(?=[：:]|$)|需返修|拒绝|失败|不合格|reject(?:ed)?|fail(?:ed)?)(?=$|[\s:：，,。；;！!、])"
    r"|[，,；;]\s*(?:不通过|需返修|退回(?:重做|修改|返修)?)\s*[。.!！]?\s*$",re.I)


def audit_result(spec, result, observe):
    require(set(result)=={"version","model","slots","shots","continuity"},
            "复核需交 version、model、slots、shots 和 continuity")
    require(result["version"]==spec["version"] and result["model"]==spec["model"],
            "复核版本或模型不符")
    require(result["slots"]=={s:row["asset"] for s,row in spec["slots"].items()},
            "按实际编号逐一核对附件 ID")
    observe(result,["continuity"])
    def evidence(text):
        require(not _REJECT.search(text),"复核明确未通过，请用 reopen 返回最早出错步骤并写出原因")
        value=promptcheck.words(text)
        require(value and value not in {"未通过","不通过","拒绝","退回","失败","缺失","未核对","未检查","需返修",
                                         "不符","有误","未复核","无","待定","待确认","无问题","正常","一致","pass","fail"},
                "投产前复核缺具体依据或存在未解决问题，先核对并按需回退")
        return value
    evidence(result["continuity"])
    rows = result["shots"]
    require(isinstance(rows,list) and len(rows)==len(spec["shots"]),"复核漏镜")
    findings={}
    for i,(row,text) in enumerate(zip(rows,spec["shots"]),1):
        observe(row,["excerpt","finding"])
        require("accept" not in row or row["accept"] is True,
                f"镜{i} 未通过复核，请用 reopen 返回最早出错步骤")
        quote=spec.get("action_quotes",{}).get(str(i))
        require(not quote or quote in row["excerpt"],f"镜{i} 复核摘录未覆盖本镜指定动作，请对照 action_quotes")
        excerpt=promptcheck.words(row["excerpt"])
        finding=evidence(row["finding"])
        require(row["excerpt"] in text and excerpt and finding!=excerpt,
                f"镜{i} 需本镜原句及具体核对依据")
        require(finding not in findings or findings[finding]==text,
                f"镜{i} 不同镜头的复核结论重复，需分别说明")
        findings[finding]=text
