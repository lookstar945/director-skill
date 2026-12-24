# 离线工具与输入

固定计划检查用本页。多候选、动态遮挡与实际效果实验见[实测与取舍](field-tests.md)。按风险选用，用户只要构思或文本就留在稿内。不为普通镜头补造记录。命令相对于技能根目录。结果由调用者放入项目目录。无提交、无改写原片。工具核声明或实测信号，不承诺一次生成成功。

- 实图和实片按[分组对照](design-tools.md)看。多机位用 spacecheck，双人递物用 [Blender 动态示例](../scripts/handoff.py)。需要不同动作时重设运动学，不把人偶当最终表演。
- 时长或揭晓先后存疑，用[排练页](director-review.md)和下面的 reveal。真实声光用[声光短窗](vfx-review.md)结合原速回看、听音。
- 已有工程的主检查仍走 [engine](engine.md)。下面四个命令是独立的校对工具，输入不是 director.json。若输出冲突，先追到实际原稿、提交稿与源文件。不可用虚构观察去填通过。

运行 python scripts/workshop.py 操作名 项目文件.json 。数据使用 UTF-8。退出码 0 表示本次检查未发现声明问题，1 是待复核，2 是输入缺失或无法安排。可用示例如下。

### identity

每个视图按人物本人左右填写可见部位及实际观察。下例会指出肩饰冲突。保留指定的正确面，在下游只用已核范围。

```json
{"master":{"肩饰":"左"},"views":[{"name":"近像","visible":["肩饰"],"seen":{"肩饰":"右"}}]}
```

### reveal

按放映时间秒登记各方最早得知的证据，window 是允许知情的区间。可选 response 是反应起止，minimum 是本次要保的净时长。

```json
{"cues":[{"who":"观众","fact":"真相","at":6}],"checks":[{"who":"观众","fact":"真相","window":[5,7],"response":[6.2,7.5],"minimum":1}]}
```

### allocate

预算用同币种十进制金额。held 是余额尚未扣掉的在途费用，reserve 是不动用的额度。durations 列可选档，也可填 max_seconds 和可选 min_seconds。与 integer 同时出现时取交集。按条与按秒费用相加，只计一项时另一项写零。needs 与 verified 用一致的已核实标签，仅在候选质量已达标时比较成本。每段含剪余，不能把一条自动拆成几次。详见[入口限制](model-transfer.md)。

```json
{"wallets":{"A":{"balance":"6.40","held":0,"reserve":"3.20"}},"routes":[{"name":"离线例","wallet":"A","per_job":"3.20","per_second":0,"verified":["首帧"],"durations":[5,10]}],"shots":[{"id":"01","seconds":8,"needs":["首帧"]}]}
```

### coverage

只核从零开始的原速连续硬切。clips 的 at 依次是原片入、出、成片入、出，protect 是需要查的原片入、出。出点均不含该帧。允许 2 毫秒小数舍入。画面替换、配音和多次使用另查。保护事件的 id 保持唯一。

```json
{"clips":[{"source":"B","at":[1,5,0,4]}],"protect":[{"id":"手离开","source":"B","at":[3,4.5]}]}
```

