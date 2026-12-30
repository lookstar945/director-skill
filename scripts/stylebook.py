"""Local style vocabulary and opt-in continuity checks. Never infer a person's identity."""
import json
import re
import unicodedata
from pathlib import Path
from roughcut import require,label

ROOT=Path(__file__).resolve().parents[1]/"assets"


def norm(s):
    return re.sub(r"[\s_·\-《》“”「」]+","",unicodedata.normalize("NFKC",s).casefold())


def index():
    def load(k):
        return json.loads((ROOT/(k+".json")).read_bytes())
    media=load("media-language")
    art=load("atelier")
    book=load("style-profiles")
    aliases={}
    bases={k:k for k in media}
    for key,v in book["entries"].items():
        require(key not in media and v["base"] in art,"画风主类或名称冲突 "+key)
        bases[key]=v["base"]
        media[key]=[v["look"],v["motion"],v["review"]]
        art[key]={f:v[f] for f in ("cast","prop","space","review")}
    for key in media:
        names=book["aliases"].get(key,[])+book["entries"].get(key,{}).get("aliases",[])
        for token in (key,*names):
            n=norm(token)
            require(n and aliases.setdefault(n,key)==key,"画风别名冲突 "+token)
    return media,art,bases,aliases


def exact(name,aliases):
    if not label(name):
        return None
    key=norm(name)
    return aliases.get(key) or aliases.get(re.sub(r"的?(?:画风|风格|风)$","",key))


def simile(before,after):
    """A comparison describes a property, not necessarily the medium of a shot."""
    return (re.search(r"(?:像|如同|宛如|犹如|仿佛|好似|恰似)[《“「]?$",before)
            and re.match(r"[》”」]?(?:一样|一般|似的|般)",after))


def query(text):
    """Match explicit mentions, treating suggested scopes as unresolved rather than a global override."""
    require(label(text) and len(text)<=1500,"请用不超过 1500 字的画风描述")
    media,art,bases,aliases=index()
    if text.strip()=="*":
        return dict(styles=list(media),bases=bases)
    words=sorted(aliases,key=len,reverse=True)
    pattern=re.compile("|".join((r"(?<![a-z0-9])" if key[0].isascii() else "")+
        re.escape(key)+(r"(?![a-z0-9])" if key[-1].isascii() else "") for key in words))
    out={}
    negatives=[]
    for clause in re.split(r"[,，。；;！!？?、\n]|改成|换成|改用|而是|但是|只要",text):
        s=norm(clause)
        key=exact(s,aliases)
        if key:
            out.setdefault(key,[]).append(clause.strip())
            continue
        neg=False
        end=0
        for hit in pattern.finditer(s):
            prefix=s[end:hit.start()]
            for op in re.finditer("不想要|不需要|不使用|不采用|不保留|不要|不用|拒绝|排除|避免|不是|别用|不做|禁止|采用|保留|需要|使用|要用",prefix):
                neg=op.group() not in ("采用","保留","需要","使用","要用")
            end=hit.end()
            if simile(prefix,s[end:]):
                continue
            k=aliases[hit.group()]
            if neg:
                if k not in negatives:
                    negatives.append(k)
            elif clause.strip() not in out.setdefault(k,[]):
                out[k].append(clause.strip())
    status="待推导" if not out else "分开取用" if len(out)>1 or set(out)&set(negatives) else "候选"
    return dict(status=status,excluded=negatives,profiles={k:dict(base=bases[k],context=v,
                look=media[k][0],motion=media[k][1],**art[k]) for k,v in out.items()},
                note="按原句核对主体、背景、材质和时段。只迁移画法。未知部分从参考推导，勿擅自混用。")


def choose(name,aliases):
    direct=exact(name,aliases)
    if direct or not label(name):
        return direct
    info=query(name)
    if info.get("status")=="候选":
        return next(iter(info["profiles"]))
    return None


def continuity(data):
    """Resolve shared visual phrases independently of job order and submission dependencies."""
    import flow
    media,_,_,aliases=index()
    book=data["treatment"]
    resolved={}
    active=set()
    def visit(name):
        if name in resolved:
            return resolved[name]
        require(name not in active,name+" 画风继承循环")
        active.add(name)
        entry=book[name]
        raw=entry.get("media")
        style=exact(raw,aliases) or raw
        own={k:flow.expand(v,data) for k,v in entry.get("locks",{}).items()}
        row=dict(media=style,locks=own)
        if "style_link" in entry:
            link=entry["style_link"]
            require(isinstance(link,dict) and set(link)<={"from","keep","shift"} and
                    label(link.get("from")) and link["from"] in book,name+" 画风来源须为已有 treatment 任务")
            parent=visit(link["from"])
            old=parent["media"]
            keep=link.get("keep",list(parent["locks"]))
            require(label(old) and isinstance(keep,list) and keep and
                    all(label(k) and k in parent["locks"] for k in keep) and len(set(keep))==len(keep),
                    name+" 缺来源画风或继承维度")
            style=style if raw is not None else old
            require(label(style),name+" 画风须为名称")
            text=data["jobs"][name]["prompt"]
            for k in keep:
                expected=parent["locks"][k]
                require(own.get(k,expected)==expected and expected in text,name+" 最终正文未继承 "+k)
                own[k]=expected
            row.update(media=style,source=link["from"],keep=keep)
            if style!=old or "shift" in link:
                shift=link.get("shift")
                require(isinstance(shift,dict) and set(shift)=={"why","cue"} and
                        label(shift["why"]) and label(shift["cue"]),name+" 转画风需给动机和切换依据")
                proof=flow.expand(shift["cue"],data)
                require(proof in text and proof not in (own[k] for k in keep),
                        name+" 画风变化需在最终稿中有独立依据")
                row["shift"]=dict(why=shift["why"],cue=proof)
        if label(row["media"]) and row["media"] in media:
            _,row["motion"],row["review"]=media[row["media"]]
        active.remove(name)
        resolved[name]=row
        return row
    for name,entry in book.items():
        if "style_link" in entry or label(entry.get("media")):
            visit(name)
    return resolved

