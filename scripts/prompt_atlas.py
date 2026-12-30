"""Read the same prompt library from a standalone brief, the MCP and V2 film tasks."""
import argparse
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from roughcut import label,require
from stylebook import simile

ROOT=Path(__file__).resolve().parents[1]
AXES=("genre","form","style","fx")
MODES={
    "text":"无附件。恢复起幅、空间和主体识别点，正文不得假借素材编号。",
    "first":"只有首帧。画中已发生的事不重演，从该姿势接下一步。",
    "last":"先核实入口支持单独尾帧。从落幅姿态倒推动作和机位。正序写清起势、怎样抵达，别把结局当成起点。",
    "ends":"按两帧实际姿态安排中间动作、落点和取景，不能跨过必要接触。",
    "keyframes":"核实入口可定时。按实传秒数写图间发生的事，哪一处先动，机位如何看清改变。中间图不作首尾。",
    "reference":"按实传编号说明每件素材管什么。身份、材质、动作、声音分开，参考图不当然是首帧。",
    "edit":"点明源片、源时间和画面区域。只写这处从什么改成什么，以及要保留的动作、视角与声音。",
    "extend":"先确认入口支持所需方向。补片头让新增段的落幅接到原首帧，续片尾从原末态往下演。接住速度、方向和声音，不重播接缝。"
}
STAGES={"scope","story","design","bases","shots","plan","preflight","review","edit"}
# One reading of the brief for the catalogue, open-ended options and art notes.
# Never rewrite the original commission, script, dialogue or provider request.
QUOTED=re.compile(r"""“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』|"[^"]*"|'[^'\n]*'|《[^》]*》""")
LITERAL=r"台词|对白|旁白|字幕|独白|心声|标题|片名|口号|文案|字样|屏显|文字|[黑白红金大细小]字"
SPEECH=re.compile(r"(?:"+LITERAL+r"|说|喊|念|问|回答|写着|印着|读出|耳语|吼|低语|一句|提到|讲解|读到|打出)(?:中|里|的|着|了|出|道|是|为|只有|一句|就叫)*[\s:：,，]*$")
MENTION=re.compile(r"\s*(?:(?:只|仅|才)?(?:是|当作|作为|出现在|写在|放在)(?:"+LITERAL+
                   r")|[这那]?[一二两三四五六七八九十\d]+个?字|[这那]一?[行个条串段](?:小?字|选项|标签|字段|提示|按钮|菜单|状态))")
SEGMENT=r"后半(?:段)?|下一(?:镜|段)|第[一二三四五六七八九十\d]+(?:幕|段|镜)"
HEADING=re.compile(r"(?im)^[ \t#*【\[]*((?:负面|负向|正面|正向)(?:提示词|词)?|(?:negative|positive)(?: prompt)?)[\]】* \t]*[:：]")
CLAUSE=re.compile(r"[,，。；;！!？?\n]|而是|但(?:是)?|不过|只(?:要|拍|看|用|留|允许)|改[为成用]|换成|转为|"+SEGMENT)
SWITCH=re.compile(
    r"(?P<keep>(?:不[要能许准可]?|别)(?:删[掉除]?|去掉|取消|排除|只做)|保留|采用|需要|换用|加入|要用|允许|仍用)"
    r"|(?:(?<![特识分区告离性类级个])别|不(?:再|必|许|准|能|想|可)?(?:需要|要|用|使用|拍|做|加|含|带|出现|允许|保留|有|给|放|走|是|搞)|"
    r"不能|不许|不准|禁用|禁止|排除|拒绝|避免|避开|去掉|取消|无须|无需|切忌)"
    r"|(?P<absence>没有|无)|(?P<end>的)")
NOUN=re.compile(r"游戏技能|魔法|法术|施法|仙[法术]|斗法|异能|特效|生物|武器|角色|怪物|人物出场|机关|粒子")
QUALIFIER=re.compile(r"任何|明显|额外|强烈")


def topic_in(text, anchored=False):
    """Recognize a catalogue term after 无 without negating 无敌帧 or 无声喜剧."""
    s=unicodedata.normalize("NFKC",text).lstrip().casefold()
    patterns=[NOUN]+[p for _,_,p in catalog().values()]
    return any((p.match if anchored else p.search)(s) for p in patterns)


# Read the grammatical person of narration before 改为 / 采用 separate it
# from the speaker. Only normalize retrieval cues, never the user's brief.
VOICE = r"(?:旁白|画外音|独白|心声|念白|自述|口述|配音|解说|讲述|叙述|叙事|写作)"
NARRATOR = re.compile(r"("+VOICE+r"\s*[:：]?\s*(?:请)?(?:用|是|为|以|选|采用|使用|改用|改为|换成|设为)?\s*)"
                      r"第一人称(?=\s*(?:[，。；,;！!?？、]|$))")
VIEW_MENTION = re.compile(r"(?:第一人称(?:视角)?|第一视角|主观(?:视角|镜头|机位)|(?<![a-z])POV)\s*"
                          r"(?=只用于"+VOICE+r"|(?:改成|换成|改为)(?:固定|客观|越肩|过肩|俯拍|远景|第三人称))",re.I)
NON_CAMERA = re.compile(r"(?:的|来写|写|来|仅用于)?"+VOICE+
                        r"|(?:射击|冒险|动作)?游戏的?(?:海报|包装|封面|宣传画)"
                        r"|讲自己|写.{0,8}稿|(?:只是|仅作|只作).{0,5}(?:标题|字幕|文案)")


def intent_parts(text):
    """Separate literal speech and scoped exclusions from retrieval cues."""
    def quoted(m):
        literal=SPEECH.search(text[max(0,m.start()-20):m.start()]) or MENTION.match(text,m.end())
        return " " if literal else m[0]
    wanted,omitted=[],[]
    body,*blocks=HEADING.split(QUOTED.sub(quoted,text))
    for tag,content in zip(blocks[::2],blocks[1::2]):
        if tag.casefold().startswith(("负","negative")):
            content,_,tail=content.strip().partition("\n\n")
            omitted.append(content)
            content=tail
        body+="\n"+content
    if "第一人称" in body:
        body=NARRATOR.sub(r"\1 ",body)
    body=VIEW_MENTION.sub(" ",body)
    # An explicit replacement names two powers, but requests only the latter.
    # Keep both in transformations and keep the subject of a camera/style edit.
    if re.search(r"把|将",body):
        fx=catalog()["fx"][1]
        def replace_power(m):
            if norm(m[2]) in fx and norm(m[3]) in fx:
                omitted.append(m[2])
                return m[1]+m[3]
            return m[0]
        body=re.sub(r"(^|[，,。；;\n])\s*请?[把将]\s*(\w{1,16})\s*(?:改为|改成|换成)\s*(\w{1,16})(?=\s*(?:[，,。；;！!？?\n]|$))",
                    replace_power,body)
    for part in CLAUSE.split(body):
        if re.search(r"(?:别|不要)把.+(?:去掉|删掉|取消|排除)\s*$",part):
            wanted.append(part)
            continue
        if re.search(r"(?:不要|不用|禁用|去掉|不许出现|不准出现|免了|排除|撤[掉了]|删[掉了]|取消|作罢|算了)[吧了啊哈]?\s*$",part):
            omitted.append(part)
            continue
        start,dest,modifier=0,wanted,False
        for op in SWITCH.finditer(part):
            # “无打斗和惊吓的水墨喜剧” excludes the modifier, not its head.
            if op["end"]:
                phrase=part[start:op.start()]
                if not modifier or (QUALIFIER.match(phrase) and not topic_in(phrase)):
                    continue
            if op["absence"]=="无" and not (QUALIFIER.match(part,op.end()) or topic_in(part[op.end():],anchored=True)):
                continue
            # “禁止加入” and “不要再采用” are single negative predicates.
            if op['keep'] and dest is omitted and not part[start:op.start()].strip(" 再也去"):
                continue
            if op.start()>start:
                dest.append(part[start:op.start()])
            start,dest=op.end(),wanted if op['keep'] or op['end'] else omitted
            modifier=dest is omitted and (modifier or bool(op['absence']))
        if part[start:]:
            dest.append(part[start:])
    return "，".join(wanted),"，".join(omitted)


def norm(s):
    return re.sub(r"[\s_-]","",unicodedata.normalize("NFKC",s).casefold())


TABLES=tuple(ROOT/"references"/("atlas-"+axis+".md") for axis in AXES)
MODEL_TABLE=ROOT/"assets"/"atlas-models.json"
_read=ContextVar("atlas_read",default=Path.read_bytes)


@contextmanager
def reading():
    """Read each requested page once per operation, independently for overlapping calls."""
    token=_read.set(lru_cache(maxsize=len(TABLES)+1)(Path.read_bytes))
    try:
        yield
    finally:
        _read.reset(token)


def catalog():
    return _catalog(tuple(map(_read.get(),TABLES)))


@lru_cache(maxsize=1)
def _catalog(pages):
    db={}
    for axis,page in zip(AXES,pages):
        rows=[[cell.strip() for cell in s.strip("|").split("|")]
              for s in page.decode("utf-8-sig").splitlines() if s.startswith("| ")]
        names,aliases,spaced={},{},{}
        for row in rows[1:]:
            require(len(row)==len(rows[0]) and all(row),"资料库列缺失 "+axis)
            group=row.pop(0) if axis=="fx" else None
            terms=row[0].split("、")
            key=terms[0]
            require(key not in names,"类别重名 "+key)
            names[key]=dict(names=terms,setup=row[1],move=row[2])
            if group:
                names[key].update(group=group,after=row[3])
            for term in terms:
                require(aliases.setdefault(norm(term),key)==key,"查询词冲突 "+term)
                if " " in term:
                    spaced[norm(term)]=r"\s*".join(re.escape(norm(x)) for x in term.split())
        # Do not consume the start of 招架 in 接连招架.
        if axis=="fx":
            spaced.update(连招=r"连招(?![呼架聘募]|手(?!法|感|册))",连段=r"连段(?!子)",破招=r"破招(?!牌)")
        tokens=sorted(aliases,key=len,reverse=True)
        pattern=re.compile("|".join((r"(?<![a-z0-9])" if t[0].isascii() else "")+
                                    spaced.get(t,re.escape(t))+(r"(?![a-z])" if t[-1].isascii() else "") for t in tokens))
        db[axis]=(names,aliases,pattern)
    return db


def models():
    return _models(_read.get()(MODEL_TABLE))


@lru_cache(maxsize=1)
def _models(page):
    return json.loads(page)


def model_card(model, mode="", example=False):
    require(mode in (*MODES,""),"需实际输入模式")
    # These are authoring hints, not provider capability discovery.
    table=models()
    family=next((name for name,p in table.items() if re.search(p["pattern"],model,re.I)),None)
    row=table.get(family,{})
    # Later matches can narrow a version (e.g. Flash). Never infer endpoint availability.
    for edition in row.get("editions",()):
        if re.search(edition["pattern"],model,re.I):
            row={**row,**edition}
    guide=row.get("base","核对实际接口与示例。保留原稿关键动作，未知型号不套用别家语法。")
    if mode in ("reference","edit","extend"):
        guide=row.get("reference_base",guide)
    out=dict(family=family or "待核入口",model=model,mode=mode or "待核",write=guide,
             input=row.get(mode,MODES.get(mode,"先确认文生、首帧、尾帧、首尾、多参、编辑还是延长。")),
             check=row.get("review","逐项核对实际附件、语种、声画和输入限制。"))
    if row:
        if "edition" in row:
            out["edition"]=row["edition"]
        out["source"]=row.get(mode+"_source",row["source"])
        key=mode+"_example"
        if example and mode=="text":
            out[key]=row["example"]
        elif example and row.get(key):
            out[key]=row[key]
    return out


def validate(palette):
    require(isinstance(palette,dict) and set(palette)<=set(AXES),
            "palette 可选 genre、form、style、fx")
    for axis,items in palette.items():
        require(isinstance(items,list) and all(label(x) for x in items),
                "palette."+axis+" 用名称列表。空列表关闭该项。")


def find(text):
    return _matches(intent_parts(text)[0])


# Short everyday uses of these aliases need corroboration in prose. The
# standalone lookup, explicit palette and long names remain unambiguous.
AMBIGUOUS=set("虚化 相位 纳米 隐形 翻滚 抓取 吸收 镜像 领域 牵引 二阶段 蜂群 引力 复苏 替身 封印 闪避 水系 藤蔓 时停 闪现".split())
CLASH=r"(?:交锋|交手|开打|打斗|战斗|对战|对攻|攻防|斗法|格挡|接招|出招|拆招|反击|抢攻|缠斗|对决)"
DURING=r"(?:时|中|途中|过程中|期间|的时候|之际)"
POWER=re.compile(r"(?:法术|魔法|仙术|施法|神通|技能|异能|发动|释放|施展|启动|大招|展开|制造|召唤|使出|施放)(?:[了的]|名为|[：:“])?$")


def style_suffix(prefix):
    # In “剪纸风魔法” 风 ends the style. A separate “风魔法” names the element.
    stem=prefix.removesuffix("画")
    if stem.endswith(("手绘","写实","古","国")):
        return True
    return any(prefix.endswith(term.removesuffix("风")) or stem.endswith(term)
               for axis in ("style","genre") for term in catalog()[axis][1])


def effect_in_context(term, before, after, family, prior):
    """Keep words inside ordinary nouns and timing instructions out of power suggestions."""
    # Distinguish a transformation into a dragon from a dragon becoming
    # something else, and motion echoes from a display fault.
    if term == "龙化" and (after.startswith(("石","作","为","身")) or
                         (after.startswith("成") and not after.startswith("成功"))):
        return False
    if term == "化龙" and before.endswith("消") and after.startswith("虾"):
        return False
    if term in {"残像","残影"} and (re.search(
            r"(?:修复|去除|消除|清除|去掉|测试|检测).{0,5}$",before)
            or after.startswith(("测试","检测","故障","原理"))):
        return False
    if ((term == "水龙" and re.match("头|带(?!走|着|动|来|起)", after))
            or (term == "火龙" and after.startswith("果"))
            or (term in {"水龙", "火龙"} and (before.endswith("舞") or re.match("舞(?!动|起|出|着)", after)))
            or (term.endswith("系") and after.startswith(("统", "列", "数")))
            or (term == "时间回溯" and before.endswith(("按", "按照", "根据")))):
        return False
    talk = re.search(r"(?:谈|聊|讲|提到|讨论)(?:起|解|述|到|了)?(什么[是叫])?$", before)
    if talk and (talk[1] or re.match(r"的?(?:拍摄|制作|创作|实现)?(?:原理|流程|历史|价格|成本|预算|概念|定义|来历|含义)", after)):
        return False
    if term not in AMBIGUOUS or POWER.search(before) or re.match("术|技能|魔法|异能|大招",after):
        return True
    combat = re.search(r"交锋|斗法|对战|使出|刺客|法师|术士|敌人|技能|战斗|游戏|玄幻|仙侠", prior[-16:] + before[-12:])
    if term == "时停":
        return (not before or bool(re.search(r"(?:开启|掌控|打破|解除|能|会|用|敌人|对手|全场|世界|立刻|就)$",before))
                or (before.endswith("按下") and not re.match("止|下|一|半|两|几|[0-9]", after)))
    if term == "闪现":
        return bool(re.match(r"(?:至|到|进|过|躲|避|突|绕|逃|接|斩)",after) or
                    re.search(r"(?:交出?|用|开|突进|刺客|法师|英雄)$",before)
                    or (combat and re.match("后|出现|撤", after)))
    if term in {"水系","藤蔓"}:
        return bool(re.search("施法|念.{0,3}咒|催动法力",prior)
                    or re.search("法师|术士|法力|施法|术法|魔法|操控|操纵|召唤",before)
                    or re.match("法|术|咒|攻击|束缚|缠绕术",after)
                    or (term == "藤蔓" and re.match(".{0,9}(?:暴涨|疯长|蹿出|拔地而起|缠向)",after))
                    or (combat and re.match("缠|绞|困|捆|卷|封|刺|爆|锁",after)))
    return family and term in {"翻滚","闪避","抓取","二阶段","牵引"}


def _matches(text, *, exclusions=False):
    matches={}
    clauses=text.split("，")
    family=any(re.fullmatch(r"(?:游戏|科幻)?(?:技能|魔法|仙术|法术|异能)(?:展示)?",s.strip()) for s in clauses)
    for axis,(_,aliases,pattern) in catalog().items():
        hits=[]
        for n, clause in enumerate(clauses):
            s=unicodedata.normalize("NFKC",clause).casefold()
            if axis=="fx" and "风魔法" in s:
                s=re.sub(r"\s+(?=风魔法)","，",s)
            s=re.sub(r"[_-]|(?<![a-z0-9])\s+|\s+(?![a-z0-9])","",s)
            for hit in pattern.finditer(s):
                term=norm(hit.group())
                key=aliases[term]
                # “斗法时变身” shares an action. “斗法结束后变身” does not.
                if term=="变身" and (re.search(CLASH+r"(?:边|"+DURING+r")的?$",s[:hit.start()])
                                   or re.match(DURING+r"(?:对手|"+CLASH+r")",s[hit.end():])):
                    key="战中变身"
                if key=="第一人称" and NON_CAMERA.match(s[hit.end():]):
                    continue
                if axis=="style" and simile(s[:hit.start()],s[hit.end():]):
                    continue
                if term=="风魔法" and style_suffix(s[:hit.start()]):
                    continue
                if not exclusions and hit.start() and s[hit.start()-1] in "不非":
                    continue
                if not exclusions and s not in (term,"有"+term,"用"+term,"要"+term):
                    if term=="动作" and not re.search("高速|高能|硬核|武打|动作(?:戏|片|类|设计|喜剧|短片)",s):
                        continue
                    if term=="自然" and not re.search("自然(?:界|风光|景观|生态|纪录|题材|摄影|风景)",s):
                        continue
                    if term=="反转" and not re.search("剧情|喜剧|故事|结[局尾]|反转[片剧]|最后",s):
                        continue
                    if axis=="fx" and not effect_in_context(
                            term, s[:hit.start()], s[hit.end():], family, clauses[n-1] if n else ""):
                        continue
                if key not in hits:
                    hits.append(key)
        if hits:
            matches[axis]=hits
    return matches


def rows(palette,stage="all"):
    out={}
    for axis,items in palette.items():
        names,aliases,_=catalog()[axis]
        picked={}
        for term in items:
            key=aliases.get(norm(term),term)
            card=names.get(key)
            if card is None:
                picked[key]={"custom":"按本片要求或实物推导机制与可观察结果，不强套近似题材。"}
                continue
            if stage in ("scope","story","design","bases"):
                fields=("setup",)
            elif stage in ("review","edit","preflight"):
                fields=("move","after")
            elif stage=="plan":
                fields=("move","after")
            else:
                fields=("setup","move","after")
            picked[key]={k:card[k] for k in fields if k in card}
        if picked:
            out[axis]=picked
    return out


def suggest(brief, override=None, stage="all"):
    wanted,omitted=intent_parts(brief)
    chosen=_matches(wanted)
    if override is not None:
        validate(override)
        chosen.update(override)
    result=rows(chosen,stage)
    # In an open magic brief, suggest alternatives, never silently select a spell.
    if "fx" not in chosen:
        blocked=_matches(omitted,exclusions=True).get("fx",()) if omitted else ()
        xian="仙术|仙法|道法|斗法"
        if not re.search(xian+"|法术|特效|施法",omitted):
            xian+="|仙侠|玄幻"
        groups={xian:("法相","符箓","御剑"),
                "游戏特效|游戏技能|游戏大招":("格挡反击","范围技","首领转阶段"),
                "科幻特效|科技异能":("相位穿透","重力场","隐身"),
                "魔法|魔咒|法术|施法":("折叠空间","影缚术","等价交换")}
        for pattern,items in groups.items():
            if re.search(pattern,wanted):
                options=[k for k in items if k not in blocked]
                if options:
                    result.setdefault("options",{}).update(rows({"fx":options},stage)["fx"])
    return result


def effect_role(atlas,wanted,craft=()):
    """A change of form can work on its own. Keep encounters and other powers distinct."""
    effects=set(atlas.get("fx",()))-{"子弹时间","残像"}
    if not effects:
        return None
    cards=catalog()["fx"][0]
    if ("战中变身" in effects or set(craft)&{"异能","对攻"} or
            any(cards.get(k,{}).get("group")!="变身" for k in effects)):
        return "fx"
    if re.search(CLASH+DURING+r"|战中|边打边|施[法术]|(?:把|使|将|让)(?:对手|敌人|对方)|(?:时|中)(?:对手|敌人)",wanted):
        return "fx"
    return "change"


@reading()
def lookup(brief="",model="",mode="",palette=None):
    if brief.strip()=="*":
        return {**{a:list(table[0]) for a,table in catalog().items()},"models":list(models()),"modes":list(MODES)}
    result=suggest(brief,palette)
    import art_direction
    read=art_direction.for_prompt(brief,result)
    if read:
        result["art"]={"read":read}
    if model or mode:
        result["writing"]=model_card(model,mode,example=True)
    if result.get("style"):
        import stylebook
        result["existing_profiles"]=stylebook.query("、".join(result["style"])[:1500])["profiles"]
    result["note"]="这些是候选方法。只借适合本段的规则，按素材、受众和真实入口重新写，勿复用示例剧情。"
    return result


def attach(packet,wf,pr):
    stage=packet["task"]
    if stage not in STAGES:
        return
    dec=wf.get("decisions",{})
    scope,story=dec.get("scope",{}),dec.get("story",{})
    palette={**scope.get("palette",{}),**story.get("palette",{})}
    listed=dec.get("shots",{}).get("shots",{})
    key=packet.get("key")
    if key in listed:
        palette.update(listed[key].get("palette",{}))
    atlas=suggest(wf.get("brief",""),palette,stage)
    default=scope.get("video_model","")
    if stage in ("story","shots") and default:
        atlas["writing"]=model_card(default)
    if stage=="plan":
        routes={}
        for k,row in listed.items():
            model=row.get("video_model",default)
            mode=row.get("video_mode","")
            if model or mode:
                group=routes.setdefault((model,mode),dict(shots=[],guide=model_card(model,mode)))
                group["shots"].append(k)
            if "palette" in row:
                picked=rows(row["palette"],stage)
                atlas.setdefault("by_shot",{})[k]={axis:picked.get(axis,{}) for axis in row["palette"]}
        if routes:
            atlas["routes"]=list(routes.values())
    if stage in ("preflight","review") and key in listed and pr:
        job=pr.jobs[key]
        if "route" in job:
            atlas["writing"]=model_card(pr.profiles[job["route"]]["model"],job["mode"])
    if stage in ("scope","story","shots"):
        packet["instructions"] += (" 可选 palette 对象按 genre 题材、form 形式、style 媒介、fx 能力分别列名称数组。"
            "scope 或 story 顶层填，镜段差异只在对应 shots 行填。逐轴覆盖，空数组关闭。"
            "不认识的类型可直接写新名，具体变化可用 experiment。")
    if stage=="shots":
        packet["instructions"]+=" 核实可填 video_mode=text/first/last/ends/keyframes/reference/edit/extend。uses 标首帧、尾帧，定时 keyframes 可标中间帧，填 frame_times={图片ID:生成秒}。"
    if not atlas:
        return
    packet["atlas"]=atlas
    packet["instructions"]+=(" atlas 只给导演选择，核对否定、时段和局部画风。options 是互斥备选。"
                             "只把选中机制转成当前人物或物体的动作，不能抄示例或引入未指定的能力。")
    if stage=="plan":
        packet["instructions"]+=(" 按各段实传入口独立撰稿，by_shot 的同轴覆盖全片，routes 只提供写法建议。"
                                 "核对手册和真实附件，勿把整份母稿原封不动交给不同入口。")
    if atlas.get("options") or (atlas.get("fx") and effect_role(
            atlas,intent_parts(wf.get("brief","")+"\n"+story.get("剧本",""))[0],
            story.get("craft",scope.get("craft",())))=="fx"):
        packet["instructions"]+=" 法术或技能先确定规则、成立条件、施受双方、形变中段、地形结果或破解。去掉光和粒子后仍应能认出能力。"


def demos():
    import director
    pairs={}
    for key,model in models().items():
        adapter=dict(driver="agent",kind="video",model=key,mode="text",native=key!="Runway",
                     durations=[8],prompt_format="plain")
        job=dict(kind="video",route="demo",seconds=8,native=adapter["native"],handles=[0,0],
                 beats=[dict(action=7,hold=1)],prompt="【逐镜演绎】\n"+model["example"])
        data=dict(version=1,adapters={"demo":adapter},jobs={"demo":job})
        pairs[key]=director.execute("plan",plan=data)["demo"]["request"]["prompt"]
    return pairs


def gallery(path):
    page=(ROOT/"assets"/"prompt-atlas.html").read_text("utf8")
    data={key:items[0] for key,items in catalog().items()}
    compiled=demos()
    data["model"]={key:{**r,"example":compiled[key]} for key,r in models().items()}
    require(page.count("__ATLAS__")==1,"图册缺少数据位置")
    src=json.dumps(data,ensure_ascii=False).replace("<",r"\u003c")
    with Path(path).open("x",encoding="utf8") as file:
        file.write(page.replace("__ATLAS__",src))
    return str(Path(path).absolute())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief",nargs="?",default="*")
    parser.add_argument("--model",default="")
    parser.add_argument("--mode",choices=MODES)
    parser.add_argument("--demos",action="store_true")
    parser.add_argument("--gallery",type=Path,help="Create a new self-contained HTML guide")
    for axis in AXES:
        parser.add_argument("--"+axis,action="append")
    args=parser.parse_args()
    if args.gallery:
        print(gallery(args.gallery))
        return
    palette={k:vars(args)[k] for k in AXES if vars(args)[k] is not None}
    text="" if args.brief=="*" and (palette or args.model or args.mode) else args.brief
    data=demos() if args.demos else lookup(text,args.model,args.mode or "",palette)
    print(json.dumps(data,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
