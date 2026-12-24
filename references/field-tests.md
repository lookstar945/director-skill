# 实测与取舍

只在有对应证据或需要比较决策时使用。纯文本创作在稿内走对照，不为填表编造观察。默认不上传、不生成订单。可执行示例中的人物、价格、权重、机位都是局部假设，不能作为默认值套用。

| 决策 | 取证与动作 | 结果如何处理 |
| --- | --- | --- |
| 身份服装和空间参考 | [分用途比对](asset-design.md)，按实际可见部分登记。单件既定左右用 workshop identity，多视图及不同用途用 sequence art | 冲突记录具体视图和字段，裁剪或重做需要权限。未隔离的拼版不直接送首帧 |
| 剧本改编 | [表演推进](story-direction.md)，同时查看镜头内行动与画外知情。[分线案例](../assets/parallel-story.json) | 让脚本检查显式继承，再读真实正文。人物的潜台词不由字段推断 |
| 空间 | [静态机位、递物、动态视线](design-tools.md) | 先测视线再看动作。视线畅通不证明演员已发现目标 |
| 交锋与持续法术 | [实片接点与时间](contact-review.md) | 标出可见、遮挡、缺失和偏差，不按整段分数掩盖丢招 |
| 视效与声音 | [光效实验与混音](vfx-review.md) | 分别查看光源、受光、倒影、遮挡和实听。程序示意不代替实片质检 |
| 选模型和分段 | [先核入口再排段](model-transfer.md)，[演练文件](../assets/route-study.json) | 已定段按 workshop allocate 比价，未定段才用 sequence plan。都不提交生成 |
| 自主剪辑 | [原片取舍](creative-edit.md)，[候选示例](../assets/edit-study.json) | 输出未核验计划，按选段回看和实听后才进入 roughcut。已定剪辑不重选，按 workshop coverage 与 cutreview 核对 |

命令从技能根目录运行，python scripts/sequence.py 操作名 文件.json 。检查发现问题退出 1，输入有误或无解退出 2，成功为 0。文件和输出都使用 UTF-8。工具依赖人对内容的观察，不能自动判断审美、领取任务或批准素材。

### art

每条用途可填 proof。默认 combined 允许多面互补，只适用于汇总设定。要求某一面能同时看到脸和扣件时用 together，要求每面都有相同标志时用 each。冲突仍报错，未看到的特征从 seen 省略。用途要求单帧时还须 single 和真实的单幅来源。不同时间或状态分资产，勿把开门前后当成同一静态物。

下例仅测角色正面能否看见钥匙。若有多面，未指定 views 时核整板。只取部分面时 isolated 必须对应真实隔离过的区域。single 表示是否确实需要单帧及该面是否满足单帧用途。need 是要求，seen 是独立观察。看不清不填，缺失不能代替核准。

```json
{"assets":[{"id":"人","views":[{"id":"正","single":true,"seen":{"钥匙":"左腰"}}]}],"uses":[{"id":"出门","asset":"人","single":true,"need":{"钥匙":"左腰"}}]}
```

### story

可选 unaware 与 requires 使用相同写法，在本拍开始前核谁还不该知道。拍末 learn 后才计入下一拍。逐镜正文的首揭、回收与并行估时看[叙事排练](storypass.md)。

按放映顺序输入。lanes 是各时空初态，before 在拍前核对，after 在拍后写回。visible、business 和 absent 分别是画内角色、这些角色各自可见的行动或有意静止、画内禁入者。画外行动在 change 或 hold 中说明。learn 是本拍末尾新得知的事实，requires 是本拍开始前应知的事实，观众也单独登记。links 是起因和回收的编号对。minimum 是本次最少净时间，change 与 hold 至少有一项说明信息变化或留白意图。分线角色同名时用不同阶段标识。复查台词逐字锁定另走原有 storyproof。

### plan

见[按风险排段](model-transfer.md)。输出路线、档位、参考集合、费用和排序依据。不可把不同量表的风险总数当成概率比较。价格变更、账号在途更新、目标模式换代后重新计算。SDK 字段快照仅供回归测试。

### select

输入同帧率、原速、画面与声音已同步的候选，limit 为秒，frames 和 keep 均为源片整数帧左闭右开。每个阶段选一段，optional 可跳过。reject 记录不能采用的原因，keep 标必留的动作或声音。可用 before 和 after 表示候选之间的状态。order 中每一项必须按序出现一次，对应候选 events。value 是根据实际内容标注的各项价值，weights 是本次取舍，程序求总加权值最高的完整组合。每个源时钟只许向前走，同源不同混音文件用相同 source。回忆倒叙、叠化、变速和刻意重复改走[正式剪辑](rough-cut.md)。文件路径相对输出计划所在目录。用示例仅输出决策，渲染必须换成真实已检媒体。

```text
python scripts/sequence.py story assets/parallel-story.json
python scripts/sequence.py plan assets/route-study.json
python scripts/sequence.py select assets/edit-study.json
```

多候选选镜、停顿判断、声桥余量、同景轻调和成片复核见[实片试剪](cut-variants.md)。MCP compare_cuts 可离线比较方案，不写入工程。
