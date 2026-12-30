# 怎样把一条委托变成几种完全不同的片子

按需查看 [题材](atlas-genre.md) ｜ [片型和交付](atlas-form.md) ｜ [画风](atlas-style.md) ｜ [招式](atlas-fx.md) ｜ [模型对照原稿](../assets/atlas-models.json)。只查当前镜头需要的行。也可调用只读 prompt_guide(brief, model, mode, palette)，只填 brief 就能按词查。命令行在技能目录运行。

    python scripts/prompt_atlas.py "惊悚奇幻，写实3D，领域，第一人称" --model "可灵4.5" --mode first
    python scripts/prompt_atlas.py "黏土喜剧GIF" --fx 影缚术 --model Wan2.6 --mode first
    python scripts/prompt_atlas.py "*"

题材决定何时让观众知道什么。片型决定长度、信息密度和如何停。媒介决定物体能怎么动。能力决定角色多了一种什么选择，另一方失去什么。只挑相关的维度。查不到的照常设计，不把近义词硬塞进片子。比喻只借相似处，保留实拍主体。布偶看接缝，针毡看纤维如何压实，刺绣看针脚，织锦看花纹和布一起变形。style_guide 缺少专门档案时可从 materials 取补充。资料中的人物、道具、示例时间都可以换。只要求正文时直接交稿。

## 先写一件能被看懂的事

试一个动作。楼道里有人关门，门缝却出现在楼下。可以怎么拍？

- **喜剧**　保安把两扇门用胶带贴住，坐回椅子。椅子沿正中打开，保安下沉半截，还腾出一只手替楼下的人按住门。包袱留给那只手。
- **恐怖**　关门声在脚下响。镜头停在瓷砖缝上，门外的湿脚印从缝里一枚枚挤出来。最后一个脚印只有前脚掌，正踮脚靠近。直到切黑都不露来人。
- **惊悚**　观众先看到楼下有人将细铁片插入新门缝。切回楼上，锁舌被一点点顶回去。主人还在摘钥匙。交替插片与响声，给一次察觉的机会。
- **奇幻**　孩子把冬天夹在门后。楼下有人推开门缝，雪像白绒毯一样卷到脚边，孩子只得踩住毯边让对方过街。
- **纯视觉循环**　门缝变成航拍河道。两岸向内合拢，最后一条水面缩回原处，门把手正好压下。用同方向的窄竖线藏接点。无需补人物动机。

**换材料再写一次**　写实三维里，钢制门框转动时，拉丝反光沿倒角移动，受力侧先刮下一线墙灰。黏土里，两片门先压出一圈泥边，开门拉断短泥桥，第二次合拢把泥桥压回原凹槽。首图要留出门框、接触面、移动空间和一个能验证变化的参照。检查运动是否真的依赖这些材质。

**发明库外能力**　把片中原有物件的一种性质借给另一件。再想一次会被误用的条件。比如“把重量押在称呼上”。机械师在货箱上写下吊车编号，货箱浮起，远处吊车的轮胎一起瘪下去。对方转动编号牌，配重转回，货箱砸穿原先的掩体。无对手可只拍尺度、受力、传递、消退。具象变化可以配合法阵、符文、火焰和辉光。

**同一技能换玩法**　仙侠剑阵以第一柄剑的轨迹引路，敌人故意用盾掀偏它，后排飞剑在山壁留出临时踏脚点。改成俯视游戏时，先让一排瓦翘起指示路径，角色踏到不会翘起的瓦上，偏转第一剑后那条安全路径也跟着转。改成像素风时让瓦在几种整像素轮廓间切换，命中留一格顿挫，安全区边线始终能辨。第一轮只检验能否看出可躲时刻、命中和下一次输入的机会。

**交锋、变身和连续转场**　单体变化看中途的支撑、材料和尺度。[战中变身](action-sequence.md)再看谁抢到了空当。战斗不要人人等对方播完一套招。做[连续转场](visual-flow.md)时把上一击留下的破洞、偏转弧、折起的墙当下一空间的入口，跟同一个物件穿过去。长段分开生成时先确定接缝的方向、速度和遮挡。回片对不上可在接触点切。

## 同一事件怎样分模型写

写法研究也参考 Iris 项目收录的 [Serge Shima](https://sergeshima.com) 的 [visual-skills](https://github.com/smixs/visual-skills) 中关于体裁、物理后果和多模型的思路，原作采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。这里按本地制片阶段与真实输入方式重新归纳，场面和招式重新创作。

固定雨巷里伞骨翻转带动屋瓦、瓦墙挡住屋脊兽、卡扣脱开后漏雨。文生必须自己建立场面。对比用的首帧假设为湿黑伞已撑开，拇指抵扣未推，檐上瓦兽蹲伏。两个版本都要保住动作的原因和代价。真实委托换成用户的事件、首图和给定约束。缺附件就不给它编号。以下是写作依据和导演取舍，不能据此判定平台支持某模式、时长、声音或字段。

| 入口与原始依据 | 写法如何变化 | 最后看哪一点 |
|---|---|---|
| [Seedance 2.5](https://docs.volcengine.com/docs/ark/seedance-2-5-prompt-guide?lang=zh) | 文生用时间段组织不同事件，短镜自然叙述也行。多参按实传顺序让角色图管身份，动态参考只借发力，转场另写。编辑与延长先分清源片及保留范围。 | 不能把参考样片中的场地搬进来。动作已经启动就别再列一遍起手。 |
| [HappyWan](https://help.aliyun.com/zh/model-studio/happywan-video-generation-prompt-guide) | 一句说明整体事件，再按路径和空间安排各镜。布局预演保留镜位、运动和接触点，白模上哪些部分换成瓦和伞要写明。 | 核对合成后的相对比例、遮挡顺序、材质。 |
| [可灵 4.5 Preview](https://kling.ai/feature/kling-4-5-preview) | 分开轻伞和重瓦的启动，等后脚触地或离地再切，见[动作调度](https://kling.ai/blog/kling-4-5-preview-ai-anime-video-generation)。 | 网页 Keyframes 只选文生、首图或首尾，无中间帧和 Omni。 |
| [可灵 4.0](https://kling.ai/quickstart/kling-4-model-user-guide?lang=en) | Omni 指明哪个主体、空间和动作分别借自哪份素材。改原片才写 `Edit @Video1`。Keyframes 在时间轴放图，见 [keyframes 绑定](engine.md)。用中间画面分出谁先动。 | 网页两模式互斥。Flash 不继承标准版时长、首尾成对或多关键帧。音色档案与音乐、拟音分开。 |
| [万相 3.0](https://help.aliyun.com/zh/model-studio/wan3-video-generation-prompt-guide) | 先分清用视频借动作重拍、编辑原片还是向哪端延长。多镜写动作时段，保留关键接触。 | 看百炼实际 media 和正文意图，图、视频、音频分别计数。 |
| [万相](https://help.aliyun.com/zh/model-studio/text-to-video-prompt) | 文生给主体、场景、运动和审美控制。单首图重点写主体与摄影机怎么动，物体向上翻时相机如何跟上。 | 不能把 HappyWan 和 Wan 混为同一套协议。 |
| [MiniMax H3 基础](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/base-en.txt) 与 [全参考](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/ref-en.txt) | 基础文生用英文三字段，首帧和端帧按规范另加图像对齐行。全参考用六字段，先分清实体定义、素材编号和保留程度。对白留原语种。 | 首尾成对用 Picture 1、Picture 2，单尾的 <Picture 1> 对齐实际末镜。[h3 文件编号](model-transfer.md)与主体、说话人独立。 |
| [Veo](https://docs.cloud.google.com/gemini/platform/models/video/best-practice?hl=en) | 文生以机位和动作建立空间。图生将主体运动、相机运动和环境响应分开。能收声时单写声源及先后。 | 无声交付去掉声音提示，转用可见反馈。 |
| [Runway 文生](https://help.runwayml.com/hc/en-us/articles/42460036199443-Text-to-Video-Prompting-Guide) 与 [图生](https://help.runwayml.com/hc/en-us/articles/48324313115155-Image-to-Video-Prompting-Guide) | 文生补布局与主体，图生用短称呼和正向运动，从简单运动逐层增加。 | 试删争夺主动作的副运动，挑一个机位走通。 |

多模型先提取同一场戏不能丢的因果、对白与起止状态，合上旧稿分别写。新模型查可用入口、当期官方范例及实际回片，再按[同场换入口](model-transfer.md)核长度、参考符号和交付语种。不确定时可交便于移植的自然语言稿，标明待核处。正式生产按实传能力选，不从示例推销新连接。

## 工程里怎样接

V2 的 scope、story 顶层和 shots 中单个镜段可选填 `"palette":{"genre":["奇幻","喜剧"],"style":["黏土"],"form":["GIF"],"fx":["影缚术"]}`。无须用户填表。按委托、全片、故事、镜段依次逐项覆盖，空数组清除该项。名字允许自拟。options 是多个候选，仅在需要时选用。分段设定只对那一段有效。按需保留原有 craft、experiment、实体状态与剪辑方案。

scope 可给真实 video_model。分镜行可分别给 video_model 和已核实的 video_mode。text 文生、first 首帧、last 单独尾帧（@图片1，uses 标「尾帧」）、ends 首尾（在 uses 标「首帧」「尾帧」，分别绑 @图片1、@图片2）、reference 多参、edit 编辑、extend 延长。plan 时按 atlas.routes 与 by_shot 分别撰稿。已注明输入方式的段落会核对工程实际模式。预检和审片按实际型号及附件复查。未填时不猜。只有正文的委托不建工程。

首尾回到同一画面时，先核实入口能用同图（[方舟的两种角色说明](https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh)）。托管分镜选 video_mode=ends，refs 只列一次现场图，uses 给它「首帧」「尾帧」。两个用途都要实图验过。计划把 @图片1、@图片2 绑到同一 ID，仍按两个槽计。两端人物或道具状态不同就用不同图。回环还要对准运动方向和速度，图相同不能证明循环顺滑。

同一段 5 秒的原片，向后续 2 秒，先接片尾的受力状态。“弯着的伞骨弹直，铜环沿栏杆向右擦出一道白印。”[百炼万相 3.0](https://help.aliyun.com/zh/model-studio/wan3-video-generation-guide)可另附湿石参考，正文明确延长视频，指定时长可填总长 7。[百炼 HappyWan](https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference)的 extend 只传原片，单向只回新增段，时长填 2。若用户指定必须用纹理图，保留要求另择可接收的工序。接口 duration 与本地排演窗口分开，按入口核对，回片后再量实际入点。

`python scripts/prompt_atlas.py --demos` 对各份手写文生稿做本地 plain 编译，供对照最终文本。单端对照看图册或 first、last 查询。有[指定尾帧的入口](https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference)才按相应方式绑定。plain 负责去内部栏目，提示词重写、语言选择与取舍由导演完成。模型名是查写法的索引，不是可直接下单的型号清单。

## GIF 交付

先在目标显示尺寸上检验静音轮廓，给包袱一个看得清的停顿。决定用闭环动作、遮挡换位还是同形硬接。选遮挡物时试想它能否沿当前机位的视线自然盖满画面。比如俯拍手套比仰拍鞋底合适。短到只够一轮反制时，直接从法术成立开始。倒放只适合物理和笑点都可逆的片段。匀速循环首末重复时试去掉一个端点，故意停顿可留。动作先在片中走通，循环编码不能修复动作断点。授权本地片段已有后可用 FFmpeg 和 ffprobe 导出。

    python scripts/gif_delivery.py input.mp4 reaction.gif --start 0.5 --seconds 2 --fps 20 --width 480

生成新文件，整段取色，静音无限循环。起点相对画面轨，区间不借更长的音轨。GIF 的每帧停留时间以百分之一秒为单位，总时长就近取整，帧数按目标帧率就近选择且每帧至少占两格。剪点落在定格内，从当时显示的画面开始。支持 framehash 时复解 GIF，提示跨缝连续相同的画面及停留时间。没提示也要看动作方向和速度。降帧漏掉一闪而过的动作时，可追加 `--keep 2.48`，保留原片画面轨第 2.48 秒的姿势。可重复指定，秒数从画面轨开头算，上例范围是 0.5 秒至 2.5 秒前。首格留给入点，其余取就近的输出格，两个时刻抢同一格时提高帧率或择一。结果 `kept_source_seconds` 按从 0 起的输出帧号列出源秒。复看动作是否变急或变慢，连播三轮再交。平台只接受短视频时沿用同一剪点另交对应格式。
