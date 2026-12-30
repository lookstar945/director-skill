# 先排要拍的版本

托管制作有原稿、指定模式、影片有已定角色或多人戏时交 spine 与 [experience](experience.md)。新工程 source_text 存原稿，brief 存委托。旧工程获准回到 scope 或 story 可用 reopen_direction 一次性补录缺稿，不覆盖原件。参见[排演示例](story-map-example.md)。只剪现成媒体按实片排，不虚构生成记录。

## 原稿存档与改编

先在“剧本”按放映顺序写可见动作，“原稿与修订”交代取舍。人物戏看谁的选择改变结果，纯视觉看形态和节奏如何升级。按[时代与人物](period-life.md#托管交接)写 context。纯视觉可用 `{"mode":"无时地人物","reason":"无年代和人物的纸张折叠试验"}`。

- **新工程 creative**　保留事实和锁定项，允许省略、合并、倒序、另编。例 `{"text":"他走过走廊。","to":[],"omit":"脚步声提前带入门内，省去赶路"}`。省略段不带 quotes 或 merge，不可全篇省略。程序只查字面锁定，语义另核。没有 source_text 可用 parts=[]，不抄 brief，免填 added。
- **faithful 和无此字段的旧工程**　完整映射原文，无 source_text 时用 brief。整段复用已有拍时用 merge 说明多项信息如何成立。不得将整篇挂在一句概括上。

## 剧本阶段按需补支撑

spine 有四个基础字段。

- parts 按原文顺序逐段填 {text,to:[拍ID],quotes:[指定原句]}。有原文时 text 拼接与原文一致，含空白标点。to 可以多对多。指定原句放进相应拍的 proof，无指定可省 quotes。映射外的新增拍用 added 写意图。
- world 是开场状态的非空键值表，值为文字。可用尺度、介质、位置、物件持有者或谁知道什么。
- relations 是 {pair:[人名,人名],link,origin,at:拍ID,signal:该拍表演原词} 列表。写明关系和依据，单人或无人用 []。人物在 context.people 登记跨镜识别点 look，全片不入画者写 offscreen 原因。
- beats 按放映顺序，每拍填 id、seconds、view、proof（剧本中的短动作或台词原词）、bridge（除首拍外的接点）、need（按素材 ID 列可见特征）。无素材时旧版与 faithful 写 no_asset，creative 可省。business 按人名摘 proof 中的表演，包括有意静止。声音另核 mouth 与声源。

依赖用 after 数组，expect 写前态，change 写改变值，cause 取 proof 里的原因。together 是位置键组列表，接触时同地。要读清的反应写 min_time 秒。多线才加 lanes 和 carry_lane，例如 `"lanes":{"现实":["今衣"],"梦":["旧衣"]},"carry_lane":"现实"`。分线键在 world 有初值且只属一线，逐拍写 lane 与本线全部受控键的 expect。共享事实放在线外，不跨线读写或接触。末态沿用指定线和共享状态。剪辑按拍对应 lane，见[核对](directing-checks.md)。

## 先看文字成片，再核实物

按时间连读视点、动作、声音与接点。遮掉解释，能否读出关键改变？核对锁定项、有意省略、提前泄底和接戏。rehearsal.parts 是原文段号，enter、leave 只列本拍相关状态。桥接句 bridge 写短，放在承接镜的 continuity 内。只在约定的 checkpoints 请用户审定。

design.assets 和实际制图正文逐项包含 need 的可见短语，角色还保留 look。让材质、磨损、尺寸、手能否抓握、窗口视线和现场光真实支持动作。结合 [scene-color](scene-color.md) 与实图逐项写 checks_seen、usable_for。只用所需且已验的参考。正式 shots 每段以 story_beats 列表写 {id,beat:段内表演拍序号,shot:逐镜正文镜号}，均从 1 起。每拍一次。V2 改写时用 [screen](production-v2.md) 让 action 与对应镜号的生成正文共用新的镜内动作。未改写和旧工程沿用剧本动作原词。只借构图或光色，人物与道具特征仍写进 action 或 camera 及该镜正文。跨段接上末态。镜内换装时，video_mode 选 ends，uses 标首帧与尾帧，分别挂入场和收势造型。

V2 先看画面。局部特写可在对应 story_beats 条目加 visible_look={人名:画内的一项完整特征}，从此人 look 按逗号或分号分出的短语中摘录。无对应角色图时把它写在该镜，多人画面在同一句点明归属或写在其 business 里。未指定的角色仍保留全套特征，可分写在本人的同一段表演里。角色底图保留完整 look。

plan 可省 direction 由插件派生。自填时世界初态、证据、动作和次序须相符。实际生成效果另验。逐拍看视频填 story_seen，span 为源片实测秒区间，seen 写实际动作和反应，漏演拒收。edit 沿用实测区间，另有非剧情拍时补全 observed_spans，逐一核剪后事件、净时长和放映次序。成片仍须连看，检查跳轴、声桥、意图误读。结构核对无法证明语义、表演或实物为真。退回最早失真的一层，禁止改原稿去迁就坏素材。

方法参考 [Script Structural Breakdown 的原文对应思路](https://github.com/zhangzhangco/script-structural-breakdown-skill/blob/main/SKILL.md) 与[结构校验边界](https://github.com/zhangzhangco/script-structural-breakdown-skill/blob/main/scripts/validate_output.py)。本地沿用现有导演任务、验收和剪辑，不依赖外部程序。
