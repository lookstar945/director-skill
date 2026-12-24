"""Opt-in outcome and persistent consequence checks for named ensemble exchanges."""
from roughcut import label, require


def validate(rules, chains, shots, bodies):
    require(isinstance(rules, dict) and rules, "impacts 须按交锋编号登记")
    for tag, rule in rules.items():
        require(tag in chains and isinstance(rule, dict), str(tag)+" 未找到交锋或落点声明")
        chain = chains[tag]
        mi, meet = chain[-2]
        ri, result = chain[-1]
        intended = meet["to"]
        mode = meet["outcome"]
        why = tag+" "+shots[mi]["id"]+"→"+shots[ri]["id"]+" "
        require(rule.get("outcome") == mode, why+" 排演与导演预期结果不符")
        receiver = rule.get("receiver")
        protected = rule.get("protect", {})
        require(isinstance(protected, dict) and all(label(k) and label(v) for k,v in protected.items()),
                why+" 保护对象须对应状态名")
        require(label(receiver) and receiver not in protected, why+" 落点无效或误中保护对象")
        if mode == "hit":
            require(receiver == intended, why+" 正中须落在接招者")
        elif mode in ("redirect","block"):
            require(receiver not in (intended,"空处","消散"), why+" 须标出实际承力物或改道终点")
        else:
            require(receiver == {"dodge":"空处","cancel":"消散"}[mode] and "damage" not in rule,
                    why+" 落空或抵消不得附命中破坏")
        last = (-1,0)

        def mark(i, text, field):
            nonlocal last
            body = bodies[shots[i]["id"]]
            require(label(text) and body.count(text)==1, why+field+" 缺唯一正文依据")
            pos = body.index(text)
            require((i,pos)>=last, why+field+" 与正文先后矛盾")
            last = (i,pos+len(text))

        for i,event in chain[:-1]:
            mark(i,event["proof"],event["phase"])
        if mode == "redirect":
            via = rule.get("via")
            where = rule.get("via_shot",shots[ri]["id"])
            require(where in (shots[mi]["id"],shots[ri]["id"]),why+" 改道须在接招或结果镜")
            mark(mi if where==shots[mi]["id"] else ri,via,"改道路径")
        s = shots[ri]
        mark(ri,result["proof"],"result")
        require(receiver in result["proof"],why+" 结果原句未点明落点 "+receiver)
        if mode in ("hit","block","redirect"):
            require(receiver in s.get("visible",[]),why+" 落点未入画")
        for actor,state in protected.items():
            for shot in shots[mi:ri+1]:
                if shot["lane"]!=s["lane"]:
                    continue
                if shot is shots[mi] or shot is s:
                    require(actor in shot.get("visible",[]) and label(shot.get("before",{}).get(state)),
                            why+" 保护对象缺现场或前态 "+actor)
                require(state not in shot.get("after",{}) and actor not in shot.get("damage",{}),
                        why+" 保护对象受损或状态被改 "+actor)
        if mode in ("cancel","dodge"):
            require(all(intended not in shot.get("damage",{}) for shot in shots[mi:ri+1]
                        if shot["lane"]==s["lane"]),why+" 落空或抵消仍登记对手受损")
        if "damage" in rule:
            state = rule["damage"]
            d = s.get("damage",{}).get(receiver)
            require(label(state) and d and d["state"]==state, why+" 落点与破坏记录不符")
            trace=d["trace"]
            require(label(trace),why+" 缺破坏痕迹")
            if trace not in result["proof"]:
                mark(ri,trace,"破坏痕迹")
