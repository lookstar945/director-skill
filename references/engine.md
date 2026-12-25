# 工程执行与恢复

原稿、分线、视听引用与实测对白的可选字段见[从原稿核到剪点](directing-checks.md)及[完整示例](../assets/storylink.json)。locks 在未定剪时先核实际请求，入剪再核来源和事件。assemble 未给生成片段 src 时优先取实测表演首尾，已有文件仍按实际长度。python -m unittest discover -s scripts 运行离线回归。

关键视效工程在 direction 上加 [vfx 声明](vfx-review.md)，参考[双段工程](../assets/vfx.json)。[视效检查](../scripts/vfxcheck.py)在编排时运行，不向模型发送检查项。离线回归运行 python scripts/test_vfxcheck.py。

多段叙事或高风险调度用 [关键拍编排与实片检查](directing-checks.md)。顶层 direction 在编译和剪辑复核时生效，样例见 [关键拍](../assets/direction.json)。用 split_before 标明必须在此拍前换条的边界。编排前用 [对白缺项扫描](../scripts/beatgaps.py) 检查现场句是否只有文字却没登记说话人。检查结果留在导演侧。


有变化继承时先看[并行与实帧](parallel-handoff.md)。状态中的 capture 表示等待观察和拟稿，check_seams 表示按实物核对共帧两端。

多集、全文、定时合生、审片和改稿预检按[跨阶段工具](studio.md)。shotmap、inspection 仅归导演侧，旧计划可省略。MCP inspect_storyboard(plan) 和 preview_revision(name,plan) 均只读。

## 工程与预检的边界

视频入口可声明 prompt_format、max_shots、prompt_bytes 与时长交集，见[交付格式](model-transfer.md)。plain 的编排输出、宿主领取和通用队列正文已按配置去掉标题。源计划仍保存标准母稿，勿把去标题结果回灌母稿。修改已投产的入口配置可能使相关任务失效，先用离线 plan 比较，不自动重交。

工程 adapters 描述真实执行能力。[示意参数](../examples/routes/reference.json)只用于 segmentreview 预览，不能复制为 MCP 提交配置。参考模式用 reference，首帧用 first，首尾帧用 ends。需要整秒的入口明确给 integer=true 或列出 durations，时长范围给 min_seconds 和 max_seconds，需要参考图下限可给 min_images。宿主领取的是已按 prompt_format 编译、保留统一槽号的请求，提交前按实际入口转译并保留槽位映射。

独立 voice 必须在对应的已采用节拍中按时发声，实测 observed_spans 优先。编译仅核时间是否相交，另按实听核对起音、发声长度和尾字。reference 只作音色输入。已录音轨附 transcript 时也检查是否误写进相同节拍的视频词。跨段旁白可以用同一实录，以实际放映区间校准。

## 入口

升级后首次使用或怀疑版本不一致时，对照 MCP 的 studio_capabilities 与技能根目录下 python scripts/director.py doctor 的 engine_id。启动时 engine_id 标识已载入的脚本，installed_engine_id 标识当前磁盘脚本。新版 MCP 在每次操作前核对，发现变化后仅保留版本查询。两端版本一致且 restart_required 为 false 时使用 MCP。缺值、不同、要求重连或工具未注册时，按下表用本机 CLI 操作同一工程，直到新连接核对一致。不要删除新字段迁就旧进程，也无需重复提交。Python 3.10+，实物操作需 FFmpeg 与 ffprobe。两种方式共用 director.json 和 .cine/。MCP 以 CINE_HOME 下的单层名称为工程，默认主目录下 CineProjects。CLI 传同一工程的绝对路径。只在授权工程内操作，输入先放工程 inputs/，不能把凭据、私链、无关个人文件写进工程。不要让用户手填工程或逐步确认。只写方案时无需实物或建工程。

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
|save_production|create / revise|{"plan":完整对象}，更新另带 revision 当前整数。保存不提交。|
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

1. 从当前委托、已锁定的剧本与可用媒体生成工程。分清交付范围。复工先读 read。版次冲突时以新工程为准合并，勿覆盖。先做表演规划、艺术选择和分镜，按 assets/production.json 的结构填本片内容。可以先建只有 jobs 的分阶段工程，先取正式音频与母图，接着在同轮补下游和 edit。只做已有片段剪辑，跳过所有生成节点。没有真正的生片工具时不要创建假回执或伪造实拍文件。
2. 调 plan 后直接 create。先 run 取本地媒体。对 ready=agent 领取并真正调用宿主，回填文件及实际使用的附件。能调宿主但没有 MCP 时仍可 claim/attach。对 ready=fal 或 queue 在用户授权范围内 run。逐批扣减预算，按计划顺序选择已就绪任务，不把上限当指标。一个工程同时只做一个写操作。并行由 workers 负责。没有新单授权也能继续轮询、下载和处理现有素材。
3. 每次读状态。queued 只查单，网络恢复后再 run。unknown 查服务订单，未核实禁止重提。claimed 中断读回 nonce 即 ticket，先查宿主是否已有结果。failed 含 content_review 时先按[内容审核与改拍](content-review.md)核查，改稿用 revise。其余 failed、invalid、rejected 按证据修正或 reset。changed 说明已核实文件变化，查看变更后用 revise 重新登记。并行推进其他可做分支，不因一项等待而结束。
4. review 由 Agent 看真实图、实片、听声音后填，不要求用户例行点选。复核四视图、同脸、衣着、手部、光轴、原句、发声归属、余韵、图字可读性等。analyze 可辅助选切点和乐段。不能凭校验和或时长判定艺术合格。通过后继续 run 或 claim，直到交付所需全部完成。未完成时交代真实阻塞。
5. 按实际时码 revise 的 edit，不能把估时当实测。render 返回工程相对路径，同目录保留 plan.json、timeline.csv、分轨 WAV 和 review/index.json。原片未变时调整剪点或音轨不重新生成。核对实片与接点图，有问题只改相应环节。finish 后交付可播放文件、需要的轨道和去掉私有路径的制作数据。不得把工程状态或缓存当成片发给用户。

## 工程字段

- version 固定为 1。brief 记用户原句、目标、人物关系、事实和授权边界，look 只写视觉可见特征。不要把整份 brief 发给模型。jobs 为稳定键到媒体项的映射，deliver 列另交的任务。每个任务 kind 为 image、video、voice 或 music。file 为现成相对路径，有 file 不写 route、prompt 或 parent。新任务设 route、prompt 及需要的 options。wait_for 数组是前置条件，不发送到模型。refs 从 @图片1、@音频1、@视频1 各自连续计数。复用同一输入。不要在任务里存密钥。
- 图像 role 为 character、prop、scene、frame 或 other。前三类需 subject，同主体不同长期状态用 stage。新图 reason 为 identity、structure、scale、composition、pose、required、continuity、requested 或 geography。不可为了通过检查随意填理由。普通雨湿等 temporary=true 不立项。派生图 parent 指向同一主体已确认母图，自动绑定第一张。新工程道具默认单视角。多面结构需同时对照才给该任务写 prop_views="three"。旧工程缺 prop_default 时保留旧三视图签名，新加道具可显式写 prop_views="single"。独立角色图默认按单幅正文提交。真正接到新视频参考链的角色图默认四视图。角色任务可显式写 character_views 为 single 或 four，后者限视频定妆或用户明确要求。与 custom_layout=true 互斥。旧订单仅在内容与原始记录完全匹配时保留原版式。局部、特殊视角或已有完整构图词用 custom_layout=true，并在 prompt 写明所需构图，不能与 prop_views 并用。首尾必须使用场面 frame。不要拿设定图当实景帧。
- 视频 seconds 为真实可用档，native 指是否生成现场声。cast 把人物名映射到本段传入的阶段图。纯文本模式用文字稳定特征。正文用规范中文栏目，{{look}} 可插入光色材质。每个现场句在 beats 中给 line、speaker 和 speech，在整体设定或首次发声前写一次 {{voice:阶段键}}，同段同阶段后句只写表演变化。voices 的键按实际发声年龄，可用 actor 指向画面姓名，tone 描述可听声线，options 可放独立朗读的实际音色参数。独立后配的独白、旁白和补录用 voice 任务，track 分别为 inner、narration、adr，音色参考用 reference。prompt 只放朗读原句，delivery 单列语气、气息、停连和重音。按本镜实际显示的心理化身发声可作现场对白。明确指定且入口支持的原生画外独白或旁白按原生发声登记 line、speaker、speech，标 mouth 为画外，不另建重复音轨。若同时写入表演拍和 direction，口型声明须一致。
- beats 按不可打断的表演单元排。action、speech、pause、reaction、read、hold 分别给动作、发声、停连、反应、读清、余韵的净秒数，parallel 仅扣可同时发生的说话与动作。独立轨可用 voice 指向正式音轨，speech 加 pause 要容纳实长。反应与阅读同步时只计一次。完全连续时给 continuous 衔接依据。lock_next 禁止在该单元后拆开，末拍不可绑定下一拍，两种切口标记都用布尔值。handles 为额外头尾剪余。allocate 的 cap 给 durations 数组或 max_seconds 及可选 min_seconds。single=true 禁拆。返回 start 含、stop 不含，按组为每次请求写独立正文。每组 beats 仅填本段，源钟从头部剪余开始。组合动作很慢时增长净表演，绝不靠挤压反应完成。默认保护完整单元，只有实际可裁部分才标 trimmable。
- edit 沿用 rough-cut.md 与 creative-edit.md 的字段，视频、人声、配乐项以 asset 引用任务键，file 和 verified 由引擎填。须有 story 和对应 events 或 cue。记录每条 lane 的 enter_state、leave_state、必要 gap，因果用 after。可重复使用同一长源的不重叠区间。保护台词及动作，叠化用手柄。独立声先按完整实长排，保留跨段窗口。先选可用现成音乐，按实际需求搜曲、核对版本与使用范围、取得可用音源再以 file 登记，选段可重复引用。AI 生成限定明确要求，music_mode 选 ai 或 mixed，score 标 origin、rights、cleared。自动分析不授予音乐使用权限。

## 跨任务的锁定内容

同一轮廓、材质、光向、角色识别点或关键特效形态复用可见短句。在工程 design 写 {"铜表":"旧黄铜表，三点钟方向的表冠缺一角"}，在需要的图像或视频正文写 {{design:铜表}}。改一处后只有实际展开变化的任务及其下游失效。正文仍只发送展开后的可见内容。用同一规则处理奇幻角色、变身标记、写实与二维混合风格。用 locks 数组逐项保存不能遗漏的台词、原生片名、界面文案或动作证据。例如 {"asset":"counter","text":"把铜表收回掌心","event":"收回"} 将原句连到对应剪辑事件。已拍素材用实听实看后的 transcript，不能用计划冒充。事件检查保护申报的源区，最终仍要查看实际呈现。

## 接入模型

- 优先项目指定入口。没有指定就从可用工具与能力选择，示例不构成默认。adapters 的 driver=agent 仅代表宿主工具，声明 kind、model 和实际可用的 images、video、audio、total、chars。视频另给 mode（text、first、ends、reference、edit、extend）、时长档和 native。附件默认容量零。更换模型先重排再改 route。
- 可选 fal 队列入口从 FAL_KEY 环境变量取密钥。doctor 列出预设。fal-still、fal-derive 分别用于新图与单图派生，fal-text、fal-first、fal-ends、fal-reference 对应四种视频模式，options 写 aspect_ratio 及可选 resolution。fal-voice 需 voice_setting.voice_id，选其支持的语速、情绪等参数，不支持自由表演指令时用别的入口或先做实听评估。fal-music 设 is_instrumental 或 lyrics。实际请求使用内联 data URI，必须核对该端点对参考文件、人物与用途的支持，调用前以服务公开规格为准。服务未接通时不可声称在线验收。协议见 https://fal.ai/docs/documentation/model-apis/inference/queue 。
- 若已有兼容生产服务，进程环境 CINE_CONFIG 指向工程外可信 JSON。例如 {"studio":{"driver":"queue","base":"https://studio.example/api","hosts":["media.example"],"env":"STUDIO_TOKEN","model":"studio-v","kind":"video","mode":"reference","max_seconds":30,"native":true,"images":6}}。示意域名、限制按实际更换。POST base/jobs 接收 JSON，Bearer 环境密钥，Idempotency-Key 为单次票据。正文含 model、kind、prompt、inputs（标签对应 sha256 和 uri），以及适用的 mode、seconds、native、options、delivery。返回 request_id。GET base/jobs/订单号 返回 status 为 IN_QUEUE、IN_PROGRESS、FAILED、CANCELLED 或 COMPLETED，完成须附 url 指向白名单可直接读取的媒体。仅本机调试可用回环 HTTP。协议不同就用实际宿主工具桥接或实现对应服务适配，不能仅改 URL。不要对外提交未授权素材。



## 自动编排与迁移

已有片段可先省略 edit，登记 jobs 及验收后用 assemble 输入 {"edit":{"clips":[{"id":"a","asset":"开头","event":"发现"},{"id":"b","asset":"结尾","event":"回应"}]}}。留有剪余时按实片给 src。可传既定 story 与 target 做硬核对。缺省按实际事件生成候选顺序，仍对照原剧本。生成源实测动作偏移用 edit.observed_spans 按视频键给每拍实际起止秒，保留原任务。声音用 sync 的 clip、event、source 对齐，默认窗口为锚定画面，跨段须给实际 window。独立生成的人声按全长采用，只有实听确需去掉空白时注明 trim_reason。核实后更新 edit，再 render。导出默认不带媒体源和独立轨，此时表中 media 路径仅作重联索引。允许交付源片时带 include_sources，复制整个交付目录后可直接运行 roughcut.py plan.json --render 新目录。交付前核对注释、授权和个人信息。工程内 read 的 current 即 status 的 render，versions 保存旧计划，回退时用所选旧计划和当前 revision 提交 revise。

选曲另有三个 MCP 入口，见[动态选曲与精剪](auto-score.md)。music_trends 只查询公开榜单元数据或复查快照。plan_music 与 score_production 返回未验收候选，不保存、不渲染、不提交。

多候选选镜、停顿判断、声桥余量、同景轻调和成片复核见[实片试剪](cut-variants.md)。MCP compare_cuts 可离线比较方案，不写入工程。
