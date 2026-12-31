# 工程执行与恢复

## 导演派工

不同宿主共用下表。在技能根目录运行 `python -X utf8 scripts/director.py doctor`，再按 `python -X utf8 scripts/director.py 动作 工程目录 --input 参数.json` 执行。输入用 UTF-8 JSON 对象，CLI 的工程目录替代 MCP 的 name，空参数可省 --input。无文件可用 --input - 读标准输入。脚本路径按 SKILL.md 所在目录解析，工程保存在技能目录外。跨端复工必须指向同一份工程和同一版工具，一次只让一端写入，未知订单先对账。客户端配置见[多端安装](../README.md#多端安装)。

当前 Agent 从任务包读取 required 与 instructions，按需取专项，直接起草核对后提交。需要独立审片时须由真正没看过答案的观察者完成。缺工具、未见附件或额度不足就保留进度，不用外部模型顶替。

**V2 新建工程** 的任务包带 prompt_version=2。[制片交接](production-v2.md)优先于以下旧版措辞及版式约定。story_beats 可以用 screen 改写表演，ground 和 carry 保留在设计、分镜与实物核对中，光色变量按需。其他版本照原协议。

**返修与重接。** 新托管工程将分段任务与本段剧情、人物状态、相邻切点和实际输入绑定。修改局部动作时按最早受影响步骤 reopen，下一次交回沿用未改变的 ID、已有原件、共同设定及有效版次。全局风格、时地、共用排时或参考链变化仍可能影响多段。用 next 确认是否保留原回执，不手改版本或沿用旧授权。上游改版会阻止过时的完成状态和导出。常规中间复核可复用文件属性未变的哈希，重新打开修订、下单、终审和导出会重读上游文件。

审计原则参考 MIT [ZenStory 短剧流程](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama/SKILL.md)、[审稿分工](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-review/SKILL.md)与[项目工具](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama/scripts/project_tool.py)。确定的版本、引用、证据缺失和时间冲突由程序检查。美学、语义和身份识别仍需按实片审定，不运行外部脚本。

回片任务有 identity_checks 时按[逐版本对照](statewatch.md#角色与战损局部对照)交 identity_seen。inspect_media 的 cast_check 可选，只读取原件并返回数值与复看片段，不代替实见。

连续短剧新集用 previous 指定同一制作目录里已终验的上一集工程名。carry_in 给出上集版本、人物识别点、身份母图索引和登记过的末态。按[角色与物件接戏](entity-handoff.md)校验。缺原件或版本已变时先核实，明确改版后回退 scope 或 story 重新读取。独立短片不传。旧工程没有的证据不能补猜。

新工程默认 mode=auto，由导演决定叙事、感知或两者结合，也可明确用 story、sensory 或 hybrid。adaptation 默认 creative，忠实还原和纪实用 faithful，原文去向见[改编](story-map.md)。music_policy 默认 existing，只用获准现有录音。无配乐用 off，明确委托原创才用 original。这些选择在 begin 时登记。旧工程没有新字段时照原协议继续。需要真正独立首看时登记 independent=true。新工程交 spine 时同步交 [experience](experience.md)。first_read 是终验内的首次观看，单独返回不含意图的任务。以实际来源标明观察者，交回后再按 finish 对照。旧工程未登记时不追改历史证据。

多镜请求中需要精确对齐表演和切点时，用[逐镜排演](shot-read.md)的 coverage 分配每镜拍数。审核回填 coverage_seen。仅对已声明映射的视频重新安排拍点。

重点光色和跨镜同场按[场景光色](scene-color.md)登记设计 tones，素材、镜段和必要帧按 tone 引用。编译时展开，不把审核词传给生成模型。

视觉线索促使人物改变决定的镜段按[揭示与剪点](reveal.md)排演。effect.staging 将光线、走位、人物选择和最短可辨时长接到实片与剪辑，普通镜段不加字段。

退回的实物按[返修复看](director-review.md#返修复看)处理。派工返回 feedback 时核对上次问题和实际输入变化。未变的已退回生成请求只接受有具体 retry_reason 的单项授权；授权仍须有独立用户依据。通过返修时按 issues 顺序填 retest_seen。已知原稿反向错句可登记 story.conflicts，详见 visual-gate。

原稿关键事实、群像差异、镜位采样、用途登记和旧图复核按[从原稿到实物的核对](visual-gate.md)。图片通过须填 usable_for，新交设计与分镜中引用图片的行须填 uses。按任务包补 checks_seen、peer_seen。安排优先级用设计的 prefer，不借无关 wait_for 插队。

新交 story 按[时代生活与人物](period-life.md)补 context。design、shots 的每行用 ground 承接，bases、plan 核实可见依据，V2 无需粘贴原句，review 将每个键的实见写入 observed。已通过的旧决定不自动重写。旧工程新要求涉及年代或性格时先在原工程 reopen 到 story，重新核查所用版本。仅作讨论时不改变工程。

用户强调的感官重点，按[登记示例](sensory-design.md#托管工程如何留证)在 begin 传 focus，后续在 assets、shots 或 frames 相应条目中写 effect。重点图核观看条件，重点镜段核逐镜内的揭示顺序，按实际引用写 carry 并在 review 核对 carry_seen。旧工程不自动增加任务或改变审批。托管任务收到明确内容拒绝后停止原版，先按[返回类型](content-review.md#先判断需要改什么)处理。下方旧循环的 revise 在托管工程对应 reopen 后按新任务提交。

新片制片或首次投产配套素材使用[编排器](../scripts/conductor.py)。沿用[七个交接点](flow.md#七个交接点)和同一份 director.json。先按下文[入口](#入口)检查版本。MCP 不可用时调用同版 CLI，绝对路径须指向同一个工程。两者都不可用就停止依赖它的制作。只讨论或写稿无需建工程。旧工程没有 workflow，保留旧入口，不自动转换或重新下单。

| MCP | CLI | 执行约定 |
|---|---|---|
| begin_direction | begin | 仅新工程。原故事逐字传 source_text，按[文字预演](story-map.md)交接。传 brief、已确认的 locks 字符串列表、required 最少基础项对象，按 ID 写 role 和 subject，已有锁定原件可加 source。可空但不得删减已知要求。until 选 film 或 assets。仅用户保留决定权时设置 checkpoints，可选 scope、story、design、shots |
| next_direction | next | 恢复当前任务。读 decisions、minimum、guides 对应的 references 文件、required、instructions 和阻塞原因。远端可用同一工程名和 guide 取当前 guides 中的一个名字（不带后缀），仅返回该项正文和当前 ticket。若票据与原任务不同，先不带 guide 重新领取。专门问题继续按入口查专项规则。必要时用 production_status(full=true) 或 read 查原计划和历史 |
| submit_direction | submit | 只交当前 ticket 与 result。返回的 task 决定下一步。回执过期先 next，不能重投。见下表 |
| confirm_direction | confirm | 仅对 confirm 或 authorize 提交当前 ticket 和真实用户依据 evidence。单笔只给当前任务。批量时同时交 keys 和 count，逐一列出含当前项、同阶段同入口同类的已授权待生成 ID，数量相等。不得将未用授权移给别的角色或其他入口。旧版仅有数量时按原授权重新登记具体任务，已有授权不重复询问。变更计划、回退和返工后重新核对 |
| reopen_direction | reopen | 交 ticket、最早受影响的 target 及 reason。可回到 scope、story、design、bases、shots、plan、edit。保留原委托与旧记录，撤回受影响的后续决定。目标步骤的 rework 会随复工带回返修原因。仍在途先核单。不得通过回退将错误素材写成已确认要求 |
| drive_direction | drive | 用户授权使用独立 Codex 文字执行时可交 steps 1 到 4。由[文字执行器](../scripts/director_worker.py)每项至多发起两次独立请求，分别起草和复核。会将任务、必要资料与候选稿传给 Codex，可能计入用量。遇到退回、缺依据、用户决定、非文字任务或故障即停。普通会话可由当前 Agent 按同一任务交稿 |

| 当前任务 | 本次交接 |
|---|---|
| scope、story、design、shots | 按 required 逐字段写正文，再按 instructions 补对象。沿用用户原稿及已确认项，提案与确认分开。设计按[基础素材首验](visual-assets.md#基础素材首验)先核角色、道具、场景及画面基准。已有图 source 填工程相对 file、sha256、来源及准用范围 origin，新制填 generate。创意模式省略未用类别，其他工程在 omitted 写依据 |
| bases | result.plan 仅包含已设计的基础图任务。按本节下方的 v1 编排规则编译，不混入关键帧。已有原件也须登记版本并目验 |
| shots、plan | 先按已验收图和实见记录排镜。每段 refs 只列必要图 ID，frames 默认空对象。需要关键帧先说明目标镜段、用途、为何无法直接生成及最少张数依据，再提交分镜。plan 交 result.plan，保留原基础任务和实际附件，按镜段 ID 对齐，不含 edit |
| ingest、poll、claim、order | 只交空对象。读取原件、核单、领取宿主任务或向外部提交单笔订单。后两者先核 operation、model、job、bindings 与真实授权。host_job 用返回的媒体票据与实传映射经 return_host_job 或 attach 回收，再 next。不能拿流程 ticket 冒充媒体票据 |
| review、repair、blocked | 逐项看原件或听实物。按现有实物验收格式交单项 sha256、accept、note 等，图片通过时补 observed 中列出的每项实见细节。看不到就待核。仅本次结果有误可退回并交 reason。设计、依赖、换版或镜位错误用 reopen。遇到未决订单按下文 resolve 核单，不自动重试 |
| edit、render、finish、done | 按实测结果交 result.edit，渲染交空对象或 heard。完整观看后按终验格式交 sha256、note 和适用的 critique。done 只表示已登记范围内验收完成，交付时另核对实际文件 |

托管工程的旧写入接口不能替代派工。仍可只读预检、分析、核单、按票回收和终验后导出。生成授权在执行前扣减，异常中断先核查事件和回执。票据用于版本与重放检查，授权依据由宿主如实登记。应用层不能证明人实际看过画面或鉴别授权陈述的真伪，也不能封锁外部程序、桌面直调和手改文件。禁止将依赖检查结果作为美术验收。

维护参考采用 [Superpowers 的任务执行与独立复核](https://github.com/obra/superpowers/tree/main/skills/subagent-driven-development) 及其 [测试](https://github.com/obra/superpowers/tree/main/tests) 的分工思路。为控制成本，仅启用独立文字执行时分两次调用。已有工程的媒体票据和验收继续复用。回归见[离线派工测试](../scripts/test_conductor.py)。

原稿、分线、视听引用与实测对白的可选字段见[从原稿核到剪点](directing-checks.md)及[完整示例](../assets/storylink.json)。locks 在未定剪时先核实际请求，入剪再核来源和事件。assemble 未给生成片段 src 时优先取实测表演首尾，已有文件仍按实际长度。python -m unittest discover -s scripts 运行离线回归。

关键视效工程在 direction 上加 [vfx 声明](vfx-review.md)，参考[双段工程](../assets/vfx.json)。[视效检查](../scripts/vfxcheck.py)在编排时运行，不向模型发送检查项。离线回归运行 python scripts/test_vfxcheck.py。

多段叙事或高风险调度用 [关键拍编排与实片检查](directing-checks.md)。顶层 direction 在编译和剪辑复核时生效，样例见 [关键拍](../assets/direction.json)。用 split_before 标明必须在此拍前换条的边界。编排前用 [对白缺项扫描](../scripts/beatgaps.py) 检查现场句是否只有文字却没登记说话人。检查结果留在导演侧。


有变化继承时先看[并行与实帧](parallel-handoff.md)。状态中的 capture 表示等待观察和拟稿，check_seams 表示按实物核对共帧两端。

多集、全文、定时合生、审片和改稿预检按[跨阶段工具](studio.md)。shotmap、inspection 仅归导演侧，旧计划可省略。MCP inspect_storyboard(plan) 和 preview_revision(name,plan) 均只读。

### 投产前复核

沿用七个交接点。用户指定单一视频模型时，在 scope.video_model 登记实际接口的完整型号。多模型委托分镜段写 shots.shots[镜段].video_model。全片指定优先。旧工程未记录时，复用同一镜段上一次 plan 中的适配器型号。需要换型先核委托，回到指定它的步骤。用户没有指定且入口未定时不要猜。文本中的型号说明不能代替结构化登记。

在【参考素材】中将多人的每张定妆图编号紧接对应姓名，按实际传入顺序排列。只取脸时可省略服装，描述衣装时核当期识别点。正式分镜把左右、主灯方位、时段、空位和视线的关键变化写在相应拍的 view 或 proof。允许换位、反打、转日、合声和重复原句，先在对应拍交代，逐镜排时按实际发声次数登记。核对当前镜位中的画面方向，不能把人物自身左右直接当作画面左右。

托管待生成视频派发 `preflight` 时停在当前镜段。执行者再读 job.prompt 实际展开全文，逐项对照原文、重排依据、已验参考和同场接点。检查新增内容和相反描述，即使所有关键词都在也可能有矛盾。先按本文反推每镜谁在场、谁看谁、谁开口、光从哪里来，再同 rehearsal、uses、preflight.slots 逐镜核对。音色按槽位的 speaker 和 track 核实。后配逐句看 speech.by_shot，未登记时查看 preflight.dubs，控住半句跟读和旁人误听心声。纯感知片核视点、形态、方向与换光动因。程序只覆盖有依据的部分表达，无法推断任意同义改写。冲突未解不得交通过记录，按最早偏差 reopen。

复核通过用 submit_direction 交当前 ticket 与 result。version 和 model 取自 preflight。slots 是实际编号到素材 ID 的映射，无图无声时为 {}。shots 顺序和数量对应 preflight.shots，每项 excerpt 取该镜连续原文，有 action_quotes 时覆盖对应镜号的引文。finding 写独立核对依据，不能只抄动作。continuity 写前后接点、跨镜身份和场景结论，单镜核起落。示例仅演示字段。

    {"version":"本版摘要","model":"实际型号","slots":{"@图片1":"actor"},"shots":[{"excerpt":"她向右侧窗台伸手","finding":"窗在人物右前方，左袖补丁和定妆图同侧，听者未开口"}],"continuity":"前镜关门声已落，伸手后停在窗框下沿，窗光没有换边"}

这项工作由执行者完成，不新增用户确认，不能当成已看片或已授权。复核绑定版本、请求、型号、实际附件哈希与当前尝试，批量授权也须逐项复核后才可领取或下单。失败或退回后重置会使受影响镜段的旧复核失效，重新核对退回意见和实际授权范围。重开工程先 next。在途任务先核单，已有文件走原验收。此检查限托管派工，不接管工作流以外的调用。

核对白时把每个发声标签对到原句、当期演员与声源。画外发声登记 mouth 为「画外」，明确区分说话人与听者。双人相对时分别写姓名和视线。复核记录逐镜写具体判断，不能只填标点、抄用另一镜的结论或带着否定结论投产。发现不符走 reopen，在 reason 说明最早哪里失效、哪些仍须保留。从 preflight 回到 shots 或 plan 时，rework.prior_shots 只给该段上次编译的演绎。重交后在对应镜段复核 rework_reason。

拆并镜头时对照 revision_notes。优先按稳定拍点、完整动作句和保留的镜号接续。改写时可在分镜结果顶层填 \`rework_map\`，例如 \`{"旧镜":["起手","落点"]}\`，确实删去的动作填空列表。若 plan 仍列 unassigned_notes，对照原动作和修改意见，由导演在提交结果中与 plan 同级填 rework_map。只处理待定位项。多轮意见按时间排列，复核通过后清除该镜提醒。返修意见不进模型正文，也不代替授权。校验能识别部分明确的中文标签、否定和重复，隐含主语与复杂调度仍须对照原文。

对照了 MIT [ZenStory 视频提示词](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-video-prompts/SKILL.md)、[附件规范](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-video-prompts/references/format-spec.md)、[镜头审查](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-review/references/rubric-visual-motion.md)和[项目工具](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama/scripts/project_tool.py)。本地用已有派工和实图版本做复核，不依赖外部服务。

## 先验难镜和纸上粗排

只适用于 V2 托管成片。导演根据委托自行取舍这两项，保留原有的授权、提交和验片步骤。下面是 shots 结果中与 shots 镜段字典、frames、排时与声音、镜间承接同级的可选部分。镜段名替换为本片实际 ID。

```json
{
  "rough_cut": {"target": 12, "clips": [["clamp", 4], ["lift", 6], ["drop", 2]]},
  "pilot": {
    "shot": "lift",
    "test": "书夹是否始终扣住同一个纸角，纸角翻开以后能否看到楼底离开书页",
    "fallback": "保留夹紧的实拍，以相同折边硬切到已经抬起的纸楼"
  }
}
```

**粗排。** clips 是成片播放顺序，每项为镜段名和占用的净秒数。交叠的时间只分配一次，重复引用同一镜段可以分开列。各项合计应等于这里的 target，另与真实委托、锁定时长核对。单独备选不写进 clips。reserves 显示未排入的镜段，仍在制作计划中。开拍前移除无用任务，确需额外交付的生成素材按原规则列入 deliver。

计划阶段的 assembly.timeline 是试排时钟。计划入库后 source_limits 把净用量与原片或计划时长比较。net 按单次原速、扣两端剪余估算，gap 表示这个假设下差多少秒。来源未验就标待核。keep_risks 指出单次受保护的表演长于本镜最长剪辑窗口，提早考虑延长该段、调换内容或分镜。重用、叠化、实测动作区间都会改变判断。这里只提示，不自动删改、变速或补拍。正式剪辑仍执行原有保护。render 及正式复核中的 edit_check 显示实际目标、镜段先后是否相同及增删，请解释影响交付的变化。试排本身不渲染。

**先验。** shot 指向现有正片任务。引擎沿真实依赖、共帧复核关系和待复核上游查找先做的任务。可用本地文件照常登记，已在途回执仍能核收。重点段通过前，其他新增生成请求暂缓。已通过且未失效的材料照常复用。不要虚构 wait_for，不追加测试订单。普通独立镜段不设置 pilot。

在 review 的原有 note 写明观察位置、可见结果和需要改的地方。通过后继续剩余已授权任务，未获授权的按原流程处理。未通过时核对 fallback，只需改词回 plan，要改分镜回 shots，基础图出错才回相应上游。仅改先验目标或粗排并不会让旧回片自动失效，新判据与旧结论不同须重新查看实物。变动后重新核任务、版本和授权。换素材或改版以 next 的实际状态为准。

这项调整参考了 Iris 的[最小试验与整片复查](https://github.com/JamesDimachkie/make-the-film/blob/04f6df4952349a4f6a3abfb4e542f7e1d3817f78/skills/make-the-film/SKILL.md)（James Dimachkie，Apache-2.0）、TapCanvas 的任务依赖、Toonflow 的分片型制作顺序、VideoCanvas 的进度与时间线核对。本实现复用本地正片任务和审批记录。

## 工程与预检的边界

视频入口可声明 prompt_format、max_shots、prompt_bytes 与时长交集，见[交付格式](model-transfer.md)。plain 的编排输出、宿主领取和通用队列正文已按配置去掉标题。plain 的源计划允许直接写无栏目正文，或保留标准母稿。不要把已展开的变量结果回灌原稿。修改已投产的入口配置可能使相关任务失效，先用离线 plan 比较，不自动重交。

工程 adapters 描述真实执行能力。[示意参数](../examples/routes/reference.json)只用于 segmentreview 预览，不能复制为 MCP 提交配置。参考模式用 reference，首帧用 first，首尾帧用 ends。只有尾帧用 last，限已核实支持的 agent，只绑一张 role=frame 到 @图片1，分镜给 video_mode=last、用途「尾帧」。起势写进正文，终态对照落幅版本。需要整秒的入口明确给 integer=true 或列出 durations，时长范围给 min_seconds 和 max_seconds，需要参考图下限可给 min_images。宿主按实际入口使用编译结果和槽位映射。

**定时关键帧**仅给核实了时间轴的 agent。入口填 `mode=keyframes`、实际图片上限 images 与时长规格。只绑不同的 role=frame 实景图，按时点顺序连续编号。分镜填 `video_mode=keyframes`，例如七秒片中 `"frame_times":{"未动":0,"将合":3,"塌角":7}`，uses 依次标首帧、中间帧、尾帧。首尾都可省，仅中间图也行。托管计划按实际绑图自动换成槽名，直接写 v1 任务时给 `"frame_times":{"@图片1":0,"@图片2":3,"@图片3":7}`。计时从生成段开头算，含剪余。核 slots 的 at、图、标签，宿主须按领取的 frame_times 真正设置时间轴，不能靠正文代替。按实际入口核对时间精度与尺寸。

独立 voice 必须在对应的已采用节拍中按时发声，实测 observed_spans 优先。旧写法核时间是否相交。跨段旁白和心声可以在各拍给 voice_src=[源录音起秒,止秒]，同一录音复用，按选段核预算、实长及剪辑落点。详见[两段一条旁白](mixed-speech.md#跨段人声)。另按实听核对起音、发声长度和尾字。reference 只作音色输入。已录音轨附 transcript 时也检查是否误写进相同节拍的视频词。跨段旁白可以用同一实录，以实际放映区间校准。

## 入口

升级后对照 MCP 的 studio_capabilities 和技能目录下 python scripts/director.py doctor。engine_id 是启动脚本，installed_engine_id 是磁盘脚本。脚本改变时 MCP 只保留版本查询。atlas_id 单独核对题材、片型、风格、招式与模型五张表。表格修订在下次查询读取，已导出的网页需重建。两端版本一致且 restart_required 为 false 时使用 MCP。缺值、不同、要求重连或工具未注册时，按下表用本机 CLI 操作同一工程，直到新连接核对一致。不要删除新字段迁就旧进程，也无需重复提交。Python 3.10+，实物操作需 FFmpeg 与 ffprobe。两种方式共用 director.json 和 .cine/。MCP 以 CINE_HOME 下的单层名称为工程，默认主目录下 CineProjects。CLI 传同一工程的绝对路径。只在授权工程内操作，输入先放工程 inputs/，不能把凭据、私链、无关个人文件写进工程。不要让用户手填工程或逐步确认。只写方案时无需实物或建工程。

改稿预检的 review_reasons 列出影响成片复核的设定变化。保存后若只有这些要求变化，保留原片，撤下旧审片结论及复看备注，按新要求重审。已发现的对白差异继续保留。更换实听记录后也重新核对。若改动影响实际任务、依赖或剪辑，按失效范围处理。提交数量用非负整数，布尔值不能代替订单数。导出是否包含素材及分轨用明确的布尔值，默认均关闭。整体搬移过的工程，若成片的 media_id 与当前剪辑及源文件摘要一致、原剪辑单只差同一个根目录，导出会从当前工程重联并返回 relocated=true。旧路径仅对照文字，原始记录不改动。缺少依据或剪辑内容已变时仍需核查。

工程与入口配置遇到重复 JSON 键时拒绝读取，请对照原始记录确认唯一值。预检与执行按同一规则继承默认视图。新工程道具默认单图，未注明默认值的旧工程沿用三视图。只读预检不回写。验收报告按当前计划重算。

旧回执缺少入口摘要时，先用原任务签名核对入口。同一入口的订单号不可绑定给两项有效任务。出现 unknown 或冲突时先查原服务，核单后用 resolve 恢复，只有确实未受理或已终止才传 no_order。回片在验收前丢失也会触发 changed，先检查 history 和原始文件，再决定是否按当前版次 revise。保留在途单据，勿在新入口重复下单。

命令格式为 `python scripts/director.py 动作 工程目录 --input 参数.json`。doctor、plan、allocate 省略目录，无参数省略 --input，标准输入用 --input -。参数 JSON 对象对应工具入参，CLI 不写 name。检查样例可在本目录上一级运行 `python -c "import json,sys; print(json.dumps(dict(plan=json.load(open('assets/production.json',encoding='utf-8')))))" | python scripts/director.py plan --input -`。样例含计划输入路径，不附实拍媒体。示例能力只为说明写法，实际换成已查明的入口。

| MCP | CLI | 参数和用法 |
|---|---|---|
|studio_capabilities|doctor|读取入口与依赖。configured 仅表示发现凭据配置。|
|style_guide|treatment.py --style|传 text 查询画风，星号列索引。仅查询，不写入工程。|
|allocate_performance|allocate|beats、cap、handles、single 见下。只规划。|
|check_production|plan|{"plan":完整对象}。核对每个实际请求和裁剪范围。|
|save_production|create / revise|仅下文旧工程、已有文件导入和独立单项。交 plan，更新带 revision 当前整数。新建或从导入转为独立生成时显式传 standalone=true，允许一个生成任务带多个已有文件。新建入口后续改版同样检查。旧版无入口标记的工程保持兼容。多项生成先 begin。保存不提交。|
|production_status|status / read|MCP full=true 相当于 read，取回计划、原回执和历史。|
|advance_production|run|{"workers":2,"submit":0,"wait":0}。默认只取本地和查已有订单。submit 是本次获准新提交的最多单数。wait 是轮询等待秒数，网络耗时另计。|
|claim_host_job|claim|{"key":"young"} 取宿主任务和真实输入，凭 ticket 调宿主生图、音视频工具，领取本身不生成。|
|return_host_job|attach|{"key":"young","ticket":"领取值","file":"inputs/童年.png","used":{"@图片1":"inputs/成年.png"}}，按真实传入路径填写。无附件用空对象。|
|inspect_media|analyze|key 加 options，视频用 {"edges":[1,3],"step":0.5}，音乐用 {"length":8,"hit":4,"shape":"rise"}。画风复核单独传 style_check，可用 against 指定已验收的参考。CLI 将 options 内字段移到与 key 同级。|
|review_media|review|{"items":{"young":{"sha256":"状态所列摘要","accept":true,"note":"实际看见的特征与依据"}}}。整批验证后一次保存，任一项失败整批不生效。|
|reconcile_order|resolve|key、evidence 与找回的 request_id，或确已终止/未受理的 no_order=true。|
|repair_branch|reset|key、reason。归档该版本与下游，保留其他合格片段。需改提示词用 revise，勿重复 reset。|
|assemble_timeline|assemble|传 edit，通过已验收素材实长和 sync 计算采用区、入点、总长。检查结果后用 revise 写回。|
|export_film|export|复核后导出 film.mp4、相对路径剪辑表与校验和。仅在允许分发时设 include_sources、include_stems 为 true。|
|render_edit|render|按实际版剪辑。补交 heard 只复听未变的成片，省略时保留已有差异。|
|finish_film|finish|sha256、note，对实际导出看听后登记。有 inspection.targets 时补 critique，按[终验与版本对照](final-conform.md)办理。|

## Agent 的执行循环

CLI 管道的 JSON 输入输出使用 UTF-8，输入兼容 BOM，参数文件同样支持。切换 MCP 与 CLI 先核对版本、工程绝对路径和 next 的任务凭证。只恢复同一工程，不重复领取或补发。不要把终端旧编码的乱码写回委托。

待执行任务的模型、入口或依赖签名变化会撤销受影响项的授权份额，未变任务保留原份额。发现原件变化时禁止新提交。若派发 poll 且 blockers.changed 非空，仅核对并收取已登记的订单，不能拿返回结果证明新版本通过。blockers.receipts 提示入口冲突时先恢复对应原入口，再查同一回执。核清在途后从最早变更环节复核。

本地恢复逻辑对照了 MIT [ZenStory 生产工作流](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-produce/SKILL.md)、[适配器协议](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-produce/references/adapter-contract.md)和[生产工具](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-produce/scripts/production_tool.py)。使用本地工程原有任务签名与回执，不引入外部运行依赖。

以下旧循环仅适用于未托管旧工程、已有素材剪辑与独立单项。新影片和配套生产走[导演派工](#导演派工)，禁止用 standalone 规避。托管工程的下列字段契约不变，提交动作按当前任务执行。

1. 从当前委托、已锁定的剧本与可用媒体生成工程。分清交付范围。复工先读 read。版次冲突时以新工程为准合并，勿覆盖。先做表演规划、艺术选择和分镜，按 assets/production.json 的结构填本片内容。可以先建只有 jobs 的分阶段工程，先取正式音频与母图，接着在同轮补下游和 edit。只做已有片段剪辑，跳过所有生成节点。没有真正的生片工具时不要创建假回执或伪造实拍文件。
2. 调 plan 后直接 create。先 run 取本地媒体。对 ready=agent 领取并真正调用宿主，回填文件及实际使用的附件。能调宿主但没有 MCP 时仍可 claim/attach。对 ready=fal 或 queue 在用户授权范围内 run。逐批扣减预算，按计划顺序选择已就绪任务，不把上限当指标。一个工程同时只做一个写操作。并行由 workers 负责。没有新单授权也能继续轮询、下载和处理现有素材。
3. 每次读状态。queued 只查单，网络恢复后再 run。unknown 查服务订单，未核实禁止重提。claimed 中断读回 nonce 即 ticket，先查宿主是否已有结果。failed 含 content_review 时先按[内容审核与改拍](content-review.md)核查，改稿用 revise。其余 failed、invalid、rejected 按证据修正或 reset。changed 说明已核实文件变化，查看变更后用 revise 重新登记。并行推进其他可做分支，不因一项等待而结束。
4. review 由 Agent 看真实图、实片、听声音后填，不要求用户例行点选。复核四视图、同脸、衣着、手部、光轴、原句、发声归属、余韵、图字可读性等。analyze 可辅助选切点和乐段。不能凭校验和或时长判定艺术合格。通过后继续 run 或 claim，直到交付所需全部完成。未完成时交代真实阻塞。
5. 按实际时码 revise 的 edit，不能把估时当实测。render 返回工程相对路径，同目录保留 plan.json、timeline.csv、分轨 WAV 和 review/index.json。原片未变时调整剪点或音轨不重新生成。核对实片与接点图，有问题只改相应环节。finish 后交付可播放文件、需要的轨道和去掉私有路径的制作数据。不得把工程状态或缓存当成片发给用户。

## 工程字段

- version 固定为 1。brief 记用户原句、目标、人物关系、事实和授权边界，look 只写视觉可见特征。不要把整份 brief 发给模型。jobs 为稳定键到媒体项的映射，deliver 列另交的任务。每个任务 kind 为 image、video、voice 或 music。file 为现成相对路径，有 file 不写 route、prompt 或 parent。新任务设 route、prompt 及需要的 options。wait_for 数组是前置条件，不发送到模型。refs 从 @图片1、@音频1、@视频1 各自连续计数。复用同一输入。不要在任务里存密钥。
- 图像 role 为 character、prop、scene、frame 或 other。前三类需 subject，同主体不同长期状态用 stage。新图 reason 为 identity、structure、scale、composition、pose、required、continuity、requested 或 geography。不可为了通过检查随意填理由。普通雨湿等 temporary=true 不立项。派生图 parent 指向同一主体已确认母图，自动绑定第一张。新工程道具默认单视角。多面结构需同时对照才给该任务写 prop_views="three"。旧工程缺 prop_default 时保留旧三视图签名，新加道具可显式写 prop_views="single"。独立角色图默认按单幅正文提交。V2 托管工程角色默认单幅，场景按需构图。旧版及独立编译的视频参考链角色默认四视图。角色任务可显式写 character_views 为 single 或 four，后者限视频定妆或用户明确要求。与 custom_layout=true 互斥。旧订单仅在内容与原始记录完全匹配时保留原版式。局部、特殊视角或已有完整构图词用 custom_layout=true，并在 prompt 写明所需构图，不能与 prop_views 并用。首尾必须使用场面 frame。不要拿设定图当实景帧。
- 视频 seconds 为真实可用档，native 指是否生成现场声。cast 把人物名映射到本段传入的阶段图。纯文本模式用文字稳定特征。正文用规范中文栏目，{{look}} 可插入光色材质。每个现场句在 beats 中给 line、speaker 和 speech，在整体设定或首次发声前写一次 {{voice:阶段键}}，同段同阶段后句只写表演变化。voices 的键按实际发声年龄，可用 actor 指向画面姓名，tone 描述可听声线，options 可放独立朗读的实际音色参数。独立后配的独白、旁白和补录用 voice 任务，track 分别为 inner、narration、adr，音色参考用 reference。prompt 只放朗读原句，delivery 单列语气、气息、停连和重音。按本镜实际显示的心理化身发声可作现场对白。符合[混合配音](mixed-speech.md)条件且实际选用的原生画外独白或旁白按原生发声登记 line、speaker、speech，标 mouth 为画外，不另建重复音轨。若同时写入表演拍和 direction，口型声明须一致。
- beats 按不可打断的表演单元排。action、speech、pause、reaction、read、hold 分别给动作、发声、停连、反应、读清、余韵的净秒数，parallel 仅扣可同时发生的说话与动作。独立轨可用 voice 指向正式音轨，speech 加 pause 要容纳实长。反应与阅读同步时只计一次。完全连续时给 continuous 衔接依据。lock_next 禁止在该单元后拆开，末拍不可绑定下一拍，两种切口标记都用布尔值。handles 为额外头尾剪余。allocate 的 cap 给 durations 数组或 max_seconds 及可选 min_seconds。single=true 禁拆。返回 start 含、stop 不含，按组为每次请求写独立正文。每组 beats 仅填本段，源钟从头部剪余开始。组合动作很慢时增长净表演，绝不靠挤压反应完成。默认保护完整单元，只有实际可裁部分才标 trimmable。
- edit 沿用 rough-cut.md 与 creative-edit.md 的字段，视频、人声、配乐项以 asset 引用任务键，file 和 verified 由引擎填。须有 story 和对应 events 或 cue。记录每条 lane 的 enter_state、leave_state、必要 gap，因果用 after。可重复使用同一长源的不重叠区间。保护台词及动作，叠化用手柄。独立声先按完整实长排，保留跨段窗口。先选可用现成音乐，按实际需求搜曲、核对版本与使用范围、取得可用音源再以 file 登记，选段可重复引用。AI 生成限定明确要求，music_mode 选 ai 或 mixed，score 标 origin、rights、cleared。自动分析不授予音乐使用权限。

## 跨任务的锁定内容

同一轮廓、材质、光向、角色识别点或关键特效形态复用可见短句。在工程 design 写 {"铜表":"旧黄铜表，三点钟方向的表冠缺一角"}，在需要的图像或视频正文写 {{design:铜表}}。改一处后只有实际展开变化的任务及其下游失效。正文仍只发送展开后的可见内容。用同一规则处理奇幻角色、变身标记、写实与二维混合风格。用 locks 数组逐项保存不能遗漏的台词、原生片名、界面文案或动作证据。例如 {"asset":"counter","text":"把铜表收回掌心","event":"收回"} 将原句连到对应剪辑事件。已拍素材用实听实看后的 transcript，不能用计划冒充。事件检查保护申报的源区，最终仍要查看实际呈现。

## 接入模型

- 优先项目指定入口。没有指定就从可用工具与能力选择，示例不构成默认。adapters 的 driver=agent 仅代表宿主工具，声明 kind、model 和实际可用的 images、video、audio、total、chars。视频另给 mode（text、first、last、ends、reference、edit、extend）、时长档和 native。附件默认容量零。更换模型先重排再改 route。
- 画内文字若含与参考槽同形的编号（如招牌“@图片1号店”），在编号转换前会报歧义。把招牌做进已核对的底图，或在剪辑中按原文叠字。不要擅改账号。
- 可选 fal 队列入口从 FAL_KEY 环境变量取密钥。doctor 列出预设。fal-still、fal-derive 分别用于新图与单图派生，fal-text、fal-first、fal-ends、fal-reference 对应四种视频模式，options 写 aspect_ratio 及可选 resolution。fal-voice 需 voice_setting.voice_id，选其支持的语速、情绪等参数，不支持自由表演指令时用别的入口或先做实听评估。fal-music 设 is_instrumental 或 lyrics。实际请求使用内联 data URI，必须核对该端点对参考文件、人物与用途的支持，调用前以服务公开规格为准。服务未接通时不可声称在线验收。协议见 https://fal.ai/docs/documentation/model-apis/inference/queue 。
- 若已有兼容生产服务，进程环境 CINE_CONFIG 指向工程外可信 JSON。例如 {"studio":{"driver":"queue","base":"https://studio.example/api","hosts":["media.example"],"env":"STUDIO_TOKEN","model":"studio-v","kind":"video","mode":"reference","max_seconds":30,"native":true,"images":6}}。示意域名、限制按实际更换。POST base/jobs 接收 JSON，Bearer 环境密钥，Idempotency-Key 为单次票据。正文含 model、kind、prompt、inputs（标签对应 sha256 和 uri），以及适用的 mode、seconds、native、options、delivery。返回 request_id。GET base/jobs/订单号 返回 status 为 IN_QUEUE、IN_PROGRESS、FAILED、CANCELLED 或 COMPLETED，完成须附 url 指向白名单可直接读取的媒体。仅本机调试可用回环 HTTP。协议不同就用实际宿主工具桥接或实现对应服务适配，不能仅改 URL。不要对外提交未授权素材。



## 自动编排与迁移

已有片段可先省略 edit，登记 jobs 及验收后用 assemble 输入 {"edit":{"clips":[{"id":"a","asset":"开头","event":"发现"},{"id":"b","asset":"结尾","event":"回应"}]}}。留有剪余时按实片给 src。可传既定 story 与 target 做硬核对。缺省按实际事件生成候选顺序，对照已选定稿和原稿锁定项。生成源实测动作偏移用 edit.observed_spans 按视频键给每拍实际起止秒，保留原任务。声音用 sync 的 clip、event、source 对齐，默认窗口为锚定画面，跨段须给实际 window。独立生成的人声按全长采用，只有实听确需去掉空白时注明 trim_reason。核实后更新 edit，再 render。导出默认不带媒体源和独立轨，此时表中 media 路径仅作重联索引。允许交付源片时带 include_sources，复制整个交付目录后可直接运行 roughcut.py plan.json --render 新目录。交付前核对注释、授权和个人信息。工程内 read 的 current 即 status 的 render，versions 保存旧计划，回退时用所选旧计划和当前 revision 提交 revise。

选曲另有三个 MCP 入口，见[动态选曲与精剪](auto-score.md)。music_trends 只查询公开榜单元数据或复查快照。plan_music 与 score_production 返回未验收候选，不保存、不渲染、不提交。

多候选选镜、停顿判断、声桥余量、同景轻调和成片复核见[实片试剪](cut-variants.md)。MCP compare_cuts 可离线比较方案，不写入工程。
