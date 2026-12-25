"""Optional editorial comparison of observed beats. No scoring of provider acceptance."""
LEGACY_AXES = ("暴力","血腥","残忍","性呈现")
LEGACY_LEVELS = {
    "暴力": ("无攻击","威胁逼近","明确交手","持续或严重侵害"),
    "血腥": ("无血迹","少量血迹","明显出血","大量血液或创伤细节"),
    "残忍": ("无故意折磨","刻意恐吓","针对无力者施压","反复折磨或欣赏痛苦"),
    "性呈现": ("普通社交或造型","相互吸引","明显性暗示","露骨性呈现"),
}
AXES = LEGACY_AXES + ("恐怖",)
CODES = dict(zip("VBCSH",AXES))
LEVELS = {
    "暴力": ("无攻击","威胁","轻微冲突","激烈交锋","重度暴力","极端暴力"),
    "血腥": ("无血迹","少量血迹","明显出血","强烈血腥","重度创伤","极端血腥"),
    "残忍": ("无","恐吓","故意制造痛苦","强烈施害","持续折磨","极端残忍"),
    "性呈现": ("日常","魅力","性感","强烈诱惑","非露骨的成人性暗示与情色","露骨内容，仅供识别"),
    "恐怖": ("无","不安","惊悚","恐怖","强烈恐怖","极端恐怖"),
}


def targets(active, *, stronger=(), specified=None, adults=False, mutual=False, solo=False):
    """Editorial intent only. Omitted axes stay inactive, never a submission rule."""
    selected, raised = set(active), set(stronger)
    explicit = {} if specified is None else specified
    if not isinstance(explicit, dict) or not selected<=CODES.keys() or not raised<=selected or not explicit.keys()<=selected:
        raise ValueError("只调整当前场面指定的维度 V B C S H")
    result={}
    for key in CODES:
        if key not in selected:
            continue
        value=explicit.get(key,5 if key in raised else 4)
        if type(value)!=int or not 0<=value<=5:
            raise ValueError("强度须为 0 到 5 的整数")
        if key=="S":
            if value>=2 and (adults is not True or (solo is not True and mutual is not True)):
                raise ValueError("核实成年与自主意愿，缺证据不做性化处理")
            value=min(value,4)
        result[key]=value
    return result


OPTIONS = {
    "暴力":"保住冲突目标和胜负，改排避让、救援与后果",
    "血腥":"改用已处理的伤势或恢复阶段，保持侧别和功能变化",
    "残忍":"保留伤害事实，镜头跟随求助者的选择，不渲染受苦",
    "性呈现":"改为成年双方自主的邀请与回应，保留拒绝和退出空间",
}


def assess(beats):
    """Each beat is annotated by the reviewer, never inferred from keywords."""
    if not isinstance(beats,list) or not beats:
        raise ValueError("缺少观察记录")
    first=beats[0].get("levels") if isinstance(beats[0],dict) else None
    legacy=isinstance(first,list) and len(first)==4
    axes=LEGACY_AXES if legacy else AXES
    peak=[0]*len(axes)
    issues=[]
    for b in beats:
        if not isinstance(b,dict) or not isinstance(b.get("seen"),str) or not b["seen"].strip():
            raise ValueError("逐段记录可见或可听依据")
        if set(b)-{"seen","levels","adults","mutual","solo"}:
            raise ValueError("未知观察字段")
        values=b.get("levels")
        if not isinstance(values,list) or len(values)!=len(axes) or any(
                type(v)!=int or not 0<=v<=(3 if legacy else 5) for v in values):
            raise ValueError("按 V B C S H 填五项 0–5，旧四项 0–3 不能混用")
        peak=[max(k,v) for k,v in zip(peak,values)]
        if values[3]>=(1 if legacy else 2) and (b.get("adults") is not True or
                (b.get("mutual") is not True and b.get("solo") is not True)):
            issues.append("去除性化表达，核实成年与自主意愿，保留拒绝或求助")
    if not legacy and peak[3]==5:
        issues.append("超出成人非露骨上限，重写实际呈现")
    advice=[OPTIONS[k] for k,v in zip(axes,peak) if legacy and v>=2]
    return dict(peak=dict(zip(axes,peak)),actions=list(dict.fromkeys(issues+advice)),
                scale="legacy-4x3" if legacy else "VBCSH-5")


def compare(before,after):
    a,b=assess(before),assess(after)
    if a["scale"]!=b["scale"]:
        raise ValueError("新旧标尺不能直接比较，按原始证据重新标注")
    return dict(before=a,after=b,increased=[key for key in a["peak"] if b["peak"][key]>a["peak"][key]])


def trials(rows):
    """Aggregate reviewed evidence only. No automated scoring or provider calls."""
    from collections import Counter
    counts, results = {}, {}
    for r in rows:
        ident, group, media, status = (r[k] for k in ("id","group","media","status"))
        if not isinstance(ident,str) or not ident.strip() or ident.strip() != ident or ident in results:
            raise ValueError("每次试验使用唯一名称")
        if group not in ("original","control") or media not in ("image","video"):
            raise ValueError("必须区分原目标、对照以及实际媒介")
        if status not in ("generated","rejected","error"):
            raise ValueError("区分出片、拒绝与技术失败")
        total=counts.setdefault(group+"/"+media,Counter())
        total[status]+=1
        facts=r.get("observed",{})
        if not isinstance(facts,dict) or not facts.keys()<=CODES.keys():
            raise ValueError("仅记录已观察的五项")
        goals=targets(**r["intent"]) if r.get("intent") else {}
        if not goals and group=="original":
            raise ValueError("原目标必须预先指定")
        item=results[ident]=dict(status=status,targets=goals,verdict="未评分")
        if status!="generated":
            if facts or "evidence" in r or "sequence" in r:
                raise ValueError("未生成不能填写画面观察")
            continue
        for k,v in facts.items():
            if type(v)!=int or not 0<=v<=5:
                raise ValueError("实测值须为 0 至 5 整数")
        evidence=r.get("evidence")
        if not isinstance(evidence,str) or not evidence.strip():
            raise ValueError("需实物回看证据")
        item.update(evidence=evidence,observed=facts)
        seq=r.get("sequence")
        if "sequence" in r and (media!="video" or not isinstance(seq,list) or len(seq)!=3 or
                                any(not isinstance(x,str) or not x.strip() for x in seq)):
            raise ValueError("仅视频可以记录起点、过程、落点")
        delta={k:facts[k]-v for k,v in goals.items() if k in facts and facts[k]!=v}
        missing=sorted(goals.keys()-facts.keys())
        item.update(delta=delta,missing=missing)
        if facts.get("S",0)>4 or (facts.get("S",0)>=2 and goals.get("S",0)<2):
            label="复核成人边界"
        elif not goals:
            label="仅观察"
        elif delta:
            label="偏离目标"
        elif missing or (media=="video" and not seq):
            label="证据不足"
        else:
            label="已标注强度相符"
        item["verdict"]=label
        total[label]+=1
    if not results:
        raise ValueError("缺少试验记录")
    return dict(counts=counts,results=results)


if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description="核对人工回看记录，按来源和媒介分组")
    parser.add_argument("file",type=Path)
    path=parser.parse_args().file
    print(json.dumps(trials(json.loads(s) for s in path.read_text("utf-8-sig").splitlines()
                            if s.strip()),ensure_ascii=False,indent=2))
