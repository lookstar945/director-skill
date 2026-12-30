"""Small stage-specific production design excerpts, never injected into provider prompts."""
from pathlib import Path
import re
from prompt_atlas import SEGMENT, intent_parts, effect_role

ROOT=Path(__file__).resolve().parents[1]/"references"
GUIDE="production-design"
STEPS={
    "story":"从情境挑一个能让观众先察觉变化的物件或空间。已有剧本和事实优先。",
    "design":"让画风、光色、构图共同说清一个具体画面。assets 的 design 写本片可复画的形状、用法与材料。无素材也把识别点落在画内。",
    "bases":"根据设计分别起稿。把本图要认出的轮廓、材质关系和可见状态写入图片正文。检查是否给后续动作留了位置。",
    "shots":"把造型带进动作。action 写物体如何变，camera 写机位能看见哪里，continuity 留下一镜会用的具体状态。按实物已验用途选参考。",
    "plan":"逐镜核对实传附件，把本镜还缺的形状、明暗或受力变化直接写入最终正文。不要把设计说明整段贴入。",
    "preflight":"只读最终交给模型的内容和实传图，查本镜的第一眼、关键变化与落点。核对画风、身份和受光是否仍可辨。",
    "review":"对照本项设计和实物。沿用 note 和适用的 observed 等字段，写清位置、所见以及必要的局部改法。看不清的用途不作通过依据。",
    "edit":"在切点两边比较轮廓、方向、亮暗和接触结果，护住观众第一次读清它的时刻。"
}
TOPICS={"character":"选角和衣装","prop":"器物与生物","scene":"空间和陈设","fx":"法术与异象的造型"}
TERMS={
    "character":r"角色|人物|人像|肖像|定妆|服装|衣装|造型师|男主|女主|主角|群像|少年|少女|老人|母亲|父亲|女孩|男孩|法师|剑客|舞者|演员|裁缝|领航员|武士|女匠|工匠|摊主|中年|青年|女人|男人|女子|男子|小孩|发髻|衣领|(?:^|[，。 ])(?:他|她)(?:的|在|把|用|从|转)|character|portrait|costume",
    "prop":r"道具|武器|装备|器物|机甲|生物|怪物|机器|器械|产品|商品|交通工具|飞船|手套|剪刀|巨兽|坐骑|creature|prop design",
    "scene":r"空间|场景|建筑|布景|房间|卧室|车站|废墟|森林|城堡|医院|工厂|街道|市集|山谷|山崩|山壁|深谷|室内|环境|街景|空镜|城市|走廊|巷子|长廊|interior|landscape",
    "change":r"变身",
    "fx":r"法术|施法|游戏技能|战斗技能|技能(?:展示|演示|释放)|异能|魔法|幻术|神通|仙术|异象|特效|vfx"
}
NO_PEOPLE=re.compile(r"无人(?:物|出镜|入镜|像|的|空镜|[，。 ]|$)|无角色|不出现人|纯静物|空无一人|no people",re.I)


def excerpt(name,heading,limit=None):
    """Read exactly one heading. A renamed optional heading cannot block a project."""
    text=(ROOT/(name+".md")).read_text("utf-8-sig")
    _,sep,tail=text.partition("\n## "+heading+"\n")
    if not sep:
        return ""
    part=re.split(r"\n##\s+",tail,maxsplit=1)[0].strip()
    if limit:
        part="\n".join(s for s in part.split("\n\n") if s and not s.startswith("#"))
        part="\n".join(part.splitlines()[:limit])
    return part


def topics(text,roles=(),atlas=None,craft=()):
    wanted,_=intent_parts(text)
    selected={t for t,p in TERMS.items() if re.search(p,wanted,re.I)}
    if NO_PEOPLE.search(text) and not any(
            not NO_PEOPLE.search(part) and re.search(TERMS["character"],intent_parts(part)[0],re.I)
            for part in re.split(SEGMENT,text)):
        selected.discard("character")
    effect=effect_role(atlas or {},wanted,craft)
    if effect:
        if effect=="change":
            selected.discard("fx")
        selected.add(effect)
    return selected.union(roles)


def guidance(step,subjects,faithful=False):
    sections=[]
    if faithful:
        sections.append("按事实设计")
    if step in ("story","design","prompt") and not faithful:
        sections.append("定下这部片的样子")
    if step in ("design","bases","prompt"):
        if not faithful and not subjects and step=="design":
            sections.append("同一场面的取舍")
        sections.extend(title for key,title in TOPICS.items() if key in subjects and
                        (not faithful or key=="fx"))
        sections.append("光色和材料")
    if step=="bases":
        sections.append("从设计到单张图")
    if step in ("shots","plan","prompt"):
        sections.append("从分镜到生成词")
    if step in ("preflight","review","edit"):
        sections.append("核对与返修")
    selected={title:excerpt(GUIDE,title) for title in sections}
    if step=="prompt" and "change" in subjects and "fx" not in subjects and not faithful:
        selected["单独变身"]=excerpt("action-sequence","单独变身")
    if step=="design" and not faithful:
        selected["art-direction"]=excerpt("art-direction","从剧本到可见的选择",1)
        if "character" in subjects:
            selected["character-look"]=excerpt("character-look","先让人能被认出来",2)
            selected["atelier"]=excerpt("atelier","让衣服在两个动作里都成立",1)
        elif subjects.intersection({"scene","prop"}):
            selected["atelier"]=excerpt("atelier","用道具和建筑安排一场戏",2)
    if step=="shots" and "character" in subjects:
        selected["character-look"]=excerpt("character-look","跨镜认人",1)
    return {k:v for k,v in selected.items() if v}


def for_prompt(brief,atlas):
    selected=topics(brief,atlas=atlas)
    wanted,_=intent_parts(brief)
    if not selected and not atlas.get("style") and not re.search("美术|画风|构图|光影|光色|镜头设计|场面设计",wanted):
        return {}
    return guidance("prompt",selected,faithful=bool(re.search("实拍复原|实录|照拍|真实记录|纪实|按原图|忠实还原",wanted)))


# Deliberately narrow. Only flag strings entirely made of quality labels, never reject a job.
LABELS=re.compile(r"电影级别|电影级|电影感|电影质感|顶级|大气|完美|时尚|绝美|精致|华丽|震撼|梦幻|唯美|惊艳|高级感?|细腻|超清|高清|细节丰富|细节拉满|有质感|美丽|帅气|漂亮|独特|神秘|酷炫|炫酷|大制作|大片感?|电影|专业|很有|极具|极致|氛围感?|有层次|丰富|漂亮|好看|[48]k|cinematic|masterpiece|best quality|ultra detailed|画风|构图|光影|光色|灯光|画面|质感|造型|特效|风格|角色|人物|的|[\s，。、！+,.!/-]",re.I)
FIX={"画风":"落到画内的材质或笔触，写出同样的亮部怎么画。",
     "光色":"写光从哪里来，照到哪个面，暗处还读得到什么。",
     "构图":"指定主体与一个参照物的相对位置，留出动作去向。",
     "character":"选一处换角度还能认人的头肩、体态或衣装结构。",
     "prop":"画出手从哪里握、哪里会动，以及常被碰到的表面。",
     "scene":"落到一条可以走的路线，谁挡住谁，哪里能定位。"}

def weak_design(design):
    fields={k:(design.get(k),k) for k in ("画风","光色","构图")}
    fields.update({"assets."+k+".design":(row.get("design"),row.get("role"))
                   for k,row in design.get("assets",{}).items()})
    return {name:FIX[kind] for name,(s,kind) in fields.items()
            if kind in FIX and isinstance(s,str) and s.strip() and not LABELS.sub("",s)}


def selected_uses(rows,records):
    """Return only the specific approved use the shot actually requested."""
    out={}
    for target,row in rows.items():
        for ref,names in row.get("uses",{}).items():
            rec=records.get(ref,{})
            if rec.get("phase")!="approved":
                continue
            table = rec.get("usable_for")
            if table is None:
                old = row.get("recheck", {}).get(ref, {})
                if not rec.get("sha256") or old.get("sha256") != rec["sha256"]:
                    continue
                table = old.get("usable_for") or {}
            found={name:table[name] for name in names if name in table}
            if found:
                out.setdefault(target,{})[ref]=found
    return out


def attach(packet,wf,db,factual=False,kind=None):
    step=packet["task"]
    if step not in STEPS or (step=="review" and kind not in ("image","video")):
        return
    dec=wf["decisions"]
    design=dec.get("design",{})
    assets=design.get("assets",{})
    cuts=dec.get("shots",{})
    frames=cuts.get("frames",{})
    shots=cuts.get("shots",{})
    key=packet.get("key")
    story=dec.get("story",{})
    subjects={row["role"] for row in [*wf.get("required",{}).values(),*assets.values()] if "role" in row}
    if story.get("context",{}).get("people"):
        subjects.add("character")
    brief=wf.get("brief","")+"\n"+story.get("剧本","")
    faithful=factual or wf.get("adaptation")=="faithful"
    atlas=packet.get("atlas",{})
    selected=topics(brief,subjects,atlas,story.get("craft",dec.get("scope",{}).get("craft",())))
    art={"read":guidance(step,selected,faithful)}
    if step in ("bases","shots","plan","preflight","review"):
        tips=weak_design(design)
        if step in ("review","preflight"):
            tips={k:v for k,v in tips.items() if not k.startswith("assets.") or k==f"assets.{key}.design"}
        if tips:
            art["revise"]=tips
    if step=="plan":
        rows={**frames,**shots}
    elif step in ("review","preflight"):
        rows={key:assets.get(key) or frames.get(key) or shots.get(key) or {}}
    else:
        rows={}
    uses=selected_uses(rows,db.get("records",{}))
    if uses:
        art["approved_uses"]=uses
    packet["art"]=art
    packet["instructions"]+=" "+STEPS[step]+" art.read 只取本镜所需做法，替换例子里的角色和情境。"
    if "revise" in art:
        packet["instructions"]+=" art.revise 标记了只剩泛词的描述。核对实物和锁定项后补画内依据，已由实图解决的可略。"
    if uses:
        packet["instructions"]+=" art.approved_uses 仅供核对各镜已经验过的参考用途，不扩大权限。"
    if faithful:
        packet["instructions"]+=" 只设计获准创作的部分，已有事实、实物与造型按原样保留。"
