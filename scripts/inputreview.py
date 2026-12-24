"""Read-only local input review. Snapshots are evidence, never production approvals."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from bindcheck import verify, check, named


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def snapshot(record):
    data = read(record)
    base = record.resolve().parent
    verify(data, base)
    assets = {}
    for name, item in data["assets"].items():
        key = item["key"]
        assets[name] = {"key": key, "parent": item.get("parent"),
                        "sha256": fingerprint(base / key[5:]) if key.startswith("file:") else None}
    jobs = {}
    for job in data["jobs"]:
        deps = {}
        for name in job["need"].values():
            while name is not None:
                deps[name] = assets[name]
                name = assets[name]["parent"]
        jobs[job["id"]] = {"prompt": fingerprint(base / job["prompt"]),
                           "bindings": job["need"], "dependencies": deps}
    return {"format": "director-inputs-v1", "jobs": jobs}


def compare(old, new):
    check(old["format"] == new["format"] and isinstance(old["jobs"], dict), "基准格式不匹配")
    before, after = old["jobs"], new["jobs"]
    changes = {}
    for key in sorted(before.keys() | after.keys()):
        if key not in before or key not in after:
            changes[key] = ["新增" if key in after else "移除"]
            continue
        a, b = before[key], after[key]
        reasons = [title for field, title in (("prompt", "正文"), ("bindings", "槽位"))
                   if a[field] != b[field]]
        p, q = a["dependencies"], b["dependencies"]
        reasons.extend("素材或母版 " + n for n in sorted(p.keys() | q.keys()) if p.get(n) != q.get(n))
        if reasons:
            changes[key] = reasons
    return changes


def conflicts(current, facts):
    jobs = current["jobs"]
    used = {v for j in jobs.values() for v in j["bindings"].values()}
    check(isinstance(facts, dict) and facts and set(facts) <= used, "特征表须引用已绑定素材")
    for name, fields in facts.items():
        check(isinstance(fields, dict) and fields and all(named(k) and named(v)
              for k, v in fields.items()), f"{name} 特征须为非空文本键值")
    findings = []
    for ident, job in jobs.items():
        by_field = {}
        for tag, name in job["bindings"].items():
            for field, value in facts.get(name, {}).items():
                by_field.setdefault(field, {})[f"{tag}/{name}"] = value
        for field, values in by_field.items():
            if len(set(values.values())) > 1:
                findings.append({"job": ident, "field": field, "values": values})
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--facts", type=Path)
    args = parser.parse_args()
    current = snapshot(args.record)
    report = {"jobs": len(current["jobs"]), "scope": "仅核对绑定记录、文件内容和人工标注。远端 ID 不验内容。"}
    if args.baseline:
        report["changes"] = compare(read(args.baseline), current)
    if args.facts:
        report["conflicts"] = conflicts(current, read(args.facts))
    if args.save:
        with args.save.open("x", encoding="utf-8") as out:
            json.dump(current, out, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if report.get("changes") or report.get("conflicts") else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
        sys.exit(f"输入复核失败，{exc}")
