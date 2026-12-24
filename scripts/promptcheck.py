#!/usr/bin/env python3
"""Inspect local storyboard submissions without sending or changing any media."""
import argparse
import math
from pathlib import Path
import re
import sys
import unicodedata

ORDER = ("参考素材", "整体设定", "逐镜演绎", "全局约束")
HEADER = re.compile(r"(?m)^[ \t]*【([^】\n]+)】")
FENCE = re.compile(r"(?ms)^[ \t]*```(?:text|txt|plaintext)?[ \t]*\n(.*?)^[ \t]*```[ \t]*$")
RANGE = re.compile(r"(?m)^\s*(?:镜头|镜)?\s*\d+(?:前段|后段)?\s*[|｜]\s*"
                   r"(\d+(?:\.\d+)?)\s*(?:秒|s)?\s*[-—–~至]\s*(\d+(?:\.\d+)?)\s*(?:秒|s)")
REF = re.compile(r"@(图片|音频|视频)(\d+)")
META = re.compile(r"(?:沿用上段|延续上一段|详见上文|^同上|本段生成时长|不由视频模型|"
                  r"该镜头旨在|此镜的目的是|后期(?:再|由|添加|补)|(?:内心独白|旁白)另轨)", re.M)


SHOT = re.compile(r"(?m)^[ \t]*(?:镜头|镜)?[ \t]*\d+(?:前段|后段)?[ \t]*[|｜]")
TIMED = re.compile(r"(?m)^[ \t]*(?:镜头|镜)?[ \t]*\d+(?:前段|后段)?[ \t]*[|｜][ \t]*"
                   r"\d+(?:\.\d+)?[ \t]*(?:秒|s)?[ \t]*[-—–~至]")
PLANNED = re.compile(r"生成\s*(\d+(?:\.\d+)?)\s*秒")
VIDEO = re.compile(r"(?m)^#{1,4}[ \t]*三[、.．][^\n]*视频[^\n]*$")
EDIT = re.compile(r"(?m)^#{1,4}[ \t]*四[、.．][^\n]*$")
REPAIR = re.compile(r"(?m)^#{1,6}[ \t]*(?:条件替换|局部替换|替换稿|局部修复)[^\n]*$")
SPOKEN = re.compile(r"(?m)^[ \t]*(?:\*\*)?朗读(正文|原文)(?:\*\*)?[：:]?[ \t]*$")


def submissions(doc):
    """Yield the main submissions and replacement prompts separately."""
    header = VIDEO.search(doc)
    start = header.end() if header else 0
    edit = EDIT.search(doc, start) if header else None
    main = doc[start:edit.start() if edit else len(doc)]
    extra = doc[edit.end():] if edit else ""
    for i, content in enumerate((main, extra)):
        cursor = found = 0
        for m in FENCE.finditer(content):
            note = content[cursor:m.start()]
            cursor = m.end()
            block = m[1].strip()
            if i and not (REPAIR.search(note) or HEADER.search(block)):
                continue
            lengths = PLANNED.findall(note)
            yield block, bool(i), float(lengths[-1]) if lengths else None
            found += 1
        if not found and not i:
            yield main.strip(), False, None


def prompts(doc):
    return [s for s, _, _ in submissions(doc)]


def spoken_lines(doc):
    header = VIDEO.search(doc)
    if not header:
        return []
    text = doc[:header.start()]
    lines = []
    for marker in SPOKEN.finditer(text):
        rest = text[marker.end():].lstrip()
        match = FENCE.match(rest)
        if not match and marker[1] == "原文" and rest and not rest.startswith(("#", "```", "【")):
            lines.append(rest.splitlines()[0].strip())
            continue
        if not match or not match[1].strip():
            raise ValueError("朗读正文标签后缺少独立原句")
        lines.append(match[1].strip())
    return lines


def words(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text).casefold()
                   if c.isalnum())


def shot_gaps(action):
    """Only reject empty shells and explicit stand-ins. No aesthetic keyword quotas."""
    markers=list(SHOT.finditer(action))
    starts=[m.start() for m in markers] or [0]
    for index,(a,b) in enumerate(zip(starts,starts[1:]+[len(action)]),1):
        piece=action[a:b]
        mark=RANGE.match(piece) or SHOT.match(piece)
        body=piece[mark.end():] if mark else piece
        body=unicodedata.normalize("NFKC",body)
        body=re.sub(r"[\s\u200b\ufeff]+","",body).strip(".,:;。…、|—-")
        if not body or body.casefold() in {
            "待补","待填写","待补充","待写","待定","同上","其余同上","同前镜","同上一镜",
            "后续略","略写","此处省略","[待补]","[待填写]","[todo]","[tbd]","[placeholder]"}:
            yield f"第{index}镜缺独立画面正文或仅有占位，请写明本镜可见内容"


def inspect(s, args, planned=None):
    errors = []
    matches = list(HEADER.finditer(s))
    names = [m.group(1) for m in matches]
    if re.search(r"(?m)^[ \t]*```", s):
        errors.append("正文混入围栏或存在缺失的结束围栏")
    plain=getattr(args,"plain",False)
    if plain:
        if matches or not s.strip():
            errors.append("纯文本为空或仍含栏目")
    elif names != [k for k in ORDER if k in names] or "逐镜演绎" not in names:
        errors.append("栏目缺失、重复、乱序或含多余栏目")
    if "【概要】" in s or "【分镜概要】" in s:
        errors.append("含概要")
    if matches and s[:matches[0].start()].strip():
        errors.append("正文前有额外内容")
    sections = {}
    for i, m in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(s)
        piece = s[m.end():end].strip()
        if not piece:
            errors.append(f"{names[i]}为空")
        sections[names[i]] = piece
    if META.search(s):
        errors.append("疑似含制作说明或跨段省写，请核对台词语境")
    if args.chars is not None and len(s) > args.chars:
        errors.append(f"正文 {len(s)} 字符超过 {args.chars}")
    for phrase in args.separate:
        norm = words(phrase)
        if phrase in s or (len(norm) >= 4 and norm in words(s)):
            errors.append("发现单独配音的原句，请查是否重复发声")
    attached = set(REF.findall(s)) if plain else REF.findall(sections.get("参考素材", ""))
    for medium, limit in zip(("图片","音频","视频"),(args.images,args.audio,args.video)):
        ids = [int(n) for t,n in attached if t == medium]
        if sorted(ids) != list(range(1,len(ids)+1)):
            errors.append(f"{medium}参考编号跳号或重复")
        if any(t == medium and int(n) not in ids for t,n in REF.findall(s)):
            errors.append(f"{medium}引用未在参考素材里声明")
        if limit is not None and len(ids) > limit:
            errors.append(f"{medium}数 {len(ids)} 超过 {limit}")
    end = 0.
    action = s if plain else sections.get("逐镜演绎", "")
    if action.strip():
        errors.extend(shot_gaps(action))
    spans = RANGE.findall(action)
    if (spans and len(spans) != len(SHOT.findall(action))) or len(TIMED.findall(action)) != len(spans):
        errors.append("镜时范围残缺或同段混用计时和不计时镜头")
    if planned is not None and args.seconds is not None and planned > args.seconds + 1e-6:
        errors.append("外部生成时长超过入口上限")
    for left, right in spans:
        a,b = float(left),float(right)
        if not (math.isfinite(b) and b > a and abs(a-end) < 1e-6):
            errors.append(f"分镜时间在 {left}–{right} 秒处不连续或无效")
        end = b
    if spans and args.seconds is not None and end > args.seconds + 1e-6:
        errors.append(f"标注镜时 {end:g} 秒超过 {args.seconds:g} 秒")
    if spans and planned is not None and abs(end-planned) > 1e-6:
        errors.append(f"末镜到 {end:g} 秒，外部生成时长为 {planned:g} 秒")
    return errors


def compare_export(source, exported):
    """Compare ordered main prompts only, without inferring acting quality."""
    expected = [body for body, repair, _ in submissions(source) if not repair]
    if not expected or not all("【逐镜演绎】" in s for s in expected):
        raise ValueError("对照源未识别出标准视频正稿")
    if len(expected) != len(exported):
        raise ValueError(f"对照源有 {len(expected)} 段正稿，导出有 {len(exported)} 段，请查漏段、重复或文件顺序")
    errors = []
    for n, (original, (where, actual)) in enumerate(zip(expected, exported), 1):
        if original == actual:
            continue
        # Report the original shot or section at the first difference, not private text.
        offset = next((i for i, (a, b) in enumerate(zip(original, actual)) if a != b),
                      min(len(original), len(actual)))
        line = original.count("\n", 0, offset) + 1
        section = ""
        for row in original.splitlines()[:line]:
            if HEADER.match(row):
                section = row.split("】", 1)[0].strip() + "】"
            elif SHOT.match(row):
                section = re.split(r"[|｜]", row, maxsplit=1)[0].strip()
        errors.append(f"{where} 与源正稿第{n}段不同，首处差异在源正文第{line}行 {section}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path)
    for option in ('chars','images','audio','video'):
        parser.add_argument('--'+option, type=int)
    parser.add_argument('--seconds', type=float)
    parser.add_argument('--separate-lines', type=Path, help='独立配音原句文件，每行一句')
    parser.add_argument('--original', action='append', default=[], metavar='段序=完整原句',
                        help='单份总稿中某条记忆声首次现场说出的正稿序号，可重复指定')
    parser.add_argument('--compare-source', type=Path, help='按文件传入顺序与同版总稿正稿逐字比对，不含替换稿')
    parser.add_argument('--plain',action='store_true',help='独立纯文本，仅查显式内容和槽号，不推断附件分工')
    parser.add_argument('--plan',type=Path,help='按实际入口配置重新编译 plan.json 或 director.json')
    parser.add_argument('--job',action='append',default=[],help='按文件顺序指定生成任务名，和 --plan 配套')
    args = parser.parse_args()
    if args.plan or args.job:
        if not args.plan or len(args.files)!=len(args.job) or any(
                v is not None for v in [args.chars,args.images,args.audio,args.video,args.seconds,
                                        args.compare_source,args.separate_lines]) or args.original or args.plain:
            parser.error("工程逐字核对只用 --plan 和每文件一个 --job，限制从工程读取")
        from director import read
        from impact import compiled
        jobs=compiled(read(args.plan),include_data=True)[0]["jobs"]
        for path,key in zip(args.files,args.job):
            job=jobs.get(key,{})
            if job.get("kind")!="video" or "prompt" not in job:
                parser.error("请指定生成视频任务 "+key)
            if path.read_text(encoding="utf-8-sig").rstrip("\n")!=job["prompt"].replace("\r\n","\n").rstrip("\n"):
                parser.error(path.name+" 与实际编译正文不符 "+key)
        print("与编译后的提交正文一致，共",len(args.files),"段。未核实物。")
        return 0
    if args.plain and args.compare_source:
        parser.error("纯文本逐字核对请用 --plan 和 --job")
    if args.original and len(args.files)!=1:
        parser.error("--original 仅用于单份总稿")
    originals = {}
    for item in args.original:
        idx, sep, phrase = item.partition("=")
        if not sep or not idx.isdecimal() or not phrase.strip() or int(idx)<1:
            parser.error("--original 格式为 正稿段序=完整原句")
        originals.setdefault(int(idx),set()).add(phrase)
    for limit in (args.chars,args.images,args.audio,args.video,args.seconds):
        if limit is not None and (limit < 0 or not math.isfinite(limit)):
            parser.error("限制值须为非负有限数")
    external = []
    if args.separate_lines:
        external = [t.strip() for t in args.separate_lines.read_text(
            encoding="utf-8-sig").splitlines() if t.strip()]
    exported = []
    count = failed = replacements = unmeasured = exact = voice_count = 0
    for path in args.files:
        doc = path.read_text(encoding="utf-8-sig")
        try:
            args.separate = external + spoken_lines(doc)
        except ValueError as err:
            raise ValueError(f"{path.name} {err}") from err
        voice_count += len(args.separate)
        entries = list(submissions(doc))
        all_lines = args.separate
        mains = [body for body, repair, _ in entries if not repair]
        for idx, phrases in originals.items():
            for phrase in phrases:
                if idx > len(mains) or phrase not in all_lines:
                    raise ValueError("原声须指向现有正稿段及已登记的后配原句")
                body = mains[idx-1]
                if body.count("“"+phrase+"”") != 1 or body.count(phrase)!=1 or (
                        words(phrase) and words(body).count(words(phrase)) != 1):
                    raise ValueError(f"第{idx}段应有且仅有一次带中文引号的现场原句")
        main_index = 0
        if len(re.findall(r"(?m)^[ \t]*```", doc)) % 2:
            raise ValueError(f"{path.name} 围栏未闭合")
        if doc.count("【逐镜演绎】") > sum(s.count("【逐镜演绎】") for s, _, _ in entries):
            raise ValueError(f"{path.name} 存在未纳入检查的演绎正文，请核对围栏")
        if sum(bool(REPAIR.match(row)) for row in doc.splitlines()) > sum(r for _, r, _ in entries):
            raise ValueError(f"{path.name} 替换稿缺失或围栏未闭合")
        for i, (s, repair, planned) in enumerate(entries, 1):
            if not repair:
                main_index += 1
            allowed = set() if repair else originals.get(main_index, set())
            args.separate = [phrase for phrase in all_lines if phrase not in allowed]
            if args.compare_source and not repair:
                exported.append((f"{path.name} 第{i}段", s))
            count += 1
            replacements += int(repair)
            issues = inspect(s, args, planned)
            if not RANGE.search(s):
                unmeasured += 1
            elif planned is not None:
                exact += 1
            if issues:
                role = '替换' if repair else '正文'
                print(f"{path.name} 第{i}段（{role}） " + "，".join(issues))
                failed += 1
    print(f"正稿 {count-replacements} 段，替换 {replacements} 段，需核对 {failed} 段。"
          f"有镜时并可比对生成时长 {exact} 段，无可识别镜时 {unmeasured} 段。"
          f"对照后配原句 {voice_count} 条次。未检查实际附件、表演或生成结果。")
    if args.compare_source:
        source = args.compare_source.read_text(encoding="utf-8-sig")
        differences = compare_export(source, exported)
        for issue in differences:
            print(issue)
        print(f"对照导出正稿 {len(exported)} 段，文字差异 {len(differences)} 段。")
        if differences:
            return 1
    return int(bool(failed) or not count)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
