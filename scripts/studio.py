"""Generate a local read-only snapshot. No server, account access or uploads."""
import argparse, json
from html import escape
from pathlib import Path
import inspection,impact
from roughcut import require

def h(x):
    return escape(str(x),quote=True)

def snapshot(doc):
    return describe(doc,*impact.compiled(doc,include_data=True))


def focus(data):
    """Describe actual work, not progress or permission to submit."""
    jobs=data["jobs"].values()
    make=any("file" not in j for j in jobs)
    edit=bool(data.get("edit"))
    path=("制作与剪接" if edit else "素材与制作") if make else ("已有素材剪接" if edit else "已有素材复核")
    sm=data.get("shotmap",{})
    layouts=sm.get("layouts",{})
    extras=[]
    checks=[
        ("剧本映射","direction" in data),("原句锁定",bool(data.get("locks"))),
        ("风格","treatment" in data),("视效","vfx" in data),
        ("短叙事","shortform" in data),("还原与交接","flow" in data),
        ("群戏", "impacts" in sm or any("ensemble" in s for s in sm.get("shots",[]))),
        ("人物与道具","entity_states" in sm),("场景变化","scene_states" in sm),
        ("尺度","dimensions" in data or "scale" in sm or "scale_links" in sm),
        ("机位","previs" in data),("光影与听点",any("environment" in x for x in layouts.values())),
        ("攻防","combat" in data),("变形","transforms" in data),
        ("实听",data.get("inspection",{}).get("require_heard")),
        ("版本对照","conform" in data.get("inspection",{}))]
    extras.extend(name for name,on in checks if on)
    return dict(path=path,focus=extras)


def describe(doc,data,graph,order):
    plan=doc.get("plan",doc)
    jobs=data["jobs"]
    rec=doc.get("records",{})
    review=dict(data["_inspection"]) if "inspection" in data else inspection.audit(data)
    if "inspection" in data:
        review["disposition"]=inspection.disposition(data,review)
    if "shortform" in data:
        import shortform
        review["shortform"]=shortform.report(data)
    if "previs" in data:
        review["previs"]=data["_previs"]
    if "dimensions" in data:
        review["dimensions"]=data["_sizes"]
    if "flow" in data:
        import flow
        review["flow"]=flow.trace(data,doc)
    if "combat" in data:
        import combat
        review["combat"]=combat.checkpoints(data,review["flow"])
    return dict(revision=doc.get("revision"),workflow=focus(data),jobs=[
        dict(id=k,kind=jobs[k]["kind"],state=rec.get(k,{}).get("phase","planned"),
             seconds=jobs[k].get("seconds"),needs=sorted(graph[k]))
        for k in order],shots=len(plan.get("shotmap",{}).get("shots",[])),review=review)

def player(root,record):
    if not root or not record.get("path"):
        return ""
    p=(root/record["path"]).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        return "<small>文件待核</small>"
    url=h(p.as_uri())
    ext=p.suffix.lower()
    if ext in (".png",".jpg",".webp",".jpeg"):
        return f'<a href="{url}"><img loading="lazy" src="{url}" alt="图像参考"></a>'
    tag="video" if ext in (".mp4",".webm",".mov") else "audio" if ext in (".wav",".mp3",".m4a") else None
    return f'<{tag} controls preload="none" src="{url}"></{tag}>' if tag else ""

def board(doc,root=None,budget=None):
    data,graph,order=impact.compiled(doc,include_data=True)
    info=describe(doc,data,graph,order)
    p=doc.get("plan",doc)
    jobs=data["jobs"]
    issues=info['review']['open']
    import shotmap
    shots=shotmap.resolve(p)["shots"] if "shotmap" in p else []
    clips=p.get("edit",{}).get("clips",[])
    bits=[Path(__file__).with_suffix(".html").read_text(encoding="utf-8")]
    add=bits.append
    def title(key,name):
        add(f'<h2 id="{key}">{name}</h2>')
    add('<header><b>CINE / 制片工作台</b><small>只读快照　版本 '+h(info["revision"] or "草稿")+'</small></header>')
    add('<h1>'+h(p.get('brief','未命名')[:88])+'</h1>')
    work=info["workflow"]
    add("<p>"+h("　·　".join([work["path"],*work["focus"]]))+"</p>")
    labels=dict(shoot="阻止新提交和终验",finish="阻止终验",missing_uses="终验缺取舍",
                major="优先复看",minor="局部建议",note="观察")
    for key,ids in info["review"].get("disposition",{}).items():
        add('<p><b>'+labels[key]+'</b>　'+h("、".join(ids))+'</p>')
    add('<div class="stats">')
    for name,n in [("媒体任务",len(jobs)),("已验收",sum(j["state"]=="approved" for j in info["jobs"])),("已登记镜头",len(shots)),("待处理",len(issues))]:
        add(f'<div><strong>{n}</strong>{name}</div>')
    narrative=any(p.get(k) for k in ("script","look","design","dimensions","shortform","combat","previs","flow"))
    tabs=[("story","原稿",narrative),("shots","连戏",shots),("jobs","素材与提示词",True),
          ("edit","剪辑",clips),("review","审片",True)]
    add('</div><nav>'+''.join(f'<a href="#{k}">{s}</a>' for k,s,on in tabs if on)+'</nav>')
    if budget:
        import sequence
        r=sequence.plan(budget)
        add(f'<p>离线估算　{len(r["jobs"])} 条　合计 {h(r["cost"])}　风险计数 {r["risk"]}　未查询余额</p>')
    if narrative:
        title("story","剧本与设定")
    if "shortform" in info["review"]:
        arc=info["review"]["shortform"]
        mode={"film":"独立短片","episode":"短剧单集","finale":"终集"}[arc["mode"]]
        add("<article><b>"+mode+"　"+h(arc["question"])+"</b><p>本篇兑现　"+h(arc["answer"])+"</p></article>")
        for r in arc["path"]:
            timestamp="待排剪" if not r["at"] else "–".join(f"{t:g}" for t in r["at"])+" 秒"
            add("<article><b>"+h(timestamp)+"　"+h(" · ".join(r["roles"]))+"　"+h(r["id"])+"</b>")
            add("<p>"+h(r["cue"] or "复看原片")+"　→　"+h(r["gain"])+"</p>")
            if r["turn"]:
                add("<p>重读　"+h(" → ".join(r["turn"]))+"</p>")
            if r["review"]:
                add("<p>距上个登记点有 "+h(r["gap"])+" 秒，复看其中的表演或信息。</p>")
            add("</article>")
        if arc["outgoing"]:
            add("<article>下集承接　"+h(arc["outgoing"]["question"])+"</article>")
    if len(p.get("brief",""))>88:
        add('<article>'+h(p["brief"])+'</article>')
    for key in ("script","look","design"):
        if p.get(key):
            add('<article>'+h(p[key])+'</article>')
    if "dimensions" in p:
        for name,row in info["review"]["dimensions"].items():
            add('<article><b>'+h(name)+'</b>　'+h(row["text"])+'　前者 / 后者 '+h(round(row["ratio"],4))+'　后者减前者 '+h(row["gap"])+h(p["dimensions"]["unit"])+'</article>')
    for scene in info["review"].get("previs",[]):
        add('<article><b>'+h(scene["title"])+'</b>　机位预演 · '+h(scene["samples"])+' 次采样</article>')
        for r in scene.get("survey",[]):
            add("<p>"+h(r["point"])+(" · 推算 " if r["estimate"] else " · 复核 ")+
                h([round(x,3) for x in r["xyz"]])+" m　视角数 "+h(r["views"])+"</p>")
        for row in scene["comparisons"]:
            add('<p>'+h(row["shot"])+'　'+h(row["a"])+' / '+h(row["b"])+'　实际长度比 '+
                h(round(row["world"],3))+'　画面比 '+h(round(row["low"],3))+' – '+h(round(row["high"],3))+'</p>')
    for check in info["review"].get("combat",[]):
        add("<article><b>"+h(check["id"])+"</b>　"+h(check["by"])+" → "+h(check["to"])+
            "　落点 "+h(check["receiver"])+"<p>待看片　"+h(check["question"])+"？</p></article>")
    for goal,x in info["review"].get("flow",{}).items():
        add('<article><b>'+h(goal)+'</b>　'+h(x["job"])+' · '+h(x["film"])+'</article>')
        add('<p>保留　'+h(x["keep"])+'　可变　'+h(x["change"])+'</p>')
        if "cue" in x:
            add('<p>提交正文　'+h(x["cue"])+'</p>')
        if "at" in x:
            if x["basis"]==["mark"]:
                add('<small>仅定位到剪辑标记，需看片确认动作。可另绑镜号、表演拍或源区间。</small>')
            if "reference_src" in x:
                add('<p>参考片　'+h(x["reference_src"])+' 秒</p>')
            add('<p>'+h(x["track"])+'　源 '+h(x["src"])+' → '+h(x["clip"])+'　成片 '+h(x["at"])+' 秒</p>')
    if shots:
        title("shots","分镜与连戏")
    for s in shots:
        use=p.get("inspection",{}).get("uses",{}).get(s["id"],{})
        add(f'<article><b>{h(s["id"])}　{h(s["scene"])} / {h(s["lane"])}</b>　{h(s["job"])} · {h(s["seconds"])} s<p>{h(s["start"])}　→　{h(s["end"])}</p>{h(s.get("before",{}))} → {h(s.get("after",{}))}　{h(use.get("reason","未登记取舍"))}</article>')
    title("jobs","素材与提交正文")
    add('<input id="query" placeholder="搜索镜号、素材、状态或提示词" aria-label="筛选任务"><section>')
    names=dict(video="视频",voice="声音",music="音乐",image="图像",approved="已验收",planned="计划",ready="待复核")
    for row in info["jobs"]:
        k=row["id"]
        j=jobs[k]
        state=row["state"]
        add(f'<article class="job"><b>{h(k)} · {h(names.get(j["kind"],j["kind"]))}</b>　{h(names.get(state,state))}<p>{h(j.get("subject",j.get("route","已有素材")))}　{h(str(j["seconds"])+" s" if "seconds" in j else "")}</p>')
        add(player(root,doc.get("records",{}).get(k,{})))
        if row["needs"]:
            add('<small>依赖　'+h(' / '.join(row["needs"]))+'</small>')
        if "prompt" in j:
            add('<details><summary>查看正文</summary>'+h(j["prompt"])+'</details>')
        add('</article>')
    add('</section>')
    if clips:
        title("edit","采用区间")
    for c in clips:
        add(f'<article>{h(c["id"])}　{h(c["asset"])}　{h(c["src"])} s　{h(c.get("events",[]))}</article>')
    title("review","问题与复核")
    for r in p.get("inspection",{}).get("issues",[]):
        add('<article>'+h(' · '.join(str(r.get(k,"")) for k in ("id","level","shot","at","cause","evidence","fix","version","closed")))+'</article>')
    if shots and not p.get("inspection",{}).get("require_uses") and info["review"]["unaccounted"]:
        add('<small>可选取舍记录　'+h(info["review"]["unaccounted"])+'</small>')
    add('<small>此页仅汇总工程记录，实片验收以当前版本为准。改稿后重新导出。</small></main>')
    return ''.join(bits)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--media",action="store_true")
    p.add_argument("--budget",type=Path)
    a=p.parse_args()
    text=board(impact.load(a.input),a.input.resolve().parent if a.media else None,
               impact.load(a.budget) if a.budget else None)
    with a.out.open("x",encoding="utf-8") as f:
        f.write(text)
