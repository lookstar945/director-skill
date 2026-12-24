"""Local contrast in luma differences. Locate possible edits, never grade the edit."""
import bisect
from html import escape
import statistics


def locate(values, radius=.32, floor=9., factor=3.2):
    # Use seconds, not a presumed frame rate. Exclude the peak from its baseline.
    pts = [t for t, _ in values]
    candidates = []
    for i, (t, diff) in enumerate(values):
        if i == 0 or diff < floor:
            continue
        lo = max(1, bisect.bisect_left(pts, t-radius))
        hi = bisect.bisect_right(pts, t+radius)
        near = [values[j][1] for j in range(lo, hi) if j != i]
        baseline = statistics.median(near) if near else 0.
        if diff >= factor * max(1., baseline):
            candidates.append(dict(frame=i, time=t, diff=round(diff, 3),
                                   baseline=round(baseline, 3), paired=False))
    for a, b in zip(candidates, candidates[1:]):
        if b["frame"] == a["frame"]+1 or b["time"]-a["time"] <= .12:
            a["paired"] = b["paired"] = True
    return candidates


def strips(values, peaks, ff, window, dest, limit):
    # One decode per batch. Keep duplicated indices at short/overlapping windows
    # in HTML, not in the ffmpeg select expression.
    pts = [t for t, _ in values]
    selected = peaks[:limit]
    groups = []
    for peak in selected:
        i, t = peak["frame"], peak["time"]
        groups.append([max(0, bisect.bisect_right(pts, t-.35)-1), i-1, i,
                       min(len(pts)-1, bisect.bisect_left(pts, t+.35))])
    indices = sorted({i for g in groups for i in g})
    names = {i: f"view-{n:04}.jpg" for n, i in enumerate(indices, 1)}
    if indices:
        select = "+".join(f"eq(n,{i})" for i in indices)
        ff("-vf", window+f"select='{select}',scale=420:420:force_original_aspect_ratio=decrease,"
           "setsar=1", "-vsync", "0", "-q:v", "2", "view-%04d.jpg")
        if any(not (dest/name).is_file() for name in names.values()):
            raise RuntimeError("抽帧数量与实测时间不符，请缩小时间窗")
    page = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>实片接点</title><style>body{margin:4%;background:#181918;color:#eee6da;font:16px/1.6 system-ui}
div{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1vw;text-align:center}
a{color:#dbbc88}img{display:block;width:100%}h2{margin:2em 0 .6em;font-size:18px}</style>
<h1>实片接点</h1>''',
            f'共 {len(peaks)} 个亮度突变候选，按时间展示前 {len(groups)} 个。'
            '从左至右看前情、前一帧、突变帧、后续。首尾不足时沿用边界帧。'
            '快速运动和闪光也会触发，缓变和同亮度切换可能漏检。需回原片连看并听音。']
    for peak, group in zip(selected, groups):
        peak["views"] = [dict(time=pts[i], image=names[i]) for i in group]
        note = '相邻突变，核闪光或短插入' if peak["paired"] else '核动作、视线与背景'
        page.append(f'<h2>{peak["time"]:.3f} s　{escape(note)}</h2><div>')
        for i in group:
            page.append(f'<a href="{names[i]}"><img src="{names[i]}" loading="lazy">{pts[i]:.3f} s</a>')
        page.append('</div>')
    (dest/"index.html").write_text("\n".join(page)+"</html>",encoding="utf8")

