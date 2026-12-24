# 该切时切，该等时等

短稿先用第一节。实剪从实片取依据。只在需要处理多候选、严格时长、跨剪点台词或多版比较时再读工具。所有例子里的帧数只适用于例中表演。

## 1　把时间让给发生变化的人或物

先写下这一段结束后观众多知道了什么、最想看谁。看清一项就试着抽走它后面的重复信息。涉及转念时，找出最后一个字、触点或视线，跟到判断真正改变的一刻。给下一场开门的应当是这个变化。有时候最有力的是还没发生的动作，比如母亲抬手却没敢碰儿子。

- **压缩**。重复走路、再次报地名、反打复述同一信息，试删中间一整段。保留走向、重要障碍、谁握住了道具、到达的证据。若只剩“大家都到了”，把第一次改变关系的动作放回来。预算不够先删可交换的说明和重复奇观。硬上限仍装不下时指出缺几秒或哪条证据，没有授权不删指定情节。
- **等**。先找刺激最早能被听懂的瞬间，再看听者的第一处变化、试探、落定。语义在尾字才成立，别让听者先哭。镜头可以早到，让观众亲眼看到他从没听懂到听懂。人物迟疑时观察手、呼吸、眼神或背景人物停下的工作。等到变化完成，再看多留的画面是否还在推进。若没人说话但手还在靠近，别用去静音自动压掉。需要换场时先在上一镜留下决定，或让最后一点声音跟到下一镜。
- **抢**。喜剧给误读一个成立的机会，把最强揭示留在一次动作或一句话。可切到旁观者憋笑，也可在下一句解释笑点前立刻走。惊吓可以在预期快要落空时打破静默。动作戏把冲量、落点、受力分开看，跨两机位只打中一次。若观众要停下来猜谁击中了谁，优先还原空间。巨物或特效奇观要等波及物响应，尤其查淡出是否吞掉最后一截轨迹。
- **非人物**。教学等手松开、结果稳定到能辨认。产品演示保留一次完整操作和可核结果。纪实采访可用环境画面覆盖删接，不能调换问答含义或挪用无关表情。MV 先核歌词、乐句和动作峰值，允许重拍时画面不切。抽象动画可以用轮廓断开、负形闭合代替反应。单镜用景内调度、声音切入和焦点转移，复刻先量原作，用户未要求改节奏就保留。
- **接**。先取一个干净直切当基准。用上一人尾音压在听者画面上是 L 切，先听见下场声音再看到它是 J 切。只给愿意提前透露的信息做 J 切。重逢若先听到孩子的声音，先核是否破坏身份揭示。记清混合原轨里的房间底声也会一起切。跨时空可让上一镜旋转的车轮接下一镜相似的碗沿，先由特有的摩擦声变成筷子刮碗声，再用新场景独有的物件落地。检查形状、运动方向、亮度、声音归属和第一眼能否看懂时空。角色错位、手上物件复原、背景闯入先换片或换点，叠化会同时暴露两张图。

对拿不准的关键处，内部做一次单变量比较，例如同一声音，画面分别切在重词之前与之后。原速听看、静音看动作、只听声尾，最后连前后语境看一遍。交代选哪个、为什么、牺牲什么。用户只要一版时交选中版。参考[同声异剪](../examples/32-cutbeats.md)。

## 2　候选选镜，按源帧

[候选表](../assets/cutbeats.json)沿用 [sequence](../scripts/sequence.py) 的 select。只适用于统一帧率、原速、硬切。运行下列命令，第二条只验算，不需要示例媒体。用 UTF-8 保存重定向输出。

    python scripts/sequence.py select assets/cutbeats.json > choice.json
    python scripts/cutbeats.py choice.json

给候选表顶层加 gap_frames 开启。每个候选的 marks 对应其 events，值为 [picture 或 native, 源起帧, 源止帧]。区间左闭右开。候选剪掉事件任一部分即淘汰。gap_frames 每项为 [前项, 后项, 最短帧, 最长帧]。按成片计算后项开始减前项结束。负值允许在前项内部开始，仍须遵守起始顺序。只限定下界时用 null 作为上界。没有间隔限制但需要传递事件时用空列表。上限、事件、顺序、状态、时机都满足后才按自定取舍分选。没有解时先查哪个核心动作被剪掉，再谈换候选。结果 verified 仍为 false。

## 3　时间轴与审片，按秒

在独立 roughcut 计划顶层或制片工程的 edit 内选填 rhythm。选镜输出已把帧换算为秒。既有 keep 保护完整画面，protect 保护实际使用的同期声，允许包含跨画面切点的部分。两者各守自己的轨。生成段既有不可裁表演和剧情锁仍生效。若原拍需全程看见发话人，不能借声音延伸绕过画面保护。

- marks 按事件名填 clip、track、src。clip 是时间轴段 id，src 是该文件内的秒区间。picture 排除叠化遮盖段，native 用真实声桥范围且避开交叉淡化，纳入对白避让和配乐压低。voice 指独立人声，music 指配乐源区间，不保证淡入段听得清。一个事件只登记一次，需保护多轨时分名。保护本身不验证说话人。
- gaps 用同样的前后关系，单位换成秒。要验证听者有无抢答，把触发词单列，不拿整句起点代替。间隔表示两个标志之间经过的放映时间，期间可以有别的动作或话语。要求真正无对白时用 [cutreview](../scripts/cutreview.py) 的 lines、hold 和 --heard 独立核实，禁配乐用 no_score。
- exclude 每项填 clip、track、src、why。clip 用一条还在时间轴内的段定位源文件，track 选 picture、audio 或 both。该文件在其他段重用、声桥带回、叠化露出或用作独立声音也会查。仅认同一文件路径，转码副本、裁幅、遮挡和刻意处理后的素材另核。

    python scripts/cutbeats.py A.json --compare B.json --media
    python scripts/roughcut.py B.json --render B
    python scripts/cutreview.py B/plan.json B/review.mp4 --sheets B-check

[cutbeats](../scripts/cutbeats.py) 比较两份独立剪辑计划。--media 要求已核来源及实际时长。at 是预计成片区间，margin 是单个标记距当前可用边缘的秒数，不能当作整镜可删长度。change 按同名事件报告变化，名称相同仍须核实实际内容。cutreview 把标记两端加入导出抽查，planned_rhythm 仍是计划值。变速、倒放、不同起点的声画或复杂叠话要另按真实时间映射复核。合成优先使用显式 CINE_FFMPEG。未指定时先检查默认 FFmpeg，能力不足时才尝试当前 Python 环境已安装的 imageio-ffmpeg，不自动下载。仍需 ffprobe。

## 参考

[drama-skills 剪辑指南](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-edit/references/editing-guide.md) 和[工具](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-edit/scripts/edit_tool.py)用于对照可用区间、删重和听者反应。[editing-montage](https://github.com/calesthio/generative-media-skills/blob/main/skills/production/post-production/editing-montage/SKILL.md)与 [cut-list](https://github.com/Benitoow/cinema-skills/blob/main/skills/cut-list/SKILL.md)用于对照声画分切和总长取舍。[rea-video](https://github.com/JuneYaooo/rea-video)用于对照逐镜观察与复刻。沿用本机时间轴和源时钟，自行实现，不依赖外部脚本。
