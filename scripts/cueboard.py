"""Render an offline sound and colour plan from an edit list. No media inference."""
import argparse
import csv
from html import escape
import math
from pathlib import Path
import re
import sys


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def sec(value):
    parts = [float(v) for v in str(value).split(":")]
    if not 1 <= len(parts) <= 3 or any(not math.isfinite(v) or v < 0 for v in parts):
        raise ValueError(f"时间无效 {value}")
    if any(v >= 60 for v in parts[1:]):
        raise ValueError(f"分秒越界 {value}")
    return sum(v * 60**i for i, v in enumerate(reversed(parts)))


def stamp(s):
    m, t = divmod(round(s, 3), 60)
    return f"{int(m):02}:{t:06.3f}".rstrip("0").rstrip(".")


def overlap(windows):
    """Sweep cropped speech windows on the output clock. Only for opted-in rows."""
    if not windows:
        return ""
    marks=sorted({n for a,b,v in windows for n in (a,b)})
    rows=[]
    for a,b in zip(marks,marks[1:]):
        active=[v for u,w,v in windows if u<b and w>a]
        if len(active)<2 or b-a<1e-6:
            continue
        faces=[v["口型"] for v in active if v["口型"]!="画外"]
        if len(set(faces))!=len(faces):
            raise ValueError(stamp(a)+" 同一口型同时说两句")
        priority=min(int(v["主听顺序"]) for v in active)
        leads=[v["发声人"] for v in active if int(v["主听顺序"])==priority]
        if len(leads)!=1:
            raise ValueError(stamp(a)+" 叠声主听不唯一，齐声请作为一组标注")
        row=f"{stamp(a)}–{stamp(b)}　{len(active)} 声重叠　先听 {leads[0]}　" + " / ".join(v["发声人"] for v in active)
        rows.append("<li><em>"+escape(row)+"</em></li>")
    return "".join(rows)


def render(cuts, voices, notes):
    by_id = {n["序号"]: n for n in notes}
    if not cuts or len(notes) != len(by_id) or len(cuts) != len(notes) or set(by_id) != {c["序号"] for c in cuts}:
        raise ValueError("剪辑序号与设计表须唯一且逐条匹配")
    heard = set()
    cards, bands, warnings = [], [], []
    prev = None
    for cut in cuts:
        key = cut["序号"]
        n = by_id[key]
        a,b,x,y = [sec(cut[k]) for k in ("成片入","成片出","源入秒","源出秒")]
        if b <= a or abs((b-a)-(y-x)) > 1e-5 or (prev is not None and abs(a-prev)>1e-5):
            raise ValueError(f"{key} 非连续等速剪辑，需按实际时间映射另排")
        prev = b
        colors = n["色板"].split()
        if not colors or not all(re.fullmatch("#[0-9a-fA-F]{6}", s) for s in colors):
            raise ValueError(f"{key} 色板格式错误")
        if not all(n[k].strip() for k in ("画面","声音")):
            raise ValueError(f"{key} 缺声画设计")
        chips = "".join(f'<i style="background:{s}" title="{s}"></i>' for s in colors)
        bands.append(f'<a href="#c{len(cards)}" style="flex:{b-a}" title="{stamp(a)}">{chips}</a>')
        cues = []
        windows = []
        count = 0
        for i,v in enumerate(voices):
            if v["源片"] != cut["源片"]:
                continue
            u,w = map(sec,re.split(r"[-–—至]",v["镜内窗口秒"]))
            if u >= w:
                raise ValueError(f"逐句表第{i+1}条窗口无效")
            if min(w,y) <= max(u,x):
                continue
            flag = ""
            if u < x or w > y:
                flag = " · 窗口跨剪点"
            if i in heard:
                flag += " · 同一窗口重复采用"
            heard.add(i)
            count += 1
            line = f'{stamp(a+max(u,x)-x)}–{stamp(a+min(w,y)-x)}　{v["发声人"]}　{v["朗读原文"]}'
            cues.append(f'<li>{escape(line)}<em>{flag}</em></li>')
            if str(v.get("主听顺序") or "").strip():
                if not v.get("口型") or not v.get("发声人") or int(v["主听顺序"])<1:
                    raise ValueError(f"逐句表第{i+1}条缺口型、发声人或主听顺序")
                windows.append((a+max(u,x)-x,a+min(w,y)-x,v))
                cues.append("<li><small>"+escape("口型 "+v["口型"]+"　"+(v.get("交接") or ""))+"</small></li>")
        if windows and len(windows)!=count:
            raise ValueError("叠声窗口未完整登记")
        cues.append(overlap(windows))
        e = escape
        cards.append(f'''<article id="c{len(cards)}"><header>{e(key)}　{stamp(a)}–{stamp(b)}　{e(cut["源片"])}　<small>源 {stamp(x)}–{stamp(y)}</small></header>
<div><aside>{chips}</aside><p>{e(n["画面"])}</p><p>{e(n["声音"])}</p></div><ul>{"".join(cues)}</ul></article>''')
    for i,v in enumerate(voices):
        if i not in heard:
            warnings.append(f'逐句表第{i+1}条没有进入采用区间 · {v["源片"]} {v["朗读原文"]}')
    return '''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>声画设计 · 放映顺序</title><style>
body{max-width:1050px;margin:auto;padding:4vw;background:#12161d;color:#eee9e0;font:16px/1.7 system-ui}
nav,a,aside{display:flex}nav{position:sticky;top:0;height:58px;border-block:8px solid #12161d}
a{flex-direction:column}i{flex:1}i:first-child{flex:3}a:hover{outline:2px solid white}
article{scroll-margin-top:82px;border-top:1px solid #39414d;padding:20px 0}header{color:#f1ce86;font-weight:bold}
div{display:grid;grid-template-columns:1fr 3fr 3fr;gap:23px;margin-top:10px}p{margin:0}small,ul{color:#afbac8}
ul{list-style:none;padding:0;font-size:14px}em{color:#f0ac83;font-style:normal}
@media(max-width:620px){div{display:block}aside{height:26px}p{margin:10px 0}}
</style><h1>声画设计 · 放映顺序</h1><p>色块是设计示意，宽度按时长。点选上方色带跳转。逐句时间是可用窗口，非实测发声。跨剪点先回听，可能只裁掉剪余。</p>''' + "".join("<p>"+escape(w)+"</p>" for w in warnings) + "<nav>"+"".join(bands)+"</nav>"+"".join(cards)+"</html>"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("cuts","voices","notes","out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    try:
        html = render(rows(args.cuts), rows(args.voices), rows(args.notes))
        with args.out.open("x", encoding="utf-8") as out:
            out.write(html)
    except (ValueError, KeyError, OSError, AttributeError, TypeError, csv.Error) as exc:
        sys.exit(f"声画表生成失败，{exc}")
