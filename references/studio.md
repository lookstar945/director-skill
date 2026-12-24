# 从原著到交付的专项工具

仅在对应任务启用。下面命令从技能目录运行，文件使用 UTF-8，需 Python 3.10+。媒体测量与交付需要 FFmpeg 和 ffprobe 在 PATH 中。每次测量给独立目录，同名输出可能被覆盖。先核输入权限与版本，不为测量发起生成或上传。已有工程只维护一个 plan，快照是导出物。

多角色对白、对打、群战、斗法用[群戏与交锋](ensemble.md)补充 shotmap。在现有任务上检查，不产生新增订单。

巨物镜头可用[尺度核验](colossus.md)给同一 shotmap 增加 scale，沿用场记、时空线和镜内正文。

## 1 原著、分集和续拆

[章节工具](../scripts/novel_index.py)支持 index、verify、sample 和 coverage。抽样仅用于评估体量。正式改编读完所涉章节，核对楔子、章节重号、换卷、后记和散稿的边界。缺章先看原文。核对每条支线的冲突升级、能力代价、人物知情、观众知情，拆出本集开头的承接和结尾兑现。不要在下一集重复同一段解释。

    python scripts/novel_index.py index 原著.txt --out 索引.json
    python scripts/novel_index.py verify 索引.json 原著.txt
    python scripts/novel_index.py sample 索引.json --count 2
    python scripts/series.py 原著.txt 索引.json 分集.json

按[分集范例](../assets/episodes.json)填实际章序 sequence，不用卷内印刷章号。[跨集检查](../scripts/series.py)按 order 递增。跳集需用 start 和 pending 交接首次出现前的事实与未清伏笔。before、after 只存变化相关状态。plant 的值为最晚兑现集号，pay 为已兑现的键。结局置 final=true。单章可跨集，舍弃全章用 omit 将章序字符串映射到理由。未分配或到期未兑现返回 1，阶段性选拆允许保留缺口但不得报全书完成。将首轮输出 source_digest 存回分集表，防止同长度改稿漏检。改文后重建索引并重核对应集再换摘要。集内按第 4 节核原句，章节覆盖不证明剧情还原。

## 2 对标与差距

以授权片源和相同播放场景为准，记录平台、采样日期、时长、类型和受众。需要时效证据再按[当下语境](current-humor.md)核实。选相同剧情功能的段落，比较开场何时给线索、何时让观众改判、反应延续多久、哪种构图或声音使它生效。保留作品有意偏离的部分。每个差距给出证据时码、一个修改点和可能损失。不得把镜长均值当目标，或把播放表现归因于单项技术指标。

    python scripts/breakdown_tool.py measure EP01.mp4 --out 对标
    python scripts/breakdown_tool.py audio EP01.mp4 --out 对标
    python scripts/breakdown_tool.py profile 参考=对标 本片=本片测量
    python scripts/benchmark.py 对标/EP01.measure.json 本片测量/EP01.measure.json --edit 本片/timeline.csv

[测量脚本](../scripts/breakdown_tool.py)还可用 shots、subtitles、transcript，各子命令见 -h。保留原件，给工作副本带集号的唯一文件名，避免 profile 漏集。音轨有声比例包含音乐，识别字幕区域不等于准确转写。[双片对照](../scripts/benchmark.py)可另给 --ref-edl。只配同版本剪辑单，0.1 秒内对齐切点，edit_only 可能为同源连续取段，detector_only 可能为闪光或源内切点。实看再定。

单条视频需要查来源、镜头运动、分层制作方法、逐镜还原或换内容重拍时，转[参考视频复刻](reverse.md)。对照时保留自动切点与原剪辑单两份证据。

## 3 跨镜状态与连戏锁

将[三镜映射](../assets/shotmap.json)作为[晚饭工程](../assets/storylink.json)顶层 shotmap。带 direction_id 时沿用该关键拍的 expect、change、cause、visible、absent 与所属线初态。一个镜头有多拍时可不绑定单拍，手列本镜整体状态。独立使用时给 world，按 lane 建初态。before 在镜头开始核对，after 在结束写回，cause 必须摘自实际正文，另核是否真的完成。状态键取世界坐标，不能用画面左代替人物左。必要时先做[视线预演](design-tools.md)。

locks 的 from 和 to 均含端点。限定同一 lane，subject 出现在本镜 visible 时才逐字核查 phrase 和禁用短语 forbid。visible 可列物件。只锁必须稳定且本镜能看见的结构和颜色，别锁变化中的表演。参考图独立承担的特征另查[实际绑定](input-review.md)，不要把所有特征挤进正文。静态文本检查不能发现模型生成后新增的路人，实片另标。

## 4 原稿与合生检查

[合生校验](../scripts/shotmap.py)由制作编排器在核母稿时自动运行。适用逐镜标时、同场连续生成的计划。跨线交叉剪按同一生成条内的原始顺序列 shots，放映顺序仍查 edit。一个 job 就是一条生成任务。所有生成视频都要有镜次，已有文件不纳入。相邻同 job 仅限同场同线。单镜用一行镜号，时长含剪余。start、end 原样摘取实际镜内先后出现的短语。锁住关键反应前后的净时间。未标时的自然句、跨场长镜和其他格式保留原检查路径。

需要全稿逐段比对时加 source。依 script 顺序原样切 quote，含空白标点，映射 shot 和正文 proof。舍弃需已获改编权限并注明 omit 理由。覆盖字符不代表保住意思。重要句沿用工程 locks 的 speaker、at 和 event，核对进入剪辑后的动作及原句。素材回收后按第 7 节核镜次去向，模型实际镜长可能漂移。

## 5 变更影响与版本

    python scripts/impact.py 工程/director.json 候选计划.json

[只读比较](../scripts/impact.py)或 MCP preview_revision 输入已保存工程名和候选 plan。direct 为编译任务或配置变动，via 为依赖传递，check_cuts 为相关剪点，approved_at_risk 为已验收项，in_flight 非空先核旧单。比对计划不能检测同路径文件内容替换，另用 status 核文件摘要。review_story 单独核叙事，不能据此自动重生成。按返回 revision 更新，冲突重读。先检查能否复用已有采用区间。旧工程保留原版式兼容。

## 6 母版与字幕

[母版工具](../scripts/master.py)用于已复看的定帧率 SDR MP4 工作副本，验证一条视频和首条音轨。多语言、多音轨、HDR 另走专门流程。先确定交付目标，默认不加字幕，不改色。下例数值仅演示字段。

    python scripts/master.py review.mp4 设置.json 新目录

```json
{"script":"母亲说“你爸加班。”","cues":[{"at":[2,3.5],"text":"你爸加班。"}],"burn":false,"lufs":-16,"peak":-1.5,"match":[{"at":[0,1],"eq":[0,1,1]}]}
```

script 取已核准的放映顺序原文。cues 按实听成片秒填写，按序逐字查出处，另用 cutreview 核漏句、角色、语气和口型。默认导出 SRT，burn=true 才烧录，需 libass 和中文字库。复看竖屏裁切和遮脸。match 可选，eq 依次为亮度偏移、对比度和饱和度。先找同材质肤色、白点和主光比对，只修无动机跳变。按区间调节不替代自动跟踪或专业调色。给 lufs 和 peak 才做两遍响度处理，复测编码后真峰、响度、时长与帧数。issues 非空先复核。另出文件须重新实听实看并记录文件版本，不得沿用原片的通过状态。

## 7 审片和弃镜

### 判断与取舍

以授权、委托锁定项、当前版本实物和入口真实限制为边界。技术检查验证文件、时长与依赖，审片观察观众能否看懂、听清和感受到。抽帧可以提示异常，单独不能证明对白归属和动作过程。指标与观看判断冲突时，回看对应原速片段和上下文。证据不足把原因记为待查，保留待核范围。

| 当前判断 | 使用已有记录 | 处理 |
| --- | --- | --- |
| 已确认违背不可让步的要求 | blocker | 只在确实应阻止新提交时用 shoot，能在剪接解决的终验问题用 finish |
| 明显影响理解或情绪，尚可取舍 | major | 优先检查决定性动作、观众接收、缺口与替代剪点 |
| 局部瑕疵或风格偏好 | minor 或 note | 可随已有改动处理，不新增订单 |
| 有意留白、跳切、反常构图等 | 已启用目标审片时选 deliberate 并记录当前版本、区间、观察、作用和理由 | 说明保留比修正多传达了什么。不能豁免授权、硬约束、未关闭阻断或必需证据 |

例如同样的两秒停顿，产品演示已经读清且无新变化可缩短，母亲认出孩子后欲言又止可保留，教学中若挡住关键手势应先换可见角度。先看素材是否已有正确动作，能换剪点就重剪，能换现成素材就替换，确实缺关键事件才评估补拍。用户只要判断时止于建议。

工程有需要才在 plan 顶层加入 inspection。[问题复核](../scripts/inspection.py)统一输出工作台和执行端的分级结果。无需把同一发现再抄成一份表。已声明的 inspection.targets 按当前版本逐项核实，pending、repair 仍待处理，keep、deliberate 需给证据。未声明的专项不临时加为交付条件。

```json
{"require_uses":true,"issues":[{"id":"R1","level":"major","stage":"finish","shot":"S1","at":[2,3.5],"evidence":"原片有尾字，导出被截","cause":"声音出点","fix":"保留原声尾部"}],"uses":{"S1":{"clip":"A","src":[1,4],"reason":"保住原句"},"S2":{"clip":"A","src":[5,8],"reason":"手停顿"},"S3":{"clip":"B","src":[1,5],"reason":"推碗后才切"}}}
```

shoot 阻断项会暂停工程新提交和领取，仍能查单、收片与修改。finish 阻断项只在最终通过前拦截。复看后填 closed 具体结果及 version。require_uses 仅对已登记 shotmap 有效，按镜号登记代表采用区间或 {"omit":true,"reason":"具体原因"}。用实际源秒，另核每次复用。版本更换后重开受影响项，保留旧证据。复盘只沉淀已验证的场景条件、改动、得失和适用范围，不固化某平台的费用与热梗。

## 8 只读工作台

inspect_storyboard 的 workflow.path 按实际任务区分素材制作和已有文件，focus 只提示本案已登记的专项。review.disposition 区分阻断、建议和必填取舍缺口。它不判断成片已经通过。工作台单次构建只编译一次，复用同版预演、尺寸与问题记录。修改输入、切换版本或另开执行请求会重新核查。

    python scripts/studio.py 工程/director.json 新工作台.html --media

[工作台](../scripts/studio.py)接受计划或工程，按[页面模板](../scripts/studio.html)生成离线快照，不开服务。项目内媒体只在 --media 时引用，分享时移除本地路径、私人剧本和未授权素材。可加 --budget 指向本轮实际[联合分段输入](../assets/route-study.json)，只显示模拟汇总，非已消费金额。MCP inspect_storyboard 接收 plan 返回结构摘要。每次修订重新导出，不能把快照当可编辑状态源。

章节索引及成片拆解脚本取自 [zenstory-ai/drama-skills](https://github.com/zenstory-ai/drama-skills)，分别为 short-drama-novel-analyze 和 short-drama-breakdown 下的原始脚本，保留 [MIT 声明](../scripts/drama-skills.LICENSE.txt)。其他实现以本技能工程为准。
