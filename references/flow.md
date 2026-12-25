# 从观众要看懂什么，到最后一帧

短剧单集与独立短片用[短叙事路径](shortform.md)复用下文的 flow 和成片观察窗。

## 七个交接点

每个关键要求写一次，让下一环节接到一个能用的决定。优先处理丢掉会改变作品含义、身份、因果或观看体验的几处。创作时在稿内完成，短委托直接交付需要的内容。正式工程可按下文联查。检查失败先修最早丢信息的位置，保留仍有效的素材。

1. **定任务。** 用一句话排演观众看前和看后的区别。把原句、事实、节奏、画幅、授权和能变的部分分开。混合片按段落指定主任务和转场触发。纪实再现和实录分开，实验片可只追踪感知变化。复刻分开记录直接观察、推测和主动替换。先定交付是连续影片、分支、循环、素材还是纯文字。
   - 按[任务执行](production.md)核授权、预算、语种、画幅、声画能力与本次时长。已有素材和发布场合优先，无依据才暂按中文、横屏 16:9 估排。默认不加额外字幕、片名或界面，独立视频不加背景配乐。保留剧情内文字、获准使用的现有音乐和用户要求的静音。未指定平台且确需生成时才查[本机偏好](local-entry.md)，调用时仅用必要配置，不泄露凭据。
2. **写能被看见或听见的变化。** 从改变判断的瞬间向前找铺垫，向后留出反应或读清。试删这一镜，若信息没变可压缩。若迟疑消失、笑点提前、因果倒置或读不清，先恢复决定性的间隔。剧情用人物知情与行动，教学用操作前后，广告用条件和证明，纪实保留话语上下文，纯视觉用形态和节律。跨线的道具、知识、光源、画面方向分别承接。
3. **定造型与空间。** 先想出两个剪影、重心或材质相反的方案，用同一个近景和远景在脑内试拍，选最能支撑变化的一套。角色从轮廓比例、眉眼骨相关系、衣料受力和动作习惯选特征。物件指定受力点、材料截面和使用痕迹。场景把入口、可走区、主光与远近关系画明白。视频角色需要跨镜定形时用中性四视图，关键场景测试光色、遮挡与姿态。只借参考图中指定的因素，将不可丢的结构落到 design 或真实附件。不要为测试默认额外生图。
   - 受伤、换装、道具损毁、丢落或换手影响后镜时，按[人物与物件连续性](entity-handoff.md)核对造型、身体能力和物件去向。地形破坏、布景改变或光源熄灭会影响后镜时，按[场景变化与回场](scene-handoff.md)更新参考、分镜和剪辑。人物、道具、场景之间的大小影响辨认、接触、通行或构图时，先读[素材比例与跨镜继承](size-continuity.md)。新增参考和关键帧从零张起，只有明确委托、真实入口硬性要求或无法替代的识别、结构、比例与构图风险才补。跨龄派生真实传入确认母图。已有同一素材只记录一次，按实际使用版本查[绑定](../scripts/bindcheck.py)与[变更](../scripts/inputreview.py)。
4. **落实到镜头。** 按[逐镜创作标准](video-prompt.md#逐镜创作标准)写到每一镜。 将变化写进逐镜动作，分配先看哪里、谁做什么、谁能看到并反应、如何结束。切回同一地点先继承上一状态。材质决定运动和特效受体。声音写出声源、出入点、空间距离和留白，明确画内、画外、原声或后配。真正无声的作品把节拍落在可见动作上。估读和手部动作先占时间，剩余空间再给移动、转场或气氛。拿极短或极长的入口复排一次，拆在可承接的静止或动作结果处。
   - 时间线切换无把握时分线生成，按原顺序剪。除续写、编辑或必要依赖，各条用开拍前可得依据。按[入口适配](model-transfer.md)从母稿导出交付稿，必要时核[排时与发声](../scripts/segmentreview.py)。同版导出逐字对照，跨入口核原句、事件与绑定。
5. **查实际提交。** 先用当前模型、模式、时长、参考槽和提示词格式编译。按最终请求核原句、附件和镜内证据。容量不足先舍冗余形容词和次要动作。文本入口重述可见结构，不假装带图。只在授权范围内提交。收片按真实版次核动作、眼神、口型、比例、声线和媒介笔触，记录可用区间及禁用段。看到错误先查提交稿和绑定，再查输出。
   - [命令行](../scripts/director.py)和[本机工具](../scripts/director_mcp.py)共用一个工程。按[双线示例](../assets/production.json)把制作决定写进计划。复杂叙事按[原稿映射示例](../assets/storylink.json)用[剧情核对](../scripts/storyproof.py)、[原稿映射](../scripts/storylink.py)和[对白扫描](../scripts/beatgaps.py)。[编排器](../scripts/production_plan.py)核容量和依赖。通过[适配器](../scripts/providers.py)取回实片再验收。
6. **剪接。** 按实测源时间更新采用段与节奏标记。事件、原声和成片各有自己的钟。用前置声、相同动作或形状完成转场时查遮挡和声尾。切点前后按正常速度看片，再逐帧看异常。跨类型转段保留一个识别线索，隔离不能跨过去的事实、角色和媒介特性。只在剪辑无法修复时评估补拍。
   - 按[剪辑计划](rough-cut.md)核[原片时间码](../scripts/sourceview.py)。涉及创意精剪时读[创意剪辑与音乐](creative-edit.md)，按剧情选择静默、环境声、可用现有音乐或受托生成的音乐。需要动态选曲且允许配乐时按[动态榜单与精剪](auto-score.md)刷新音乐榜元数据、比对获准音源和选段。按需[筛乐段](../scripts/musicprobe.py)，用[时间轴](../scripts/roughcut.py)与[声画处理](../scripts/editfx.py)保护原声、动作和表演。
7. **验收。** 先独立看成片，再对照目标与参考。记录发生了什么、对观看有何影响、为什么留或修。复看首尾、接缝、真实交付画幅与音轨。版本对不上重新定位受影响的项，别沿用过期结论。只报告实际做过的验证。
   - 跨版本查[终验与版本对照](final-conform.md)，按疑点查[交付与修复](quality-control.md)。用[导出复核](../scripts/cutreview.py)辅助核对成片。交付即结束，不再安排例行复盘。

## 陌生媒介与混合段落

从样例里找一个近景、一处空间关系、一个变化过程。只有静图时运动规律暂作假设。拆开形、表面、光色、时间、声音，逐项确定谁主导。用同一规则换一个物体试写，再试一个极端动作。如果效果只能靠照搬原主体、服饰或布景维持，继续提炼。只在段落交界约定共用特征及变化的确切时刻。

| 任务 | 先定、后接 | 特别查 |
| --- | --- | --- |
| 访谈转木刻再现 | 访谈停在手指敲桌，木刻以同处白缺口起，保留原话和环境底声。再现标明性质 | 刻线可抖，时间、说话人、推测语气不可改 |
| 服饰展示转水墨 | 裙摆斜裁线停在脚踝，墨缘顺同一弧线洇开。真实质地在转场前读完 | 水墨只承接轮廓，不证明面料性能 |
| 巨兽与剪纸城 | 先用同高屋檐作尺，足尖遮住两座屋顶，纸楼依接触顺序倒伏 | 保留折痕、投影和倒伏后的空缺，避免整层场景缩放 |
| 软件录屏与平面动效 | 真界面执行并展示结果，再在局部动效解释原因 | 交互顺序和数值有实证。光标与讲解错峰，保留读取时间 |
| 抽象循环或互动 | 线条过边界时保持速度、线宽与出入方向。分支共用入口，各自验证终态 | 将尾首连播两遍。分支逐条排时间线，不把互斥结局串成一条 |

## 同一计划内的可选 flow

看[蓝晒纸雕示例](../assets/flow.json)。项目顶层 flow 按复核目标命名。剧情、产品、实验、参考片都可用同一结构。它只处理登记的关键要求。没有媒体时不填虚构时间、实测或通过记录。仅做资产设计沿用 design 与 treatment。

- 先写 job、keep、change，分别是最终出镜或出声任务、必须保留的效果、明确允许的差异。生成任务加 cue，填实际正文原文或已有的 {{design:名称}}、{{look}}。有指定素材时用 inputs 列任务名，沿真实 refs 追溯，等待关系不算传图。需要精确到某一槽时配合 treatment.sources.slot。
- 需要定位合生镜头就填 shot，指向 shotmap 中的镜号，正文短句须在该镜内。若 shotmap.source 只有一处原文指向该镜，省略 cue 即自动复用该条 proof。beat 为从 1 开始的表演拍号，限制采用时间，不等于镜号。已有文件不用 cue、shot、beat，可用 src 独立记下源片观察边界。track 默认 picture，同期声用 native，独立人声用 voice，已有音乐轨用 music。声画不同步时分列两个目标。
- 还没有 edit 时只查前端。加 edit 后每项目标给 mark 指向 edit.rhythm.marks，有 shot 的还要提供 inspection.uses 对应实测采用段。用 edit.observed_spans 修订生成拍的实际区间。要保住最短停顿，用 rhythm.gaps。要保住不可裁切的完整动作，用 clips[].keep。src 限定观察位置，不能代替整段保护。
- 可加 reference，与[终验](final-conform.md)同结构。编译时在副本里生成 inspection.targets 与 conform，已有同名规则须一致。不把自动展开结果写回原计划。实际复核走 critique.py --init、finish、export。变更目标会重开终验，未改的素材可以复用。只有结构和位置能自动核对，观众能否感受到仍须观看和听辨。
- 指定成片完全不含音轨时设 edit.video_only 为 true，不添人声、乐段、原声保护、声桥、实听稿或分轨。music_mode 为 off 仅关闭配乐，保留现场声。纯画面对外另交源素材时原片可能仍含声音。
- 运行 python scripts/studio.py assets/flow.json 追踪.html 或 MCP inspect_storyboard 查看对应关系。python scripts/conform.py assets/flow.json 输出时间窗。跨模型用 transfercheck.py 比较同名目标、拍序与展开后的逐镜证据，不等于验证模型输出。

## 本轮依据

借鉴 [drama-skills 的评审尺度](https://github.com/zenstory-ai/drama-skills/blob/main/evaluations/content-quality-rubric.md)区分硬约束和创作判断，[rea-video](https://github.com/JuneYaooo/rea-video)分离观察和推断，[PR 到视频](https://github.com/langchain-ai/design-agent/blob/main/skills/pr-to-video/SKILL.md)从真实产物找证明，[动效导演](https://github.com/geekjourneyx/hyperframes-motion-director/blob/main/skills/hyperframes-motion-director/SKILL.md)复用界面状态，[分镜设计](https://github.com/TateZhouSiu/create-storyboard-skill/blob/main/skills/create-storyboard/SKILL.md)保持跨组设定。只借方法，未移植外部代码。固定节拍、强制镜数或工具依赖会限制跨媒介使用，保留为具体项目决定。

按需查[flow 目标的可选 stage 与实际剪入校验](staging.md)。

### 入口与复核的维护依据

[ZenStory 路由](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama/SKILL.md)与[剪辑职责](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-edit/SKILL.md)（MIT）按委托切入、区分纸面检查和实片验收。沿用本地单一工程与七个交接点，省去平行文档和额外服务。[Anthropic 技能设计](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md)和[评测汇总](https://github.com/anthropics/skills/blob/main/skills/skill-creator/scripts/aggregate_benchmark.py)（Apache 2.0）用于按需加载和分组回归。用 test_workflow.py 分开核对调用次数、请求稳定性、分级与跨题材路径。入口字符数与编译次数可测，不能直接换算成生成质量或费用。
