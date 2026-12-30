# 回片状态对照

## 角色与战损局部对照

先看原片，分清“换了一个人”“同一个人换了造型”“同一造型换了光线”。对照母图、当前版本、相邻采用点。逐人看入镜、运动峰值、遮挡后首次清晰露出和出镜。战损同时看破口与关节的相对位置、形状、活动范围。按人物自身左右判断。转头、反打、透视变化、遮挡、妆容或运动模糊使两处不可比时改看同角度原件。没有可靠依据就标出限制，不把脸不可见写成脸一致。

托管 review 有 identity_checks 时，在 result.identity_seen 里按其键逐一填对象。sha256 为对照图版本，seen 写实际核对到的特征，limit 写能确认的范围和局限。核视频还填 event（从指定 events 选择实际拍）和 at（该拍 story_seen.span 内的源秒，含起点不含终点）。同一拍核损伤前后两个版本，前态取证须早于后态。静图无须时码。保留逐拍 states，检查动作与持物能力，不限于外观。例：

```json
{"identity_seen":{"torn":{"sha256":"替换为验收原件哈希","event":"回场","at":5.42,"seen":"右肘上方缺角朝腕，布边外翻","limit":"侧身可核袖口，脸被斗笠遮挡"}}}
```

### 可选的只读检查

观察可疑时调用 inspect_media，key 为本工程待审或已验图、视频。options 示例：

```json
{"cast_check":{"subject":"阿芸","against":"torn","reference_box":[0.32,0.41,0.18,0.23],"other":"yun","other_box":[0.31,0.40,0.19,0.24],"samples":[{"at":1.2,"box":[0.45,0.36,0.19,0.24]},{"at":2.6,"box":[0.51,0.38,0.19,0.24]}]}}
```

against 选本工程同主体、同类的已验图。核身份选母图，核战损选当期图。other 与 other_box 可省，填时用于检查是否更像旧版或另一造型。历史工程的原件须按准用范围在本工程登记后才能作为工具对照。框按各自画幅左上角 x、y、宽、高归一化到 0–1。每次只比一处同侧同尺度的区域，参考若为四视图须框单个可比视角。视频选 1–12 个递增源秒，移动时逐帧重定位框；静图仅一项，省去 at。工具读取实际帧，返回 pts 与版本，不创建新图。要连续追踪整个区间仍用下文 guards。

structure 和 mirrored 分别是按原方向、横向翻转对照的局部亮度结构相关值。接近 1 仅表示框内纹理分布接近，负数也不等于换人。rgb_delta 是回片减对照。低纹理返回空值。明暗、色彩或结构偏移、另一版更接近等都只提示复看。阈值是工程启发式，未用真人数据标定。算法不识别人脸、不自动确定部位、不将背景相似度当成身份结论。无警告也要看原片。先核框位置，再查光线与侧别、附件版本、实际动作。若只有局部证据，不能外推整段。出现明确错误退回最早失真环节，禁止据分数自动重投。

对照思路参考 [Nagacash 的逐镜复核](https://github.com/Nagacash/character-continuity-skill/blob/main/skills/character-continuity/SKILL.md)与[抽样脚本](https://github.com/Nagacash/character-continuity-skill/blob/main/skills/character-continuity/scripts/contact-sheet.sh)。本地按动作选点，在内存对照，不使用固定采样秒数或安装额外依赖。

## 持续状态

接在[实帧取证](framepick.md)中。先从分镜变化表提取应保留的结果、发生时刻和可见部位。看实际回片确定变化完成的源秒数，与计划落点分别记录。已知结果的镜头优先调用带 guards 的 inspect_media。比如门碎后看缺口与墙边，角色负伤后看袖口和伤处，剑折后看断口，灯熄后看受光墙面与积水。多处证据独立检查。低成本方法只比较局部外观，无法推断人物身份、道具所有权、照明动机或故事含义。

## 从分镜到实帧

在原来的收片环节完成。先读 production_status.jobs 对应待审视频的 watch_list。剧本映射、分线与镜号、入态、变化后应看到的细节、持有关系、遮挡和依赖后镜分别列出。keep 核对持续状态，hidden 查重新露出的位置，change 查变化过程和结果。计划动作窗口只帮助定位，不能替代实测秒数。清单来自已登记的方向表与分镜表，缺少登记时先对照剧本补充，不能凭运动猜角色。

1. 对持续变化镜用 inspect_media 的 options。普通对话或无持续变化的镜头无需此步骤。

       {"auto_watch":true}

   默认读唯一采用区间，否则用源片全长。存在多个采用段、超过 20 秒或 720 帧时加 handoff 分段，长动作保留衔接重叠。watch_only 只供找框，不能派生。打开 review.html 看起始帧、变化前一帧和变化样本。候选按同镜局部差异排序，最多六个，R1 不保证就是主角。系统先看同一镜段前两帧，再找连续三帧相对稳定、至少两个相邻单元产生变化的区域。全幅闪光、运镜和快速遮挡易误判。没有框也要查清单。跨切点重新找框，必要时用下方的跟踪或对照图。对于开场已损坏的道具，比较上一条经确认的参考与当前结果，不能把现在的第一帧当完好对照。

2. 亲看原帧确认区域、角度、变化时刻和状态键。以下为合成断剑例，仅在 R1 确实覆盖剑身变化且没有后续切镜时使用。

       {"confirm_watch":{"folder":".cine/实际返回的目录","bind":{"剑身":"R1"}}}

   这会在同一工程版本、视频版本和观察区间重查。确认过的变化若出现疑点，系统自动登记 watch_hold。只确认一处不代表其他部位合格。持剑手、衣袖和地形逐一核对，没看到的状态不可填入 use_frames。若需要换框、移动跟踪、跨镜参考或多个部位同查，使用手动 guards 并在 options 同级加 enforce_watch 为 true，获得相同的暂停保护。单独 guards 仍用于只读试查。

3. 以 watch_wait 为准。相关来源回到待审，限制依赖分支领取、提交、继承、验收与相关成片输出，保留已完成的文件、已发出的订单和无关分支。工作台快照需刷新。仅重新抽帧、一次正常扫描或旧验收记录不能解除疑点。实际复原按原有拒片、检查影响、局部补镜流程处理。若属误报，重新核实 watch_hold.issues 每一项后用 review_media 提交同版 sha256、accept 为 true、具体观察 note 和 resolve_watch 为当前 watch_hold.id，共帧仍需 observed_states。禁止自动填入观察或把疑点当作已修复。已暂停分支先复核上游，再放行后镜。

合成断剑片的唯一采用段从 0.5 秒开始。自动区域在源片 1 秒发现变化，确认剑身后在 3 秒发现短暂复原。真实动作片《断流》B 版 12–16 秒检出多个区域，切镜前的框不允许跨镜使用。仅通过色块差和位置估计找框，不自动判断断口归属或物理成因。

## 调用

inspect_media 的 options 示例，使用《断流》B 版测试的归一化框。替换为本片实际坐标。

    {
      "handoff": [12, 16],
      "guards": {
        "水带局部": {
          "box": [0.5, 0.55, 0.12, 0.25],
          "start": 13.75,
          "old": {"n": 6, "box": [0.5, 0.55, 0.12, 0.25]},
          "new": {"n": 49, "box": [0.5, 0.55, 0.12, 0.25]}
        }
      }
    }

- 先看原帧选两个有代表性的样本，不要拿未经确认的生成末帧当真值。n 是本次 handoff 内从 0 起的解码序号，改变区间起点后须重新定位。start 是源秒，从此刻起直到区间末尾都应保持新态。开场就要继承时，从入点查起。特意修复或闪回时分段。最少检查两帧，样本自身不能单独证明结果。
- 跨分镜时优先将 old 或 new 中的 n 换成 job，引用已验收的工程图片任务（含已入库的前镜继承帧），每张图独立标注左、上、宽、高。选同一实物、相似视角与明暗。对照图版本在提案和继承时复核。镜位变化大时先定位对应部件，补合适视角的已核准对照或人工验收，禁用原坐标硬套。
- 固定机位可用 box。主体移动改用 track，填同次 [tracks](pointtrack.md) 的对象名，去掉目标 box，两张参照框保留。遮挡与换镜后重新定位。固定框仅从 start 所在机位开始有效，后遇切镜候选即停止。若跟踪过渡有缺口，先逐段复看，避免用后面的稳定段覆盖前面的疑点。
- 每段不超过 20 秒、720 帧、6 个部位。命令行可用 python scripts/framepick.py 原片.mp4 新目录 12 16 --guards 检查.json，文件只放 guards 内部对象，命令行用 n 对照。工程任务和追踪用 inspect_media。

## 结果处理

打开取证目录 review.html 复核原帧，guards.json 保存完整时间序列。绿为接近新态，红为接近旧态，黄为无法判断，灰为切镜或丢失。每项汇总最多五段，详情看 trace。consistent 只恢复候选资格，继承仍需检查画面、源片、角色和剧情阶段。连续至少两帧接近旧态标为 old_like，单帧异常、切镜、失跟或陌生外观标为 uncertain。任何一处非 consistent，本次所有候选取消。普通只读检查只影响本次提案，确认找框或明确启用 enforce_watch 时还会登记到工程。不要重跑无检查版本绕过疑点。

先核框偏移、光色、焦距、遮挡和时间，必要时改用随动框。证实回退才考虑缩短采用范围、换现成镜头或补拍。修后用相同对照复测，并检查受影响的后镜。禁止凭像素距离自动验收、提交付费任务或改原片。

## 复核和局部返修

沿用同一次 inspect_media。用项目状态键命名检查项，例如 剑身，也可在局部框内用 state 指向该键。每个检查项只覆盖一处证据。检查前读变化表，列出目的镜依赖的所有可见状态，包含此次未发生变化但必须沿用的部分。正反打分别标框，无法确认的部位保留待核。

1. 异常时读 repair.findings。first 定位第一处异常，focus 另找连续新态后至少两帧接近旧态的区间，即使在第六次异常之后。next_new 记录紧接的再现时刻。切镜重标、跟丢查遮挡、开头仍像旧态先核变化落点。有纹理的局部整体变亮或变暗会提示查光照，仍不放行。低分辨率相似度不能判定剑是否真接回或哪只手持剑。
2. repair.preview 自动从所有检查项都已开始、首次异常之前的连续区间重新选帧。至少留三帧，须保有对照帧、清晰度、跟踪和运动余量。无解看 hold。所有备选均无 rank，不能传给 use_frame 或 use_frames。protected 提示提前结束会涉及的 state_window。即使为空也先核台词、动作结果、声尾和剪辑事件。需要后半段就换证据或局部补镜，不能直接删尾。
3. repair.scope 按当前工程推演两种改动。确认仅派生参考不合用时，按 drafts 保留母图特征并只修对应部位，查看 if_assets_replaced 与可保留的 siblings。若源片本身确有错，则看 if_source_replaced 和需单独复核的共帧接缝 recheck。状态键无法精确对应待派生目标时保留 unmapped，不猜测。这里只给预估，不会撤销现有验收或改排队状态。正式改动还须重算影响、在途订单和版本。
4. 修好后按真实采用范围重新核查，确认变化全过程和下一镜入口。若反复出现同一错误，核对分镜入态、参考版本和出态停留，再考虑重新生成。合成断剑回归例见 scripts/test_handoffplan.py，3 秒复原、3.66667 秒重新折断，最后一帧正常仍拒用。另测跟丢、闪变、照明、迟发回退、共同区间和共帧影响，见 scripts/test_visualfix.py。

参考公开可读的 [Generated Media QA](https://github.com/calesthio/generative-media-skills/blob/main/skills/production/governance-delivery/generated-media-qa/SKILL.md) 和 [Quality and Repair](https://github.com/sjinn-ai/seedance2.5-skills/blob/master/seedance-25/references/quality-and-repair.md) 区分证据与返修范围。[CoTracker](https://github.com/facebookresearch/co-tracker/blob/main/cotracker/predictor.py) 将位置和可见性分开处理。此处复用本机跟踪状态和已有帧记录，不复制外部代码或引入模型依赖。

## 方法与验证

本轮参考公开可读的 [Continuity QC](https://github.com/Emily2040/seedance-2.0/blob/main/references/continuity-qc.md) 和 [Multi-clip Continuity](https://github.com/raphaelbgr/ai-video-prompting/blob/main/skills/multiclip-continuity/SKILL.md) 区分计划、观察、逐镜接缝与重做范围。对照 [OpenCV 模板匹配示例](https://github.com/opencv/opencv/blob/4.x/samples/python/tutorial_code/imgProc/match_template/match_template.py)，已有局部模板时复用跟踪，未知区域先做时序分区。没有复制上游代码或下载权重。复测见 scripts/test_watch.py 与 scripts/test_handoffplan.py。

[Video QA](https://github.com/github774/claude-video-studio/blob/main/plugins/video-studio/skills/video-qa/SKILL.md)（MIT）将机器检测与目视复核结合。[VBench](https://github.com/Vchitect/VBench/blob/master/vbench/background_consistency.py)（Apache 2.0）比较首帧与相邻帧的特征，剧情要求破坏时首帧可能正是应排除的状态，因此改用两份明确的对照样本。[PySceneDetect](https://github.com/Breakthrough/PySceneDetect/blob/main/scenedetect/detectors/content_detector.py) 及[测试](https://github.com/Breakthrough/PySceneDetect/blob/main/tests/test_detectors.py)（BSD 3-Clause）强调差异和切点定位。沿用本地灰度切点候选，闪光、快速运动可能误报，等亮度切镜可能漏报。未移植外部模型或加载权重。

独立实现采用 160×90 RGB，每框按 6×6 分格取色，每格四次采样。新旧平均通道差低于 10 时拒判。最近距离至多为 36 与对照差 55% 中的更小值，远近差至少为 4 与对照差 18% 中的更大值。阈值是保守经验值，未按所有画风标定。纹理过小、运动模糊、反光与构图改变都可能干扰判断。

《断流》两条独立回片都选取源片 12–16 秒，从 13.75 秒开始检查。以各自 frames.json 的 sha256 确认片源，切点与对照帧不能在两条回片间通用。

| 片源 | 切镜候选 | 对照说明 |
| --- | --- | --- |
| A 版 | 14.7083 秒 | 原状态对照报告在此暂停 |
| B 版 | 14.9167 秒 | 近景转远景。切前备选 14.8333、14.7083、14.5833 秒仅供复看 |

两版截到 14.7 秒都保留待审候选。故意提前到 12.05 秒只能验证起点过早的反例。中途复原后再恢复用合成序列覆盖，见 scripts/test_statewatch.py 和 scripts/test_handoffplan.py。
