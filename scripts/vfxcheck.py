"""Optional continuity checks for declared VFX. Run after storyproof.review."""
from roughcut import label, require


def review(data):
    if "vfx" not in data:
        return
    effects = data["vfx"]
    require(isinstance(effects, dict) and effects and "direction" in data,
            "vfx 需非空实例表与 direction")
    book = data["direction"]
    order = {b["id"]: i for i, b in enumerate(book["beats"])}
    states, leads = set(), set()
    for name, fx in effects.items():
        def check(ok, msg):
            require(ok, str(name) + " · " + msg)
        check(label(name) and isinstance(fx, dict) and
              set(fx) == {"design", "state", "end", "events"}, "实例需 design/state/end/events")
        state, design = fx["state"], fx["design"]
        check(label(state) and state in book["world"] and state not in states, "状态键未知或共用")
        states.add(state)
        check(label(design) and design in data.get("design", {}), "缺造型定义")
        signature = data["design"][design]
        events = fx["events"]
        check(isinstance(events, list) and events and label(fx["end"]), "缺节点或目标收态")
        last, covered = -1, set()
        for e in events:
            check(isinstance(e, dict) and not set(e).difference(
                "at cue light spill focus hit".split()), "未知节点字段")
            at = e.get("at")
            check(label(at) and at in order and order[at] > last, "节点未知、重复或逆序")
            last = order[at]
            b = book["beats"][last]
            covered.add(at)
            proof = b["proof"]
            change = b.get("change", {})
            check(state in b.get("expect", {}), at+" 未声明起态")
            check(signature in data["jobs"][b["asset"]]["prompt"].split("【全局约束】")[0],
                  at+" 源段缺视觉特征 "+signature)
            cue = e.get("cue")
            check(label(cue) and cue in proof, at+" 缺逐镜特效动作或残留证据")
            light = e.get("light")
            check(light in ("local", "none", "view"), at+" 未说明现场发光、无投光或主观显示")
            if light == "local":
                spill = e.get("spill")
                check(label(spill) and spill in proof and spill != cue, at+" 缺受光面变化")
            else:
                check("spill" not in e, at+" 光照模式与现场投光矛盾")
            if "hit" in e:
                hit = e["hit"]
                check(isinstance(hit, dict) and hit, at+" 命中须交代受体")
                for target, response in hit.items():
                    check(target != state and target in b.get("expect", {}) and
                          target in change and change[target] != b["expect"][target] and
                          label(response) and response in proof and response != cue,
                          at+" 受体需独立前后状态和反馈 "+str(target))
            check(isinstance(e.get("focus", False), bool), at+" focus 需布尔值")
            if e.get("focus"):
                slot = (b["asset"], b["beat"])
                check(slot not in leads, at+" 同拍主特效争抢焦点")
                leads.add(slot)
        current = book["world"][state]
        for b in book["beats"]:
            if state in b.get("change", {}):
                check(b["id"] in covered, b["id"]+" 特效状态改变未登记")
                current = b["change"][state]
        check(current == fx["end"], "最终状态不符，实际 "+current)

