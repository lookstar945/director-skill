"""Declared visual constraints. No pixel or taste inference, no project writes."""
from math import atan2, degrees, isfinite
from unicodedata import normalize
from providers import packet

from roughcut import require, label
from production_plan import ID, digest


def compact(text):
    return "".join(normalize("NFKC", text).split()).casefold()


def conflicts(story, category, key, body):
    """Only literal, explicitly incompatible alternatives scoped to this target."""
    for phrase in story.get("conflicts", {}).get(category, {}).get(key, []):
        require(compact(phrase) not in compact(body), key + " 同时出现已排除的写法 " + phrase)


def recipe(pr, key):
    job = pr.jobs[key]
    if "file" in job:
        return {}
    route = pr.profiles[job["route"]]
    payload = packet(job, route)
    if "prompt" in payload:
        payload["prompt"] = " ".join(payload["prompt"].split())
    return {"正文": digest(payload.pop("prompt", None)), "参数": digest(payload),
            "模型": digest([route.get("driver"),route.get("model")]),
            "附件": digest({slot:pr.records[ref].get("sha256") for slot,ref in job["refs"].items()})}


def feedback(pr, key):
    # Keep every unresolved observation, including the first mistake after several revisions.
    issues = {}
    previous = None
    for name, record in reversed(pr.db.get("history", [])):
        if name != key:
            continue
        if record["phase"] == "approved":
            break
        if record["phase"] != "rejected" or not record.get("note"):
            continue
        if previous is None:
            previous = record
        issues.setdefault(record["note"].strip(),record.get("sha256"))
    if not issues:
        return {}
    data = dict(issues=[dict(note=n,sha256=h) for n,h in issues.items()], changed=None)
    old = previous.get("recipe")
    new = recipe(pr,key)
    if old and new and old.keys()==new.keys():
        data["changed"] = sorted(k for k in new if old[k]!=new[k])
    return data


def tags(values):
    return (isinstance(values, list) and values and all(label(t) and t == t.strip() for t in values)
            and len(set(values)) == len(values))


def evidence(values, observe):
    require(isinstance(values, dict) and tags(list(values)), "图片通过须填 usable_for={具体用途:实见依据}")
    observe(values, sorted(values))
    require(not ({"全部", "通用", "*", "任意", "不限", "all"} & values.keys()), "不可放行全部用途")


def layout_only(row, ref):
    uses = row.get("uses", {}).get(ref)
    return bool(uses) and set(uses) <= {"构图", "光色", "机位", "运镜", "构图参考"}


def endpoint(row, asset, frames=None):
    """Only unambiguous, explicit uses determine a frame's time, never the ID."""
    uses = row.get("uses", {}).get(asset, ())
    start, end = "首帧" in uses, "尾帧" in uses or "末帧" in uses
    if row.get("video_mode")=="keyframes" and ("中间帧" in uses or "中帧" in uses):
        require(not (start or end),asset+" 一个时点不能同时标中间帧与首尾帧")
        return "中间帧"
    if start and end:
        return "首尾帧"
    if start != end:
        return "首帧" if start else "尾帧"
    if not start and frames:
        purpose = frames.get(asset, {}).get("purpose")
        if purpose in ("首帧", "尾帧") or (row.get("video_mode")=="keyframes" and purpose=="中间帧"):
            return purpose


def check_uses(key, row, refs, records, observe, *, strict=True, final=False, planning=False):
    """Only real image references. Queue ordering is not a use of the image."""
    uses = row.get("uses", {})
    recheck = row.get("recheck", {})
    if not strict and not uses and not recheck and not any("usable_for" in records.get(k,{}) for k in refs):
        return
    require(isinstance(uses, dict) and uses.keys() == refs and isinstance(recheck, dict)
            and recheck.keys() <= refs, key + " 的 uses 必须与图片附件逐一对应")
    for ref, requested in uses.items():
        require(tags(requested), key + " 缺少 " + ref + " 的用途列表")
        if planning:
            continue
        record = records.get(ref, {})
        if record.get("phase") != "approved":
            require(not final and ref not in recheck, ref + " 尚未验收，不能预签用途")
            continue
        allowed = record.get("usable_for")
        if allowed is None:
            old = recheck.get(ref)
            require(isinstance(old, dict) and old.get("sha256") == record["sha256"],
                    key + " 引用旧图 " + ref + "，须按现版重看并填 recheck")
            allowed = old.get("usable_for")
            evidence(allowed, observe)
        else:
            require(ref not in recheck, ref + " 已有用途记录，不能用 recheck 扩权")
        missing = set(requested) - allowed.keys()
        require(not missing, key + " 超出 " + ref + " 的验收范围 " + str(sorted(missing)))


def anchors(story, until, observe):
    data = story.get("anchors", {})
    require(isinstance(data, dict) and data.keys() <= ({"assets"} if until == "assets" else {"assets","shots"}),
            "anchors 按 assets、shots 分组")
    for group in data.values():
        require(isinstance(group, dict), "anchors 需按目标 ID 登记")
        for key, cues in group.items():
            require(ID.fullmatch(key) and isinstance(cues, dict) and tags(list(cues)), "原稿锚点需目标和具体事实")
            observe(cues, sorted(cues))
            require(all(c in story["剧本"] for c in cues.values()), key + " 锚点必须来自剧本原句")
    excluded = story.get("conflicts", {})
    require(isinstance(excluded,dict) and excluded.keys() <= data.keys(), "conflicts 必须对应 anchors")
    for category, rows in excluded.items():
        require(isinstance(rows,dict) and rows.keys() <= data[category].keys(), "conflicts 目标未登记")
        for key, phrases in rows.items():
            require(tags(phrases), key + " 排除项须为具体短句列表")
            for cue in data[category][key].values():
                conflicts(story, category, key, cue)


def checks(decisions, key, row):
    category = "assets" if "role" in row else "shots"
    cues = decisions["story"].get("anchors", {}).get(category, {}).get(key, {}).copy()
    if "ensemble" in row:
        require(not {"共同制式","个体差异"} & cues.keys(), key + " 锚点重名")
        cues.update(共同制式=row["ensemble"]["shared"], 个体差异=row["ensemble"]["distinct"])
    return cues


def validate_rows(decisions, category, rows, observe):
    expected = decisions["story"].get("anchors", {}).get(category, {})
    require(expected.keys() <= rows.keys(), "遗漏原稿锚点目标 " + str(sorted(expected.keys()-rows.keys())))
    groups = {}
    for key, row in rows.items():
        if category == "shots":
            require("role" not in row, key + " 镜段不能改标素材身份")
        if "ensemble" in row:
            require(category == "assets", "ensemble 只登记在基础素材")
            item = row["ensemble"]
            observe(item, ["group", "shared", "distinct"])
            common, variants = groups.setdefault(item["group"].strip(), (item["shared"], set()))
            variant = item["distinct"].strip()
            require(common == item["shared"] and variant != common.strip() and variant not in variants,
                    key + " 同组制式不一或个体差异重复")
            variants.add(variant)
        body = "\n".join(row.get(k, "") for k in (["design"] if category=="assets" else ["action","camera","continuity"]))
        conflicts(decisions["story"],category,key,body)
        for name, cue in checks(decisions, key, row).items():
            require(cue in body, key + " 设计或分镜丢失 " + name)
        if "visibility" in row:
            visibility(key, row["visibility"])


def visibility(key, cases):
    """Only test points specifically required to remain visible. No implied camera motion."""
    require(isinstance(cases, list) and cases, key + " visibility 需非空采样列表")
    for case in cases:
        require(isinstance(case, dict) and label(case.get("point")), "须写明观察时刻和目标点")
        name = key + " " + case["point"]
        spec = set(case) - {"point"}
        require(spec in ({"view"}, {"slit"}), name + " 选 view 或 slit")
        values = case[next(iter(spec))]
        require(isinstance(values, list) and len(values) == (3 if "view" in case else 9)
                and all(type(n) in (int,float) and abs(n)<1e15 and isfinite(n) for n in values),
                name + " 预排参数错误")
        if "view" in case:
            forward, offset, fov = values
            require(0 < fov < 180 and forward > 0, name + " 目标须在镜头前，水平视场在 0 与 180 度之间")
            angle = degrees(atan2(abs(offset), forward))
            require(angle <= fov/2 + 1e-8, f"{name} 偏角 {angle:.2f}° 超出半视场 {fov/2:.2f}°")
        else:
            eye, target, near, far, low, high, width, speed, duration = values
            require(min(near,far,width,speed,duration)>0 and low<high, name + " 窄缝距离、速度、时长或上下沿错误")
            h = eye + (target-eye)*near/(near+far)
            t = width*(near+far)/(near*speed)
            require(low <= h <= high, f"{name} 视线穿墙高 {h:.3f} 不在开口内")
            require(duration <= t+1e-8, f"{name} 横穿仅约 {t:.3f} 秒，短于要求")
