"""Compile a director's decisions to independent requests and an edit, before any billable call."""
from argparse import Namespace
from copy import deepcopy
from graphlib import TopologicalSorter
import hashlib
import math
import json
from pathlib import Path
import re

import editfx
import promptcheck
import providers
import roughcut
import speech_direction
from roughcut import require, number, label, span

MEDIA = {"image":"图片","video":"视频","voice":"音频","music":"音频"}
ID = re.compile(r"[\w-]{1,80}")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def time_cost(beat):
    """Parallel action can overlap speech only as explicitly staged."""
    a,s,p,x,r,v,h = (number(beat.get(k,0)) for k in
                      ("action","speech","pause","parallel","reaction","read","hold"))
    require(min(a,s,p,x,r,v,h)>=0 and x<=min(a,s) and a+s>0, "表演时长或重叠无效")
    require(r+v+h>0 or label(beat.get("continuous")), "须留反应、读清或停留，连续动作须注明衔接")
    return round(a+s+p-x+r+v+h,6)


def fit(cost, cap):
    """Apply discrete and continuous constraints together. Preserve numeric types in old plans."""
    integer = cap.get("integer",False)
    require(type(integer) is bool, "integer 需布尔值")
    if integer:
        cost=math.ceil(cost-1e-6)
    durations = cap.get("durations")
    minimum = number(cap.get("min_seconds",0))
    if durations is not None:
        require(isinstance(durations,list) and durations and all(number(d)>0 for d in durations),
                "时长档应为正数列表")
    require(durations or "max_seconds" in cap, "缺可用时长档或上限")
    maximum = number(cap["max_seconds"]) if "max_seconds" in cap else max(durations)
    require(0<=minimum<=maximum and maximum>0,"入口时长上下限矛盾")
    if durations:
        valid=[d for d in durations if minimum<=d<=maximum and
               (not integer or float(d).is_integer())]
        require(valid,"所有时长档均与入口限制冲突")
        return min((d for d in valid if d>=cost-1e-6),default=None)
    wanted=max(cost,math.ceil(minimum) if integer else minimum)
    return wanted if wanted<=maximum+1e-6 else None


def delivery_text(name, text, cap, *, refs=None):
    """Keep all scene content. Only strip the four internal headings on explicit request."""
    fmt=cap.get("prompt_format","standard")
    require(fmt in ("standard","plain"),name+" 未知正文格式")
    if "max_shots" in cap:
        limit=cap["max_shots"]
        require(type(limit) is int and limit>0,name+" 镜数限制无效")
        body=text.split("【逐镜演绎】")[-1].split("【全局约束】")[0]
        require(len(list(promptcheck.shot_bodies(body)))<=limit,
                name+" 超出入口允许镜数，需换成连续视点或重排")
    if fmt=="plain":
        text=promptcheck.HEADER.sub("",text).strip()
    if providers.TRACK_SLOT.search(text):
        require(cap.get("driver")=="agent" and refs is not None,name+" 同步原声需要已绑定的宿主入口")
    counted = providers.wire_prompt(cap,text,refs) if refs is not None and cap.get("driver")=="agent" else text
    for key,size in (("chars",len(counted)),("prompt_bytes",len(counted.encode("utf-8")))):
        if cap.get(key) is not None:
            limit=cap[key]
            require(type(limit) is int and limit>0,name+" 正文限制无效 "+key)
            require(size<=limit,f"{name} 提交正文 {key}={size} 超过 {limit}，保留关键动作与原句后重写")
    return text


def check_boundaries(beats, single=False):
    """A cut cannot be both mandatory and forbidden, even in offline estimates."""
    require(beats, "缺少表演拍")
    require(not beats[-1].get("lock_next"), "末拍没有可绑定的下一拍")
    for i,b in enumerate(beats):
        for field in ("split_before","lock_next"):
            require(type(b.get(field,False)) is bool, field+" 须为布尔值")
        if i and b.get("split_before"):
            require(not beats[i-1].get("lock_next"),"同一切口同时禁止拆分和要求拆分")
            require(not single,"本段含必须分拍的边界，请将两侧安排到不同生成任务")


def allocate(beats, cap, handles, single=False):
    """Partition whole beats at legal boundaries, minimizing calls then wasted seconds."""
    head,tail = map(number, handles)
    require(beats and min(head,tail)>=0, "需要表演与非负剪余")
    check_boundaries(beats, single)
    costs=[time_cost(b) for b in beats]
    n=len(costs)
    best={n:(0,0,[])}
    for left in reversed(range(n)):
        clock=head
        spans=[]
        for right in range(left+1,n+1):
            if right>left+1 and beats[right-1].get('split_before'):
                break
            end=round(clock+costs[right-1],6)
            spans.append([clock,end])
            clock=end
            seconds=fit(round(end+tail,6),cap)
            if seconds is None:
                break
            if right<n and (single or beats[right-1].get("lock_next")):
                continue
            if right not in best:
                continue
            calls,waste,rest=best[right]
            candidate=(calls+1,waste+seconds-end-tail,
                       [dict(start=left,stop=right,seconds=seconds,src=[head,end],spans=spans.copy())]+rest)
            if left not in best or candidate[:2]<best[left][:2]:
                best[left]=candidate
    require(0 in best, "完整动作或真单镜超过入口，需重排、换入口或在合法动作边界拆分")
    return best[0][2]


CHARACTER_BOARD="横版一张，同一角色、同一衣着比例。左三分之一为上半身近像，脸部放大清晰。右侧等高排列正面全身、四分之三侧身全身、背面全身，头脚完整。"


def video_inputs(jobs):
    """Only images on a generated video's actual input chain are production references."""
    todo=[k for k,j in jobs.items() if j["kind"]=="video" and "file" not in j]
    seen=set()
    while todo:
        k=todo.pop()
        if k in seen or k not in jobs:
            continue
        seen.add(k)
        j=jobs[k]
        refs=j.get("refs",{})
        require(isinstance(refs,dict),k+" refs 须为对象")
        todo.extend(refs.values())
        if "parent" in j:
            todo.append(j["parent"])
    return seen


def validate_image(name, job, jobs, prop_default="single", *, inputs=None):
    role=job["role"]
    if "custom_layout" in job:
        require(type(job["custom_layout"]) is bool, name+" custom_layout 须为布尔值")
    if "character_views" in job:
        require(role=="character" and "file" not in job and job["character_views"] in ("single","four"),
                name+" character_views 只用于新角色图，取 single 或 four")
        require(not job.get("custom_layout"),name+" 自定构图与角色预设视图冲突")
    if "prop_views" in job:
        require(role=="prop", name+" 只有道具可用 prop_views")
    require(role in ("character","prop","scene","frame","other"),name+" 未指定图像用途")
    if "file" in job:
        return
    require(job.get("reason") in ("identity","structure","scale","composition","pose",
                                  "required","continuity","requested","geography"),name+" 无需单独制图")
    require(not job.get("temporary") or job["reason"] in ("requested","required"),name+" 临时状态应由本镜直出")
    if role=="frame":
        require(job["reason"] in ("scale","composition","pose","required","requested"),name+" 关键帧缺必要理由")
    if role=="character":
        require(job["reason"] in ("identity","continuity","requested","required"),name+" 临时造型请写进视频")
        if not job.get("custom_layout"):
            layout=job.get("character_views")
            if layout=="four" or (layout is None and name in (video_inputs(jobs) if inputs is None else inputs)):
                job["prompt"]=CHARACTER_BOARD+job["prompt"]
    if role=="prop":
        require(not (job.get("custom_layout") and "prop_views" in job), name+" 自定构图与预设视图冲突")
        if not job.get("custom_layout"):
            views=job.get("prop_views",prop_default)
            require(views in ("single","three"), name+" 未知道具视图")
            prefix=("同一道具一张图，正面、四分之三侧面、背面等比排列，结构与磨损一致。"
                    if views=="three" else "单件道具，单一视角，突出指定的可见结构。")
            job["prompt"]=prefix+job["prompt"]
    if role=="scene" and not job.get("custom_layout"):
        job["prompt"]="场景全局总览，明确出入口、地标、动线和主光方向。"+job["prompt"]


def timed_inputs(name,j,jobs,route):
    refs,times=j.get("refs"),j.get("frame_times")
    require(route.get("driver")=="agent" and isinstance(refs,dict) and refs
            and isinstance(times,dict) and refs.keys()==times.keys(),
            name+" 定时关键帧限已核实的 agent，frame_times 须对应每张图")
    prev=-1
    for n in range(1,len(refs)+1):
        key="@图片"+str(n)
        item=jobs.get(refs.get(key),{}) if label(refs.get(key)) else {}
        require(item.get("kind")=="image" and item.get("role")=="frame",name+" 只能按号绑定实景帧 "+key)
        at=number(times[key])
        require(0<=at<=number(j["seconds"]) and at>prev,name+" 关键帧须按编号在生成时长内严格递增")
        prev=at


def plan_defaults(source, previous=None):
    """An unmarked stored v1 used three views. New projects default to single."""
    if "prop_default" in source:
        return source
    return dict(source,prop_default=previous.get("prop_default","three") if previous is not None else "single")


def compile_plan(source, profiles, *, performance=None, records=None, workflow=None):
    import flow
    data=deepcopy(source)
    # Derived reports belong to this compilation only. Keep the saved source intact.
    for field in ("_inspection","_sizes","_previs","_style_review"):
        data.pop(field,None)
    jobs=data["jobs"]
    require(type(data["version"]) is int and data["version"]==1 and isinstance(jobs,dict) and jobs, "工程版本或任务表无效")
    require(all(ID.fullmatch(k) for k in jobs),"任务名只用文字、数字、下划线、短横线")
    book=data.get("voices",{})
    for who,style in book.items():
        require(isinstance(style,dict) and ("actor" not in style or label(style["actor"])),
                who+" 发声阶段与画面身份对应无效")
    if "dimensions" in data:
        import dimensions
        sizing=dimensions.prepare(data)
        data['_sizes']=sizing
    palette=data.get("design",{})
    for token,value in palette.items():
        require(ID.fullmatch(token) and label(value),"造型、美术或道具设定应为可见特征短句")
    for job in jobs.values():
        if "prompt" not in job or job.get("kind") not in ("image","video"):
            continue
        text=flow.expand(job["prompt"],data)
        if job.get("kind")=="image":
            require("{{" not in text and "}}" not in text,"未解析图片变量")
        job["prompt"]=text
    # Establish time roles before deriving any wait or shared-frame edge.
    for name,j in jobs.items():
        route=profiles.get(j.get("route"),{})
        if route.get("mode")=="keyframes" and j.get("kind")=="video" and "file" not in j:
            timed_inputs(name,j,jobs,route)
        else:
            require("frame_times" not in j,name+" 只有 keyframes 入口能接收 frame_times")
    import handoffplan
    data["_handoffs"]=[]
    if "layouts" in data.get("shotmap",{}):
        import atmosphere, shotmap
        atmosphere.dependencies(data["jobs"],shotmap.resolve(data),data["_handoffs"])
    hard={k:set(j.get("wait_for",[])) for k,j in jobs.items()}
    if "scene_states" in data.get("shotmap",{}):
        import shotmap
        shotmap.scene_handoff(data,profiles=profiles)
    if "entity_states" in data.get("shotmap",{}):
        import entity_handoff, shotmap
        entity_handoff.check(data,shotmap.resolve(data),profiles=profiles)
    handoffplan.bind(data,profiles,hard)
    inputs=video_inputs(jobs)
    roots={}
    identities={}
    graph={}
    for name,j in jobs.items():
        require(j["kind"] in MEDIA,name+" 媒体类型无效")
        refs=j.setdefault("refs",{})
        require(isinstance(refs,dict),name+" refs 须为对象")
        if "file" in j:
            require(label(j["file"]) and not Path(j["file"]).is_absolute() and ".." not in Path(j["file"]).parts,
                    name+" 素材路径必须在工程内")
            require(not refs and not any(k in j for k in ("route","prompt","parent")), name+" 已有文件不可混用生成指令")
        else:
            require(label(j.get("prompt")),name+" 缺内容")
            require(j.get("route") in profiles,name+" 未指定有效入口")
        if "frame_origin" in j:
            origin=j["frame_origin"]
            require(j.get("role")=="frame" and j["kind"]=="image" and "file" in j
                    and isinstance(origin,dict) and origin.get("job") in j.get("wait_for",[])
                    and jobs.get(origin["job"],{}).get("kind")=="video"
                    and all(label(origin.get(f)) for f in ("observed","image","source"))
                    and number(origin["pts"])>=0,name+" 继承帧需保留来源、版本和观察记录")
        if j["kind"]=="image":
            validate_image(name,j,jobs,data.get("prop_default","single"),inputs=inputs)
            if j["role"] in ("character","prop","scene"):
                subject=j["subject"]
                key=(j["role"],subject)
                ver=key+(j.get("stage","base"),)
                require(label(subject) and ver not in identities, name+" 重复造型，优先复用")
                identities[ver]=name
                if "parent" not in j and "file" not in j:
                    require(key not in roots,name+" 禁止独立重建同主体，请指定 parent")
                    roots[key]=name
        if j["kind"]=="voice" and "file" not in j:
            require(j["track"] in ("inner","narration","adr","reference"),name+" 请标明声音用途")
            style=book[j["speaker"]]
            require(label(style["tone"]) and label(j.get("delivery")),name+" 缺阶段声音或表演指示")
            j["delivery"]=style["tone"]+"。"+j["delivery"]
            if style.get("options"):
                j["options"]={**j.get("options",{}), **style["options"]}
    compiled_text={}
    if performance is None and ("flow" in data or "transforms" in data or "combat" in data):
        performance={}
    for name,j in jobs.items():
        refs=j["refs"]
        if "parent" in j:
            parent=j["parent"]
            other=jobs[parent]
            require(j["kind"]==other["kind"]=="image" and other["role"]==j["role"]
                    and other["subject"]==j["subject"] and refs.get("@图片1",parent)==parent,
                    name+" 母图身份或槽位冲突")
            refs["@图片1"]=parent
        elif j["kind"]=="image" and "file" not in j and j["role"] in ("character","prop","scene"):
            require(not any(k!=name and t["kind"]=="image" and "file" in t and t["role"]==j["role"]
                            and t["subject"]==j["subject"] for k,t in jobs.items()),name+" 已有母图，请引用派生")
        deps=set(refs.values()) | set(j.get("wait_for",[]))
        require(deps<=jobs.keys() and name not in deps,name+" 依赖缺失或自引用")
        graph[name]=deps
        if "file" in j:
            continue
        p=profiles[j["route"]]
        require(p["driver"] in ("fal","queue","agent"), "未知入口")
        # One source frame may fill two distinct temporal slots, never two reference slots.
        shared=(j["kind"]=="video" and p.get("mode")=="ends" and "@图片1" in refs
                and refs["@图片1"]==refs.get("@图片2"))
        require(len(refs)==len(set(refs.values()))+int(shared),name+" 重复绑定同一素材")
        for medium,limit in (("图片","images"),("音频","audio"),("视频","video")):
            tags={k for k,v in refs.items() if MEDIA[jobs[v]["kind"]]==medium}
            require(tags=={"@"+medium+str(i+1) for i in range(len(tags))} and
                    len(tags)<=p.get(limit,0), name+" 参考类型、编号或槽数错误 "+medium)
        require(len(refs)<=p.get("total",len(refs)),name+" 总附件过多")
        require(sum(k.startswith("@图片") for k in refs)>=p.get("min_images",0),name+" 缺入口要求的图片")
        # Preserve a previously submitted sheet only if the original job signature
        # matches exactly. Unsubmitted jobs and all explicit layout changes use current rules.
        rec=(records or {}).get(name,{})
        if (j["kind"]=="image" and j["role"]=="character" and name not in inputs
                and not j.get("custom_layout") and "character_views" not in j
                and rec.get("phase") in ("approved","review","claimed","sending","unknown","queued")):
            previous=dict(j,prompt=CHARACTER_BOARD+j["prompt"])
            if digest([previous,p,None])==rec.get("signature"):
                j["prompt"]=previous["prompt"]
        providers.validate(p,j)
        if j["kind"] == "image" and "@" in j["prompt"]:
            missing = {m[0] for m in promptcheck.REF.finditer(j["prompt"])} - refs.keys()
            require(not missing or rec.get("signature") == digest([j,p,None]),
                    name+" 制图提示引用了未绑定的附件 "+" ".join(sorted(missing)))
        if j["kind"]!="video":
            continue
        mode=j["mode"]=p["mode"]
        require(mode in ("text","first","last","ends","keyframes","reference","edit","extend"),"入口模式无效")
        if mode=="last":
            require(p["driver"]=="agent" and set(refs)=={"@图片1"},name+" 单尾帧限已核实的 agent 入口，只传一张尾帧")
        if mode in ("first","last","ends"):
            require(len([t for t in refs if t.startswith("@图片")])==(2 if mode=="ends" else 1),
                    name+" 首尾帧模式图片槽数量不符")
            for i in range(1,3 if mode=="ends" else 2):
                require(jobs[refs["@图片"+str(i)]]["role"]=="frame",name+" 首尾须用实景画面")
        if mode in ("edit","extend"):
            require("@视频1" in refs,name+" 需要源片")
        if mode=="text":
            require(not refs,name+" 文生不得带附件")
        if "audio_only_reference" in p:
            require(type(p["audio_only_reference"]) is bool,name+" audio_only_reference 须为布尔值")
        if mode=="reference":
            require("@图片1" in refs or "@视频1" in refs or
                    (p.get("audio_only_reference") is True and "@音频1" in refs),
                    name+" 参考模式缺有效参考")
        cast=j.get("cast",{})
        for who,asset in cast.items():
            require(asset in refs.values() and jobs[asset].get("role")=="character"
                    and jobs[asset]["subject"]==who,name+" 角色版本未绑定 "+who)
        for asset in refs.values():
            if jobs[asset].get("role")=="character":
                require(cast.get(jobs[asset]["subject"])==asset,name+" 需要按本段身份选定单一阶段")
        require(type(j["native"]) is bool and (not j["native"] or p.get("native")),name+" 不支持原生声音")
        require(fit(number(j["seconds"]),p)==j["seconds"] and j["seconds"]>0,name+" 不支持的时长")
        beats=j["beats"]
        group=allocate(beats,p,j["handles"],True)[0]
        require(group["seconds"]<=j["seconds"],name+" 表演或余量不足")
        j["spans"]=group["spans"]
        # Build only model-facing text. Director notes never go to the transport.
        s=j["prompt"]
        inline=p.get("prompt_format")=="plain" and not promptcheck.HEADER.search(s)
        if inline:
            # Reuse the same quote, shot and lock checks. The source stays untouched.
            s="【逐镜演绎】\n"+s
        speakers=set()
        offset=s.find("【逐镜演绎】")+len("【逐镜演绎】")
        h3=p.get("driver")=="agent" and p.get("syntax")=="h3"
        for b in beats:
            if "voice_src" in b:
                speech_direction.voice_slice(b,jobs.get(b.get("voice"),{}))
            require("echo_of" not in b or b.get("voice"), name+" 回响缺独立声音")
            if b.get("line"):
                who=b.get("speaker")
                require(label(who) and who in book and label(book[who].get("tone")), name+" 缺发声人或声线")
                require(label(b["line"]),name+" 原句不能为空")
                if "mouth" in b:
                    require(b["mouth"] in ("画外", book[who].get("actor",who)),
                            name+" 现场动嘴者与发声人冲突")
                require(j["native"] and b.get("speech",0)>0 and b["line"] in s,name+" 现场台词缺声音、时长或原句")
                next_offset=s.find(b["line"],offset,s.find("【全局约束】") if "【全局约束】" in s else len(s))
                require(next_offset>=0,name+" 原句须在逐镜演绎中按发声次序出现")
                offset=next_offset+len(b["line"])
                if who not in speakers:
                    token="{{voice:"+who+"}}"
                    require(s.count(token)==1 and label(book[who]["tone"]),name+" 每段声线只绑定一次 "+who)
                    if h3 and s.index(token)>next_offset:
                        # A summary may mention the words before the speaker is introduced.
                        next_offset=s.find(b["line"],s.index(token)+len(token))
                    require(s.index(token)<next_offset,name+" 声线须在该角色首句前")
                    s=s.replace(token,book[who]["tone"])
                    offset+=len(book[who]["tone"])-len(token)
                    speakers.add(who)
            if b.get("voice"):
                v=b["voice"]
                require(v in jobs and jobs[v]["kind"]=="voice" and jobs[v].get("track")!="reference"
                        and b.get("speech",0)>0 and not b.get("line"),
                        name+" 独立发声须留时且与同期句分开")
                if jobs[v].get("track") in ("inner","narration") and b.get("mouth"):
                    require(b["mouth"]=="画外",name+" 心声旁白不能指派可见口型")
                deps.add(v)
        require("{{" not in s and "}}" not in s, name+" 未解析正文变量")
        j["prompt"]=s
        separate=[]
        for index,b in enumerate(beats):
            if not b.get("voice"):
                continue
            v=jobs[b["voice"]]
            phrase=v.get("prompt") or v.get("transcript")
            if "echo_of" in b:
                original=b["echo_of"]
                require(type(original) is int and 1<=original<=index and label(phrase)
                        and beats[original-1].get("line")==phrase, name+" 回响须指向早先同句的现场拍")
            elif phrase:
                separate.append(phrase)
        checks=Namespace(seconds=j["seconds"],separate=separate,chars=None,
                         images=p.get("images",0),audio=p.get("audio",0),video=p.get("video",0))
        checks.plain=inline
        errors=promptcheck.inspect(s.split("\n",1)[1] if inline else s,checks,j["seconds"])
        require(not errors,name+" "+"，".join(errors))
        if "coverage" in j:
            import shot_read
            body=s.split("【逐镜演绎】")[-1].split("【全局约束】")[0]
            j["spans"]=shot_read.schedule(name,j,body,time_cost)
        require(set(refs)=={"@"+a+b for a,b in promptcheck.REF.findall(s)}
                and (refs or "【参考素材】" not in s),name+" 槽位与正文不一致")
        if performance is not None:
            performance[name]=s.split("【逐镜演绎】")[-1].split("【全局约束】")[0]
        compiled_text[name]=delivery_text(name,s,p,refs=refs)
    order=list(TopologicalSorter(graph).static_order())
    handoffplan.check_graph(data,graph,order)
    if "edit" in data:
        spec=timeline(data,None)
        rows,*_=roughcut.plan(spec,Path.cwd(),False)
        runs=speech_direction.check_runs(workflow,jobs,spec)
        voice_items=[item for item in spec.get("voices",[])
                     if item["asset"] not in runs or item.get("intentional_echo") is not True]
        for clip,row in zip(spec["clips"],rows):
            j=jobs[clip["asset"]]
            if "file" in j:
                continue
            length = cut_length(data, clip["asset"], None)
            require(row["sound_out"]<=length+1e-6,clip["id"]+" 声桥超出生成段时长")
            used_spans=spec.get("observed_spans",{}).get(clip["asset"],j["spans"])
            for b,(start,end) in zip(j["beats"],used_spans):
                if b.get("voice") and min(end,row["src_out"])>max(start,row["src_in"]):
                    offset=row["dst_in"]-row["src_in"]
                    left=offset+max(start,row["src_in"])
                    right=offset+min(end,row["src_out"])
                    if "voice_src" in b:
                        speech_direction.check_slice(b,voice_items,left,right)
                    require(any(item["asset"]==b["voice"] and
                                item["at"]<right-1e-6 and item["at"]+item["src"][1]-item["src"][0]>left+1e-6
                                for item in voice_items),clip["id"]+" 配音缺失或未落在对应镜头")
        for item in spec.get("voices",[]):
            v=jobs[item["asset"]]
            phrase=v.get("prompt",v.get("transcript"))
            if not phrase or item["track"] not in ("inner","narration"):
                continue
            for clip,row in zip(spec["clips"],rows):
                if item["at"]<row["dst_out"] and item["at"]+item["src"][1]-item["src"][0]>row["dst_in"]:
                    video=jobs[clip["asset"]]
                    text=video.get("prompt","")
                    echo=any(b.get("voice")==item["asset"] and "echo_of" in b for b in video.get("beats",[]))
                    require(phrase not in text or echo or item.get("intentional_echo"),clip["id"]+" 后配句重复进入视频")
        needed={i["asset"] for i in tracks(spec)}|set(data.get("deliver",[]))
        require(needed<=jobs.keys(),"未定义交付项")
        for name in reversed(order):
            if name in needed:
                needed.update(graph[name])
        unused=[n for n in jobs if n not in needed and "file" not in jobs[n]]
        require(not unused,"删除未采用的生成任务 "+str(unused))
    if "direction" in data:
        import storyproof
        storyproof.review(data, rows if "edit" in data else None)
    if "locks" in data:
        import storylink
        storylink.review_locks(data, spec if "edit" in data else None, rows if "edit" in data else None)
    if "vfx" in data:
        import vfxcheck
        vfxcheck.review(data)
    bodies={}
    if "shotmap" in data:
        import shotmap
        bodies=shotmap.validate(data)
    for key,text in compiled_text.items():
        j = jobs[key]
        j["prompt"] = text
        profile = profiles[j["route"]]
        # Old receipts must stay readable. Recheck the wire version before any new dispatch.
        saved = (records or {}).get(key, {}).get("signature")
        if saved and saved==digest([j,profile,None]):
            delivered=text
        else:
            speech_direction.check_h3(key,j,jobs,profile)
            delivered=providers.wire_prompt(profile,text,j["refs"])
        if delivered != text:
            for beat in j["beats"]:
                if beat.get("line"):
                    require(beat["line"] in delivered, key+" 转换参考编号后丢失台词原句")
        for lock in data.get("locks",[]):
            if lock["asset"] == key:
                require(lock["text"] in text, key+" 移除栏目后锁定内容缺失")
                require(lock["text"] in delivered, key+" 转换参考编号后丢失锁定原文")
    if "dimensions" in data:
        dimensions.validate(data,sizing)
    if "treatment" in data:
        import treatment
        treatment.validate(data,profiles)
    if "scale_links" in data.get("shotmap",{}):
        import sizelink
        sizelink.connect(data,bodies)
    if "previs" in data:
        import perspective
        data["_previs"]=perspective.audit(data,bodies)
    if "combat" in data:
        import combat
        combat.audit(data,bodies=bodies)
    if "transforms" in data:
        import transform
        transform.prepare(data,bodies)
    if "shortform" in data:
        import shortform
        shortform.prepare(data,bodies)
    if "flow" in data:
        flow.prepare(data,bodies,performance)
        if any("stage" in rule for rule in data["flow"].values()):
            import blocking
            blocking.check(data,bodies,profiles)
    if "moments" in data:
        import setpieces
        setpieces.prepare(data,bodies)
    if "inspection" in data:
        import inspection
        data['_inspection']=inspection.audit(data)
        if "conform" in data["inspection"]:
            from conform import windows
            require("edit" in data,"按时码终验须有剪辑计划")
            windows(data["inspection"],spec,rows,data)
    return data,graph,order


def tracks(spec):
    return spec["clips"]+spec.get("voices",[])+editfx.music_items(spec)


def cut_length(data, key, records):
    # Extending changes the possible source clock, never the original order.
    job = data["jobs"][key]
    measured = data["edit"].get("observed_returns", {}).get(key)
    if job.get("mode") != "extend" or not measured:
        return job["seconds"]
    duration = number(measured["duration"])
    if records is not None:
        record = records[key]
        require(record.get("phase") == "approved" and record.get("sha256") == measured["sha256"]
                and record.get("duration") == duration, key+" 延长回片已变，须重新量取剪点")
    return duration


def timeline(data,records):
    spec=deepcopy(data["edit"])
    jobs=data["jobs"]
    speech = spec.pop("observed_speech",{})
    require(isinstance(speech,dict), "实测对白须按视频、拍号登记")
    for key, timing in speech.items():
        job = jobs.get(key,{})
        require(job.get("kind")=="video" and "file" not in job and isinstance(timing,dict)
                and timing, key+" 实测对白需要生成段与拍号")
        bounds = spec.get("observed_spans",{}).get(key,job["spans"])
        require(len(bounds)==len(job["beats"]),key+" 实测表演数与计划不符")
        for n, pair in timing.items():
            require(n in {str(i) for i,b in enumerate(job["beats"],1) if b.get("line")},
                    key+" 实测对白拍号无对应现场句 "+str(n))
            left, right = span(bounds[int(n)-1])
            first, last = span(pair)
            require(left<=first and last<=right,key+" 实测对白超出表演拍")
    require("story" in spec, "给出放映事件次序 story")
    for group,kind in [(spec["clips"],"video"),(spec.get("voices",[]),"voice"),(editfx.music_items(spec),"music")]:
        for pos,item in enumerate(group):
            key=item["asset"]
            j=jobs[key]
            require(j["kind"]==kind, key+" 剪辑轨道类型错误")
            item["file"]=records[key]["path"] if records else key
            item["verified"]=bool(records and records[key]["phase"]=="approved")
            a,b=span(item["src"])
            if kind=="voice":
                if records and "file" not in j:
                    require((a<.001 and abs(b-records[key]["duration"])<=.001) or label(item.get("trim_reason")),
                            key+" 正式音轨未完整采用，需实听后注明裁切依据")
                require(j.get("track",item["track"])==item["track"],key+" 人声轨不一致")
            if kind=="music" and records:
                require(item.get("cleared") is True and label(item.get("rights")),key+" 缺少可用依据")
            if kind=="music" and "file" not in j:
                require(item.get("origin")=="ai" and spec.get("music_mode") in ("ai","mixed"),"未指定 AI 配乐")
            if kind!="video" or "file" in j:
                continue
            length = cut_length(data, key, records)
            require(b<=length,key+" 采用区间超出源长")
            # The native cut can reach into a neighbouring take's picture time.
            sound_a = a + number(item.get("audio_shift",0))
            sound_b = b + (number(group[pos+1].get("audio_shift",0)) if pos+1<len(group) else 0)
            spans=spec.get("observed_spans",{}).get(key,j["spans"])
            require(len(spans)==len(j["beats"]),key+" 实测表演数与计划不符")
            last=0
            for n,(beat,pair) in enumerate(zip(j["beats"],spans),1):
                x,y=span(pair)
                require(x>=last and y<=length,key+" 实测表演顺序或区间错误")
                last=y
                if min(y,b)-max(a,x)>1e-6 and not beat.get("trimmable"):
                    item.setdefault("keep",[]).append([x,y])
                if beat.get("line"):
                    spoken = speech.get(key,{}).get(str(n))
                    # Legacy unmeasured trimmable material retains its existing opt-out.
                    if spoken or not beat.get("trimmable"):
                        u,v = spoken or [x,y]
                        if (min(b,v)-max(a,u)>1e-6 or
                                min(sound_b,v)-max(sound_a,u)>1e-6):
                            item.setdefault("protect",[]).append([u,v])
    return spec
