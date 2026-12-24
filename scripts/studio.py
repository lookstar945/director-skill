"""Generate a local read-only snapshot. No server, account access or uploads."""
import argparse, json
from html import escape
from pathlib import Path
import inspection,impact
from roughcut import require

def h(x):
    return escape(str(x),quote=True)

def snapshot(doc):
    plan=doc.get("plan",doc)
    data,graph,order=impact.compiled(doc,include_data=True)
    jobs=data["jobs"]
    rec=doc.get("records",{})
    review=inspection.audit(data)
    if "shortform" in data:
        import shortform
        review["shortform"]=shortform.report(data)
    if "previs" in data:
        review["previs"]=data["_previs"]
    if "dimensions" in data:
        import dimensions
        review["dimensions"]=dimensions.calculate(data["dimensions"])
    if "flow" in data:
        import flow
        review["flow"]=flow.trace(data,doc)
    if "combat" in data:
        import combat
        review["combat"]=combat.checkpoints(data,review["flow"])
    return dict(revision=doc.get("revision"),jobs=[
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
    info=snapshot(doc)
    p=doc.get("plan",doc)
    jobs=impact.compiled(doc)[0]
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
    add('<div class="stats">')
    for name,n in [("媒体任务",len(jobs)),("已验收",sum(j["state"]=="approved" for j in info["jobs"])),("已登记镜头",len(shots)),("待处理",len(issues))]:
        add(f'<div><strong>{n}</strong>{name}</div>')
    add('</div><nav><a href="#story">原稿</a><a href="#shots">连戏</a><a href="#jobs">素材与提示词</a><a href="#edit">剪辑</a><a href="#review">审片</a></nav>')
    if budget:
        import sequence
        r=sequence.plan(budget)
        add(f'<p>离线估算　{len(r["jobs"])} 条　合计 {h(r["cost"])}　风险计数 {r["risk"]}　未查询余额</p>')
    title("story","01　剧本与设定")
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
    for key in ("brief","script","look","design"):
        if p.get(key):
            add('<article>'+h(p[key])+'</article>')
    if "dimensions" in p:
        import dimensions
        for name,row in dimensions.calculate(p["dimensions"]).items():
            add('<article><b>'+h(name)+'</b>　'+h(row["text"])+'　前者 / 后者 '+h(round(row["ratio"],4))+'　后者减前者 '+h(row["gap"])+h(p["dimensions"]["unit"])+'</article>')
    for scene in info["review"].get("previs",[]):
        add('<article><b>'+h(scene["title"])+'</b>　机位预演 · '+h(scene["samples"])+' 次采样</article>')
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
    title("shots","02　分镜与连戏")
    if not shots:
        add('<small>未使用逐镜登记，见下方任务正文。</small>')
    for s in shots:
        use=p.get("inspection",{}).get("uses",{}).get(s["id"],{})
        add(f'<article><b>{h(s["id"])}　{h(s["scene"])} / {h(s["lane"])}</b>　{h(s["job"])} · {h(s["seconds"])} s<p>{h(s["start"])}　→　{h(s["end"])}</p>{h(s.get("before",{}))} → {h(s.get("after",{}))}　{h(use.get("reason","未登记取舍"))}</article>')
    title("jobs","03　素材与提交正文")
    add('<input id="query" placeholder="搜索镜号、素材、状态或提示词" aria-label="筛选任务"><section>')
    names=dict(video="视频",voice="声音",music="音乐",image="图像",approved="已验收",planned="计划",ready="待复核")
    for row in info["jobs"]:
        k=row["id"]
        j=jobs[k][0]
        state=row["state"]
        add(f'<article class="job"><b>{h(k)} · {h(names.get(j["kind"],j["kind"]))}</b>　{h(names.get(state,state))}<p>{h(j.get("subject",j.get("route","已有素材")))}　{h(str(j["seconds"])+" s" if "seconds" in j else "")}</p>')
        add(player(root,doc.get("records",{}).get(k,{})))
        if row["needs"]:
            add('<small>依赖　'+h(' / '.join(row["needs"]))+'</small>')
        if "prompt" in j:
            add('<details><summary>查看正文</summary>'+h(j["prompt"])+'</details>')
        add('</article>')
    add('</section>')
    title("edit","04　采用区间")
    for c in clips:
        add(f'<article>{h(c["id"])}　{h(c["asset"])}　{h(c["src"])} s　{h(c.get("events",[]))}</article>')
    if not clips:
        add('<small>尚未登记剪辑单</small>')
    title("review","05　问题与复核")
    for r in p.get("inspection",{}).get("issues",[]):
        add('<article>'+h(' · '.join(str(r.get(k,"")) for k in ("id","level","shot","at","cause","evidence","fix","version","closed")))+'</article>')
    add('<small>未登记取舍　'+h(info["review"]["unaccounted"])+'　零问题记录不等于影片通过。改稿后重新导出。</small></main>')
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
