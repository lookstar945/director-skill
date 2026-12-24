# 实片对照与审美复看

有正式工程、指定复刻窗口或实听交付要求时，按[终验与版本对照](final-conform.md)把证据落在当前时间轴。

## 两支片怎样对照

任务只给参考片时，先做[逆向拆解](reverse.md)。已有两版且只问差距时可直接取有代表性的成对窗口，不必完整重跑。先按原工程、台词落点或视觉事件确认对照关系。允许一镜对多镜、事件顺序变化或不同净长。原 compare 给出的顺序候选须重看，缺镜就记录缺失，不能强配。涉及来源、授权与真实人物时沿用委托范围。

    python scripts/pairreview.py 参考.mp4 实片.mp4
    python scripts/pairreview.py 参考.mp4 实片.mp4 配对.json 新目录

第一条只显示两片的摘要、尺寸、时长和有无音轨。第二条用本机 FFmpeg 和 ffprobe 读取原片，配对文件填实际哈希和片内秒数。例：

```json
{"hashes":["参考摘要","实片摘要"],"matches":[
  {"id":"两次停手","reference":[1.2,5.7],"candidate":[0.5,6],
   "keep":"伸手后先犹豫，听见声音才缩回","change":"允许改人物和房间","question":"缩手是否早于声源？"}
]}
```

每窗 0.25 到 60 秒，长片按事件分组。输出 index.html、metrics.json 和本机预览片，含原片内容，注意存放范围。转码预览仅为对位，精确色彩、近黑、锐度、口型与帧边界看原文件。曲线各有自身秒轴，4 Hz 降采样读取整体亮度和相邻帧颜色变化，不能判断动作身份、剪辑好坏、镜头运动类型或 HDR 亮度。混音每 50 毫秒看一次能量，缺音轨与静音不同。起始偏移不明时标待核。自动输出保留 verified=false。

**看图与听音缺一项就分别说明。** 先完整原速播放，再逐窗口核唇、手、重音、关键字、镜外声与字幕。可以使用当前工具已支持且本次允许的音视频理解、文字识别、语音转写或用户已有的带时码字幕、分轨与剪辑单。绑定来源和版本。外部服务需要实际授权与可用接口，不因升级默认上传。只有混音不能凭响度判断说话人。自动识别的名字、画面文字和口音先回听。既未听也无可靠证据时保持待核，不声称还原了对白。

## 审美判断如何落地

1. 先在目标观看尺寸原速看一遍，写出第一眼看谁、最先听见什么、观众何时改变判断。只选委托相关的维度。广告看产品辨识和证据，舞蹈看重心和节奏，纪实看事实边界，复刻看承诺保留的关系。主动替换是设计决定，不自动算失真。
2. 对角色辨识、构图、美术光色、镜头动机、表演、音画、特效、叙事、节奏或复刻还原，给出**时码、可见或可听证据、观众影响、判断及其理由**。例如 2.1–2.8 秒新娘瞥向门外但亮窗先抢眼，观众提前看见来人；先试压窗或重选反应入点，保住瞥视。不要给没有依据的统一审美分。
3. 为最重要的判断找反证。静音看构图和表演，单听查信息顺序，缩图看焦点，连续三轮查循环。对照另一个同预算版本，说明修法可能损失什么。故意不连贯要查观众是否看得懂、规则能否收回。错误先定位到剧本、资产、表演、入口、模型执行或剪辑；证据不足不归咎模型。优先用现成素材、剪点、声桥、局部调色。只对确实缺证据的部分提出补拍。
4. 实物技术差异沿用 cutreview，已知阻断项沿用 inspection.issues。新建项目可选 inspection.targets，例如 `["动作交接","纸面风格","循环接缝"]`。只在要逐项验收时启用。启用后必须对该片填写证据才可 finish，单次审片也可用只含 inspection.targets 的独立计划文件。没有启用的旧工程照常。不要用例子冒充实测。

    python scripts/critique.py 成片.mp4 计划.json 审片.json --init
    python scripts/critique.py 成片.mp4 计划.json 审片.json

模板带成片摘要。每项 at 为成片起止秒，observation 为事实，effect 为影响，reason 为选择依据或具体修法。decision 使用 keep、deliberate、repair、pending。后两种返回非零，保留未完成项。独立核验不批准成片。原生工程按当前 review.mp4 初始化，在原 finish 的 sha256、note 之外加 critique，值为审片文件内容。输出文件变动需重新核验。只改创作约束或审查目标而输出未变时，重新判断受影响内容，不自动重拍。

## 方法来源

所有选择器、审片工具与检查逻辑为本地实现。以下用于理解做法，示例命令、输出格式、固定时限和远程供应商不随参考导入。

| 阶段 | 研读材料 | 采用与取舍 |
| --- | --- | --- |
| 画风 | [插画证据分级](https://github.com/wuyoscar/GPT-Image2-Skill/blob/main/skills/get-prompt-from-image/references/illustration-style.md) | 分开主媒介和局部材质，延伸到动作时的边缘变化 |
| 片型 | [商业片](https://github.com/fal-ai-community/skills/blob/main/skills/commercial/SKILL.md)、[UGC](https://github.com/fal-ai-community/skills/blob/main/skills/ugc/SKILL.md) | 以可见产品证据和真实性约束组织节奏，避免强制所有题材第一秒喊卖点 |
| 复刻 | [视频逆向](https://github.com/LunarXuan/video-prompt-reverse)、[迭代记录](https://github.com/LunarXuan/video-prompt-reverse/blob/main/scripts/closed_loop.py) | 绑定源版本、限定差异范围。保留演绎判断，不跟随自动轮询或重复付费 |
| 运动 | [运动设计](https://github.com/Emily2040/seedance-2.0/blob/main/skills/seedance-motion/SKILL.md) | 主体、动作阶段与后果联动，去掉专属入口假设 |
| 陌生风格 | [美感提取](https://github.com/nkuCarrie/aesthetic-extractor-skill/blob/main/aesthetic-extractor/SKILL.md)、[图像迁移](https://github.com/wuyoscar/GPT-Image2-Skill/blob/main/skills/get-prompt-from-image/SKILL.md) | 用换主体试验识别能迁移的规律，参考各自只管一部分 |
| 模型 | [提示词路由](https://github.com/Square-Zero-Labs/video-prompting-skill)、[预检实现](https://github.com/bytedance/deer-flow/blob/main/skills/public/video-generation/scripts/preflight.py) | 入口与模式一起核验，依据真实限制，不照搬平台通用字数 |
| 评价 | [审片流程](https://github.com/Amal-David/awesome-video-skills/blob/main/skills/video-quality-review/references/guide.md) | 技术、创意、实际播放与交付判断分开 |

Square-Zero-Labs 项目查到 Apache 2.0，nkuCarrie 项目仅作公开资料阅读，其余表中仓库核到 MIT。授权按采用版本重新确认。
