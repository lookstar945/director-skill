"""Offline authoring aid. Preserve shot evidence separately from editorial intent."""
import project_io
import argparse
import json
import math
from pathlib import Path

from scene_review import targets


def line(s):
    if not isinstance(s, str) or not s.strip() or "\n" in s or "@" in s:
        raise ValueError("画面或声音须有具体内容，附件由实际输入指定")
    return s.strip()


def draft(card, mode=None, native=True):
    """Convert authored beats to an ordinary director plan without submitting."""
    goals = targets(**card["intent"])
    frames = card.get("frames", [])
    modes = ("text", "first", "ends")
    if not isinstance(frames, list) or len(frames) > 2 or len(set(frames)) != len(frames):
        raise ValueError("本例限单镜的不同首尾帧")
    mode = modes[len(frames)] if mode is None else mode
    count = 1 if mode=="last" else modes.index(mode)
    if count > len(frames):
        raise ValueError("缺实际参考图，改选首帧或纯文字")
    jobs, refs, lines, audio = {}, {}, [], []
    if count:
        lines.append("【参考素材】")
    for i, name in enumerate(frames[-1:] if mode=="last" else frames[:count]):
        side = 1 if mode=="last" else i
        if Path(line(name)).name != name or "/" in name or "\\" in name or name in (".",".."):
            raise ValueError("只填 inputs 内的文件名")
        ref, key = f"@图片{i+1}", ("start", "finish")[side]
        jobs[key] = dict(kind="image", role="frame", file="inputs/"+name)
        refs[ref] = key
        lines.append(ref + (" 起幅构图及初态。", " 落幅构图及终态。")[side])
    seen, t, actions = set(), 0, []
    for beat in card["beats"]:
        stop, act, sound, *rest = beat
        if type(stop) not in (float,int) or not math.isfinite(stop) or stop <= t:
            raise ValueError("各拍结束秒数应递增")
        show = rest[0] if rest else {}
        if len(rest)>1 or not isinstance(show,dict) or any(not goals.get(k) for k in show):
            raise ValueError("不得增加未启用或明确为零的表现")
        seen.update(show)
        stamp = f"{t}至{stop}秒，"
        part = stamp + line(act) + "".join(line(x) for x in show.values())
        if sound != "":
            audio.append(stamp+line(sound))
            if native:
                part += line(sound)
        actions.append(part)
        t = stop
    missing = {k for k,v in goals.items() if v} - seen
    if missing or len(actions)<2 or type(t)!=int:
        raise ValueError(f"缺少峰值表现 {sorted(missing)} 或落点，末拍须结束在整秒")
    lines.extend(["【逐镜演绎】", f"镜1｜0–{t}秒 "+line(card["camera"])+line(card["start"]),
                  *actions, "落幅，"+line(card["end"])])
    hold = t-card["beats"][-2][0]
    jobs["take"] = dict(handles=[0,0], beats=[dict(action=t-hold, hold=hold)], kind="video", route="cam", seconds=t, native=native, refs=refs,
                        prompt="\n".join(lines))
    cam = dict(driver="agent", kind="video", model="项目视频入口", mode=mode,
               images=count, native=native, max_seconds=t)
    return dict(targets=goals, post_audio=[] if native else audio,
                plan=dict(version=1, brief=line(card["title"]), adapters={"cam":cam}, jobs=jobs))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cards", type=Path)
    ap.add_argument("--mode", choices=["text","first","last","ends"])
    ap.add_argument("--silent", action="store_true")
    args = ap.parse_args()
    cards = project_io.read(args.cards)
    print(json.dumps([draft(c, args.mode, not args.silent) for c in cards],
                     ensure_ascii=False, indent=2))
