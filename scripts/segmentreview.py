"""Offline review of timed, one-beat-per-shot submissions. Never send media."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from bindcheck import verify, check
from promptcheck import RANGE, prompts, timed_action
from providers import SYNTAX, numbered, slot_names, source_audio
from production_plan import allocate, fit, delivery_text
from roughcut import number


from project_io import read as load


def delivery(text, job, syntax, mode=None):
    if syntax == "at" or not job["slots"]:
        check(not re.search(r'“[^”]*@(?:图片|视频|音频)\d+', text), "台词内含素材号，须人工拆分")
        check(not re.search(r'(?<!@)(?<!片)(?:图|视频|音频)\d+', text), "正文混有自然编号，先核对")
    converted = numbered(text,job["slots"],syntax,mode)
    labels = slot_names(job["slots"],syntax,mode)
    order = {}
    for kind in ("图片","视频","音频"):
        tags = sorted((t for t in labels if t.startswith("@"+kind)), key=lambda t: int(t[1+len(kind):]))
        if tags:
            order[kind] = [{"label":labels[t],"asset":job["need"][t]} for t in tags]
    for label,tag in source_audio(text,job["slots"],syntax,mode).items():
        next(row for row in order["视频"] if row["label"]==labels[tag])["source_audio"]=label
    return converted, order


def limits(profile, text, order, seconds):
    issues = []
    counts = [len(order.get(k, [])) for k in ("图片","视频","音频")]
    low, high = profile["seconds"]
    check(0 < low <= high and len(profile["limits"]) == 3 and
          all(type(n) is int and n >= 0 for n in profile["limits"]), "入口范围无效")
    check(type(profile.get("audio_only_reference",False)) is bool, "audio_only_reference 须为布尔值")
    cap=dict(min_seconds=low,max_seconds=high,integer=profile.get("integer",False),
             durations=profile.get("durations"))
    if fit(seconds,cap)!=seconds:
        issues.append(f"重排时长，核对 {low}–{high} 秒内可用档位")
    if profile["mode"] in ("reference","references") and not any(counts[:2]) and not (
            profile.get("audio_only_reference") and counts[2]):
        issues.append("参考模式缺主体参考，核对文生或纯音色模式")
    if profile["mode"] in ("edit","extend") and not counts[1]:
        issues.append("编辑或延长需要源视频")
    if profile["mode"] in ("frames", "text","first","last","ends","keyframes") and any(counts):
        issues.append("改写为场景端点或纯文字，不能直接沿用参考绑定")
    if profile["mode"] in ("frames","first","last","ends","keyframes") and not any(counts):
        issues.append("需另核实际首尾或定时关键帧")
    if counts[0] < profile.get("min_images", 0):
        issues.append("缺入口所需图片")
    for k, count, cap in zip(("图","视频","音频"), counts, profile["limits"]):
        if count > cap:
            issues.append(f"{k} {count} 超过 {cap}")
    if sum(counts) > profile.get("total", sum(profile["limits"])):
        issues.append("附件总数超限")
    try:
        delivery_text("预览",text,profile)
    except ValueError as exc:
        issues.append(str(exc))
    return issues


def review(text, record, windows):
    req = record["req"]
    plan = allocate(**req)
    check(len(plan) == 1 and plan == record.get("result", plan), "排时已变化或非独立单段")
    part = plan[0]
    body=text.split("【逐镜演绎】",1)[-1].split("【全局约束】")[0]
    shots=list(RANGE.finditer(timed_action(body,part["seconds"])))
    check(len(shots) == len(req["beats"]), "仅适用一镜行对应一个排时节拍")
    check(isinstance(windows, dict) and set(windows) <= {str(i+1) for i in range(len(shots))},
          "窗口序号不在本段")
    lines, risks, details = 0, [], []
    for i, (shot, beat, bounds) in enumerate(zip(shots, req["beats"], part["spans"]), 1):
        a, b = bounds
        start, stop = map(float, shot.groups())
        check(abs(start-(a if i>1 else 0)) < 1e-6 and
              abs(stop-(b if i<len(shots) else part["seconds"])) < 1e-6,
              f"第{i}行与排时边界不符")
        speech = beat.get("speech", 0)
        lines += int(speech > 0)
        if str(i) not in windows:
            continue
        w = windows[str(i)]
        check(speech > 0 and isinstance(w, dict) and set(w) <= {"open","close","blocked","duration","note"},
              f"第{i}行非发声节拍或字段错误")
        left, right = number(w.get("open", a)), number(w.get("close", b))
        check(a <= left < right <= b, f"第{i}行占用剪余或超出正片")
        need = number(w.get("duration", speech + beat.get("pause", 0)))
        check(need > 0, "台词时长须为正数")
        free = []
        for u, v in sorted((number(u), number(v)) for u, v in w.get("blocked", [])):
            check(left <= u < v <= right, "不可发声区间重叠或越界")
            free.append(u-left)
            left = v
        free.append(right-left)
        gap = round(max(free)-need, 6)
        details.append(dict(row=i, required=need, longest=round(max(free),6), margin=gap))
        if gap < 0:
            risks.append(f"第{i}行连续发声窗口少 {-gap:g} 秒")
    return dict(seconds=part["seconds"], rows=len(shots), voiced_rows=lines,
                checked_windows=details, risks=risks)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bindings", type=Path)
    ap.add_argument("timing", type=Path)
    ap.add_argument("--windows", type=Path)
    ap.add_argument("--profile", type=Path, help="本次实际入口参数")
    ap.add_argument("--preview", type=Path, help="新目录，输出候选稿和顺序，不联网")
    args = ap.parse_args()
    profile = load(args.profile) if args.profile else None
    check(not args.preview or args.profile, "预览须指定入口")
    if args.profile:
        check(isinstance(profile, dict) and profile.get("mode") in ("reference","references","frames","first","last","ends","keyframes","text","edit","extend")
              and profile.get("syntax") in SYNTAX, "入口模式或编号格式无效")
    data, timing = load(args.bindings), load(args.timing)
    base = args.bindings.resolve().parent
    verify(data, base)
    windows = load(args.windows) if args.windows else {}
    ids = {j["id"] for j in data["jobs"]}
    check(isinstance(windows, dict) and set(windows) <= ids and ids == set(timing), "段号与排时不匹配")
    result, copies, orders = {}, {}, {}
    for index, j in enumerate(data["jobs"], 1):
        name = j["id"]
        text, = prompts((base/j["prompt"]).read_text(encoding="utf-8-sig"))
        result[name] = review(text, timing[name], windows.get(name, {}))
        if profile:
            key = f"{index:03d}.txt"
            copies[key], order = delivery(text, j, profile["syntax"],profile["mode"])
            result[name]["risks"].extend(limits(profile, copies[key], order, result[name]["seconds"]))
            if not result[name]["risks"]:
                copies[key]=delivery_text(name,copies[key],profile)
            orders[key] = {"job":name, "order":order}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if any(v["risks"] for v in result.values()):
        return 2
    if args.preview:
        args.preview.mkdir(exist_ok=False)
        copies["order.json"] = json.dumps(orders, ensure_ascii=False, indent=2)
        for filename, content in copies.items():
            (args.preview/filename).write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, ValueError, TypeError, OSError, AttributeError, IndexError) as exc:
        sys.exit(f"复核失败，{exc}")
