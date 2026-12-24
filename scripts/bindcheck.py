#!/usr/bin/env python3
"""Compare planned references with independently recorded slots. Never submit a job."""
from argparse import ArgumentParser, Namespace
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from promptcheck import REF, inspect, prompts


def check(ok, message):
    if not ok:
        raise ValueError(message)


def named(value):
    return isinstance(value, str) and bool(value.strip())


def verify(data, base):
    assets, jobs = data["assets"], data["jobs"]
    check(isinstance(assets, dict) and isinstance(jobs, list) and jobs, "需要 assets 和非空 jobs")

    def resolve(key):
        check(named(key), "缺少实际文件或带版本的素材号")
        if key.startswith("id:"):
            check(named(key[3:]), "空素材号")
            return key
        check(key.startswith("file:") and named(key[5:]), "需提供 file:路径 或 id:素材号")
        path = (base / key[5:]).resolve()
        check(path.is_file() and path.stat().st_size, f"文件缺失或为空 {path.name}")
        return path

    keys, used, seen = {}, set(), set()
    for name, asset in assets.items():
        check(named(name) and named(asset["subject"]), "缺资产名或主体名")
        check(asset["kind"] in ("图片","音频","视频"), f"{name} 媒介不明")
        check(asset.get("checked") is True, f"{name} 未复核版本")
        keys[name] = resolve(asset["key"])
    check(len(set(keys.values())) == len(keys), "同一输入被登记多次，请合并别名")
    for name, asset in assets.items():
        if "parent" not in asset:
            check("source" not in asset, f"{name} 有派生来源却未指定母版")
            continue
        parent = asset["parent"]
        check(parent in assets and assets[parent]["subject"] == asset["subject"],
              f"{name} 母版缺失或跨主体")
        check(resolve(asset.get("source")) == keys[parent], f"{name} 实际派生输入与母版不符")
        lineage = {name}
        while parent is not None:
            check(parent in assets and parent not in lineage, f"{name} 派生链断裂或成环")
            lineage.add(parent)
            parent = assets[parent].get("parent")

    roots = data.get("roots", {})
    check(isinstance(roots, dict), "roots 须由主体名指向确认的身份根图")
    for subject, root in roots.items():
        check(root in assets and assets[root]["kind"] == "图片" and
              assets[root]["subject"] == subject and "parent" not in assets[root],
              f"{subject} 的身份根图无效")
        for name, asset in assets.items():
            if asset["subject"] == subject and asset["kind"] == "图片":
                ancestor = name
                while "parent" in assets[ancestor]:
                    ancestor = assets[ancestor]["parent"]
                check(ancestor == root, f"{name} 未继承指定身份根图 {root}")

    for job in jobs:
        ident, need, slots = job["id"], job["need"], job["slots"]
        check(named(ident) and ident not in seen, "任务名为空或重复")
        seen.add(ident)
        doc = (base / job["prompt"]).read_text(encoding="utf-8-sig")
        blocks = prompts(doc)
        check(len(blocks) == 1, f"{ident} 须用本次独立提交的单条正文")
        prompt = blocks[0]
        issues = inspect(prompt, Namespace(chars=None, images=None, video=None, audio=None,
                                            seconds=None, separate=[]))
        check(not issues, f"{ident} " + "，".join(issues))
        labels = {"@"+medium+n for medium,n in REF.findall(prompt)}
        check(labels or "【参考素材】" not in prompt, f"{ident} 非标准槽位需直接对照入口，不能当作无附件")
        check(isinstance(slots,dict) and isinstance(need,dict) and labels == set(need) == set(slots),
              f"{ident} 正文、预定用途和实际槽位不一致")
        for tag, name in need.items():
            check(name in keys and tag.startswith("@"+assets[name]["kind"]), f"{ident} {tag} 资产或媒介错配")
            check(keys[name] == resolve(slots[tag]), f"{ident} {tag} 与预定的 {name} 版本不符")
            while name is not None:
                used.add(name)
                name = assets[name].get("parent")
    unused = [name for name,a in assets.items() if a.get("new") and name not in used]
    return {"jobs":len(jobs), "used":len(used), "review_unused_new":unused,
            "scope":"仅比对文件或素材号、已声明的来源和本批槽位。未判断同脸、音色、真实上传或模型效果。"}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.record.read_text(encoding="utf-8-sig"))
        print(json.dumps(verify(data, args.record.resolve().parent), ensure_ascii=False))
    except (ValueError, TypeError, AttributeError, KeyError, OSError) as exc:
        sys.exit(f"绑定核对未通过，{exc}")
