"""Offline shot studies, role-specific direction and opt-in local review search.

The lab never places orders, reads credentials or rates unseen video.
"""
import argparse
import re
from datetime import date
import json
from pathlib import Path
from urllib.parse import urlsplit
from roughcut import label, require

SOURCE = Path(__file__).resolve().parents[1] / "assets" / "creative-lab.json"
FIELDS = {
    "story": ("challenge",), "design": ("asset",), "bases": ("asset",),
    "shots": ("move", "judge"), "plan": ("move",), "preflight": ("judge",),
    "review": ("judge", "fix"), "edit": ("judge", "fix"),
}


def library():
    return json.loads(SOURCE.read_text(encoding="utf8"))


def check_selection(result, step):
    if "craft" in result:
        a = result["craft"]
        available = library()
        require(isinstance(a, list) and all(label(k) and k in available for k in a)
                and len(set(a)) == len(a), "craft 只选不重复的专项名称")
    if "experiment" in result:
        card = result["experiment"]
        require(isinstance(card, dict) and (card or step == "story")
                and set(card) <= {"challenge", "asset", "move", "judge", "fix"}
                and (not card or {"move", "judge"} <= set(card))
                and all(label(v) for v in card.values()),
                "自拟拍法 experiment 用 move、judge，可加 challenge、asset、fix。story 用 {} 取消。")
    if step == "scope" and "observations" in result:
        rows = result["observations"]
        require(isinstance(rows, list), "observations 应为资料摘要列表")
        for row in rows:
            require(isinstance(row, dict) and set(row) == {"kind","source","seen","lesson"}
                    and all(label(v) for v in row.values()), "资料需类别、出处、查阅日和短评")
            require(row["kind"] in ("官方","作者说明","已观片","本机复盘"), "资料类别不明")
            require(date.fromisoformat(row["seen"]) <= date.today(), "查阅日在未来")
            if row["kind"] != "本机复盘":
                u = urlsplit(row["source"])
                require(u.scheme in ("http","https") and u.hostname and not u.username
                        and not u.password, "使用不含凭据的公开原文链接")
    if step == "story" and "pitch" in result:
        p = result["pitch"]
        require(isinstance(p, dict) and set(p) == {"alternate","moment","why"}
                and all(label(v) for v in p.values()), "pitch 需 alternate、moment 和 why")
        require(p["alternate"].strip() != p["moment"].strip() and p["moment"] in result["剧本"],
                "选定画面必须落入剧本，备选不可重复")


def direction(wf, task, story, action=False, flow=False):
    if wf.get("prompt_version") != 2 or wf.get("until") != "film":
        return {}
    if task not in FIELDS:
        return {}
    scope = wf["decisions"].get("scope", {})
    selected = story.get("craft", scope.get("craft", []))
    out = {}
    if selected:
        data = library()
        out["techniques"] = {k: {field: data[k][field] for field in FIELDS[task]} for k in selected}
    # A one-off technique travels with this film, never into the shared library.
    card = story.get("experiment", scope.get("experiment", {}))
    if card:
        # An optional question or prop must not displace the chosen visual action.
        fields = FIELDS[task]
        if task in ("story", "design", "bases"):
            fields = ("move", *fields)
        out["experiment"] = {field:card[field] for field in fields if field in card}
    if task == "story" and wf.get("adaptation") == "creative":
        out["explore"] = "创意开放时试换动因或视点。事实片只换展示顺序、对照或视点，保留证据的条件和出处。指定拍法直接落实。"
    if task in ("story","design","shots") and scope.get("observations"):
        out["sources"] = scope["observations"]
    if story.get("pitch") and task != "story":
        out["moment"] = story["pitch"]["moment"]
    if task == "shots" and (action or flow or selected or card or out.get("moment")):
        out["handoff"] = ("本镜看得见的结果写进 action，勿只留在承接栏。已有 story_beats 用 screen.proof。"
                          "否则，漏掉位置或先后就会看错时，在该行按序摘出 action 原句，如 landmarks=[{\"shot\":1,\"cue\":\"釉只裂到肩头\"}]。"
                          "只标能原样入词的短句，需翻译时不标。若前后角色容易互换，可在该项用 between 列出紧邻动作前后出现的两个称呼，动词可改。")
    return out


_EXCLUDE = re.compile(
    r"(?i)(?:(?:不要|不得|严禁|禁止|切勿|避免|不许|不准)(?:让|拍到|拍出|出现|显示|展示|呈现|表现|描绘)?|"
    r"(?:不再?|未曾?|没有|没)(?:出现|显示|展示|发生|拍到|呈现|画出|演出)|"
    r"删去|删掉|去掉|取消|(?:负面提示词?|负面词|negative prompt)\s*[:：]|"
    r"(?:do not|never)\s+(?:show|depict)\b)\s*$")
_BOUNDARY = re.compile(r"[，,。.!！?？;；\n]")


def excluded(lead,tail):
    if re.search(r"(?:不是|并非|不能|别让)(?:不|没有)(?:出现|发生)$",lead):
        return False
    # An unrealized action can contain the full verbatim landmark.
    # Don't interpret a negative inside the pinned text or a double negative.
    if re.search(r"(?:没有|未曾|没能|未能|并未|从未|没法|险些|差(?:一)?点(?:儿)?(?:就)?)$",lead):
        return not re.search(r"(?:不是|并非|不能说|并不代表)(?:没有|未曾|没能|未能|没法|从未)$",lead)
    if re.search(r"(?:不要|不能|别)(?:删去|去掉|删掉|取消|漏掉|错过)",lead):
        return False
    if re.search(r"(?:不要|避免|不能|禁止|别)(?:(?:把.{1,24})?拍成|出现|让(?:人|观众)(?:误)?以为)$",lead):
        return True
    if re.search(r"(?:开拍|开镜|镜头开始|本镜开始)前(?:就)?(?:已经|已)?$",lead) or re.match(
            r"(?:的(?:动作|画面|镜头|部分))?(?:留到|挪到|移到|留给|放在)下一镜",tail):
        return True
    if re.search(r"(?:别|不要)等到$",lead) and re.match(r"才(?:停|切|结束)",tail):
        return True
    if lead.endswith(("像是","看似","仿佛")) and re.match(r"[，,](?:实际|其实)只",tail):
        return True
    if _EXCLUDE.search(lead):
        return True
    if re.match(r"的(?:动作|反应|画面|镜头|情节|部分|片段|过程)",tail) and re.search(
            r"(?:删去|删掉|去掉|取消).{1,16}$",lead):
        return True
    if re.search(r"(?:不要|禁止|不得|不许|不准)让[^，。]{1,12}$",lead) and not re.search(
            r"错过|漏掉|看不到|看不清|以为|误会|误以为",lead):
        return True
    # Explicit enumeration. A comma can start another, affirmative instruction.
    return bool(lead.endswith(("、","以及","和","或","与")) and
                re.match(r"^(?:全程|画面中?|请)?(?:不要|禁止|避免|不得|不许|不准|不出现|负面(?:提示词)?[：:])",lead)
                and not re.search(r"保留|仍要|但要|改为|改用",lead))


def action_pos(body, cue, cursor=0):
    """Respect exclusions of a cue, not a negation inside the requested cue."""
    pos=body.find(cue,cursor)
    while pos>=0:
        lead=_BOUNDARY.split(body[:pos])[-1].rstrip()
        if not excluded(lead,body[pos+len(cue):]):
            return pos
        pos=body.find(cue,pos+max(1,len(cue)))
    return -1


def reversed_pair(action, cue, body, pos):
    """Legacy marks: detect an exact exchange around a unique beat, not a paraphrase."""
    if action.count(cue)!=1 or body.count(cue)!=1:
        return False
    def sides(text, at):
        left=_BOUNDARY.split(text[:at].strip(" ，,。；;\n"))[-1].strip()
        right=_BOUNDARY.split(text[at+len(cue):].lstrip(" ，,。；;\n"),1)[0].strip()
        return left,right
    def changed(a,b):
        # Require a shared predicate on each side. Only the two prefixes may trade places.
        n=0
        while n<min(len(a),len(b)) and a[-n-1]==b[-n-1]:
            n+=1
        return (a[:-n],b[:-n]) if n>=2 else ("","")
    a,b=sides(action,action.index(cue))
    x,y=sides(body,pos)
    pair=changed(a,x)
    return all(pair) and pair[0]!=pair[1] and pair==changed(y,b)


def check_pair(pair, body, pos, cue, where):
    require(isinstance(pair,list) and len(pair)==2 and all(label(k) for k in pair)
            and pair[0]!=pair[1] and not any(k in pair[1-i] for i,k in enumerate(pair)),
            where+" between 需两个不互相包含的不同称呼")
    # Take the closest named participant on each side, ignoring dialogue and roll calls.
    left,right=body[:pos],body[pos+len(cue):]
    first,second=pair
    require(left.rfind(first)>left.rfind(second) and second in right
            and (first not in right or right.index(second)<right.index(first)),
            where+" 关键动作前后归属不符，核对 "+first+" → "+cue+" → "+second)


def check_landmarks(name, row, pieces=None):
    """Validate only explicitly pinned action fragments, never score creativity."""
    if "landmarks" not in row:
        return
    marks = row["landmarks"]
    require(isinstance(marks, list), name+" landmarks 应为列表")
    bounds={}
    prior, cursor = 0, 0
    for mark in marks:
        require(isinstance(mark, dict) and set(mark) in ({"shot","cue"},{"shot","cue","between"}) and
                type(mark["shot"]) is int and mark["shot"] > 0 and label(mark["cue"]),
                name+" 关键动作需要正整数镜号和可见短句")
        shot, cue = mark["shot"], mark["cue"]
        require(shot >= prior, name+" 关键动作镜号逆序")
        if pieces is not None:
            require(shot <= len(pieces), name+" 关键动作镜号超出实传正文")
            if shot != prior:
                cursor = 0
            body = pieces[shot-1]
        else:
            body = row["action"]
        pos = action_pos(body,cue,cursor) if pieces is not None else body.find(cue,cursor)
        require(pos >= 0, f"{name} 镜{shot} 关键动作遗漏或倒置 {cue}")
        where=f"{name} 镜{shot}"
        if "between" in mark:
            check_pair(mark["between"],body,pos,cue,where)
        elif pieces is not None:
            require(not reversed_pair(row["action"],cue,body,pos),where+" 关键动作两侧归属互换 "+cue)
        cursor = pos + len(cue)
        if pieces is not None:
            lo,hi=pos,cursor
            if "between" in mark:
                left,right=mark["between"]
                lo=body.rfind(left,0,pos)
                hi=body.index(right,cursor)+len(right)
            a,b=bounds.get(shot,(lo,hi))
            bounds[shot]=(min(lo,a),max(hi,b))
        prior = shot
    return bounds


def study(key):
    """Two paired model inputs. Only one passage differs."""
    import director
    e = library()[key]
    n = e["seconds"]
    require(e["scene"].count("{cue}") == 1 and e["A"] != e["B"], "试验变量缺失")
    jobs = {}
    for variant in ("A", "B"):
        screen = e["scene"].replace("{cue}", e[variant])
        prompt = f"【整体设定】\n{e['setting']}\n【逐镜演绎】\n镜1｜0–{n}秒 {screen}"
        jobs[variant] = dict(kind="video", route="demo", seconds=n, native=True,
                             handles=[0,0], beats=[dict(action=n-1,hold=1)], prompt=prompt)
    plan = dict(version=1, jobs=jobs, adapters={"demo":dict(driver="agent",
                kind="video",model="offline",mode="text",native=True,durations=[n],prompt_format="plain")})
    compiled = director.execute("plan", plan=plan)
    return dict(key=key, title=e["title"], seconds=n, variable=e["variable"], judge=e["judge"],
                asset=e["asset"], fix=e["fix"], prompts={k:compiled[k]["request"]["prompt"] for k in jobs})


def recall(root, words, model="", limit=5):
    """Read only named project snapshots. Never associate old records to a changed prompt."""
    root = Path(root).resolve(strict=True)
    require(root.is_dir() and 1 <= limit <= 50, "选择工程根目录并限制返回数")
    terms = list(dict.fromkeys(t.casefold() for t in words if t.strip()))
    require(terms, "给出镜头相关词")
    results, skipped = [], 0
    for f in sorted(root.glob("*/director.json")):
        try:
            if not f.resolve(strict=True).is_relative_to(root):
                continue
            db = json.loads(f.read_text(encoding="utf-8-sig"))
            plan = db.get("plan", {})
            records = db.get("records", {})
            current = list(records.items())
            old = db.get("history", [])
            for i, (key, rec) in enumerate(current + old):
                phase = rec.get("phase")
                note = rec.get("note")
                if phase not in ("approved","rejected") or not label(note):
                    continue
                j = plan.get("jobs", {}).get(key, {})
                live = i < len(current)
                same = live or (rec.get("signature") and
                                rec.get("signature") == records.get(key,{}).get("signature"))
                if j.get("kind") != "video" or (not same and "duration" not in rec):
                    continue
                cap = plan.get("adapters",{}).get(j.get("route"),{}) if same else {}
                route = cap.get("model","")
                if model and route.casefold() != model.casefold():
                    continue
                prompt = j.get("prompt","") if same else ""
                blob = (note+" "+prompt).casefold()
                score = sum(1 + 2 * (w in note.casefold()) for w in terms if w in blob)
                if not score:
                    continue
                ids = list(j.get("refs",{}).values()) if same else []
                results.append((score, dict(project=f.parent.name, job=key, current=live,
                    phase=phase, note=note[:380], model=route or "历史版本或未知",
                    refs=ids, media_id=(rec.get("sha256") or "")[:12],
                    prompt_excerpt=prompt[:200], evidence="工程记录，非本次观片")))
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            skipped += 1
    results.sort(key=lambda x: (x[0],x[1]["current"]), reverse=True)
    return dict(matches=len(results), skipped=skipped, results=[v for _,v in results[:limit]])


def gallery():
    cases = []
    for name, card in library().items():
        cases.append(dict(study(name), cues={v:card[v] for v in ("A","B")}))
    template = SOURCE.with_suffix(".html").read_text(encoding="utf-8")
    require(template.count("__STUDIES__")==1, "试验室模板缺少数据位置")
    return template.replace("__STUDIES__", json.dumps(cases,ensure_ascii=False).replace("<","\\u003c"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd",required=True)
    p = sub.add_parser("study")
    p.add_argument("topic", choices=[*library(),"全部"])
    p = sub.add_parser("gallery")
    p.add_argument("output",type=Path)
    p = sub.add_parser("recall")
    p.add_argument("root",type=Path)
    p.add_argument("terms",nargs="+")
    p.add_argument("--model",default="")
    p.add_argument("--limit",type=int,default=5)
    args=parser.parse_args()
    if args.cmd=="gallery":
        content = gallery()
        with args.output.open("x", encoding="utf-8") as f:
            f.write(content)
        return
    if args.cmd=="study":
        data=[study(k) for k in (library() if args.topic=="全部" else [args.topic])]
    else:
        data=recall(args.root,args.terms,args.model,args.limit)
    print(json.dumps(data,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
