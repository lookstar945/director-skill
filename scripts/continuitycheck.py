"""Validate declared character transitions in story order, independently per thread."""
import json
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fieldmap(value):
    return isinstance(value, dict) and all(
        isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
        for k, v in value.items())


def check(rows):
    require(isinstance(rows, list) and rows, "需要非空记录数组")
    last, history = {}, {}
    for i, r in enumerate(rows, 1):
        require(isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k].strip()
                for k in ("id", "actor", "line")), f"第{i}条缺 id/actor/line")
        key = r["actor"], r["line"]
        name = r["id"]
        require(name not in history, name + " 重复 id")
        allowed = {"id", "actor", "line", "why", "set"}
        if key not in last:
            allowed.update(("start", "recall"))
            require(fieldmap(r.get("start")) and r["start"], name + " 缺少起始状态")
            state = r["start"].copy()
            recall = r.get("recall", {})
            require(isinstance(recall, dict), name + " recall 格式错误")
            for source, fields in recall.items():
                require(isinstance(source, str) and source in history and
                        history[source][0] == key[0], name + " 经历来源不存在或角色不符")
                require(isinstance(fields, list) and fields, name + " 未指定继承项")
                for k in fields:
                    require(isinstance(k, str) and k in history[source][1] and
                            k not in state, name + " 来源缺项或重复赋值 " + str(k))
                    state[k] = history[source][1][k]
        else:
            allowed.update(("prev", "expect"))
            require(r.get("prev") == last[key], name + " 应接 " + last[key])
            state = history[last[key]][1].copy()
            require(fieldmap(r.get("expect")) and r["expect"], name + " 缺入镜核对项")
            for k, v in r["expect"].items():
                require(state.get(k) == v, f"{name} {k} 上次为 {state.get(k, '未知')}，本次为 {v}")
        require(not set(r) - allowed, name + " 非法字段 " + str(set(r) - allowed))
        change = r.get("set", {})
        require(fieldmap(change), name + " set 格式错误")
        if change:
            require(isinstance(r.get("why"), str) and r["why"].strip(), name + " 缺变化依据")
        state.update(change)
        last[key] = name
        history[name] = key[0], state
    return history


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("python continuitycheck.py 场记.json")
    try:
        result = check(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
    print(f"已核对 {len(result)} 条申报状态，仍需核对原稿与实片")
