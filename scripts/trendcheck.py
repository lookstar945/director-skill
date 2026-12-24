"""Offline expiry and provenance check for optional director-side trend notes. No live popularity inference."""
import argparse
from datetime import date
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit


def check(note, today, platform, audience=None):
    if not isinstance(note, dict):
        raise ValueError("每项趋势记录应为对象")
    def day(s):
        return date.fromisoformat(s)
    start, checked, until = map(day, (note["since"], note["checked"], note["review_by"]))
    if not start <= checked <= until:
        raise ValueError("时间窗、核实日、复查日次序错误")
    if not platform.strip() or not note["platform"].strip():
        raise ValueError("缺目标平台")
    if platform.strip().casefold() != note["platform"].strip().casefold():
        return "平台改变，须重新取样"
    if audience and note.get("audience")!=audience:
        return "圈层改变或未注明，须重新取样"
    if not checked <= today <= until:
        return "已过复查日或核实日在未来，须重新取样"
    use, signal, origins, links = False, False, set(), set()
    for e in note["evidence"]:
        when = day(e["date"])
        kind = e["kind"]
        if kind not in ("origin","usage","trend"):
            raise ValueError("证据类型应为 origin、usage 或 trend")
        if when > checked:
            raise ValueError("证据晚于核实日")
        loc = urlsplit(e["url"].strip())
        if loc.scheme not in ("http","https") or not loc.hostname or not e["origin"].strip():
            raise ValueError("核对出处链接与独立来源")
        if (when < start or e["platform"].strip().casefold()!=platform.strip().casefold()
                or kind=="origin"):
            continue
        if note.get("meaning") and note["meaning"]!=e.get("meaning"):
            return "候选与近期用法有分歧或尚未核明，须回查语境"
        args=sorted((k,v) for k,v in parse_qsl(loc.query,keep_blank_values=True)
                    if not k.lower().startswith("utm_") and k.lower() not in ("spm_id_from","share_source"))
        url=loc._replace(netloc=loc.netloc.lower(),fragment="",query=urlencode(args)).geturl()
        if url in links:
            continue
        links.add(url)
        origins.add(e["origin"].strip().casefold())
        use |= kind=="usage"
        signal |= kind=="trend"
    if not use:
        return "缺期内同平台用例，退回情境版"
    if not signal or len(origins)<2:
        return "仅有用例或缺独立趋势证据，不宣称热门"
    return "用例与趋势记录齐备，须人工核语义、范围及热度"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    p.add_argument("--platform",required=True)
    p.add_argument("--audience")
    p.add_argument("--as-of",type=date.fromisoformat,default=date.today())
    a=p.parse_args()
    try:
        raw=json.loads(a.file.read_text(encoding="utf-8-sig"))
        notes=raw.get("plan",raw).get("trend_notes",[]) if isinstance(raw,dict) else raw
        if not isinstance(notes,list) or not notes:
            raise ValueError("需要记录数组或含 trend_notes 的计划")
        for row in notes:
            print(row["name"],check(row,a.as_of,a.platform,a.audience))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    main()

