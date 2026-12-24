# 回片状态对照

接在[实帧取证](framepick.md)中。先从分镜变化表提取应保留的结果、发生时刻和可见部位。看实际回片确定变化完成的源秒数，与计划落点分别记录。已知结果的镜头优先调用带 guards 的 inspect_media。比如门碎后看缺口与墙边，角色负伤后看袖口和伤处，剑折后看断口，灯熄后看受光墙面与积水。多处证据独立检查。低成本方法只比较局部外观，无法推断人物身份、道具所有权、照明动机或故事含义。

## 调用

inspect_media 的 options 示例，使用《断流》测试的归一化框。替换为本片实际坐标。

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

打开取证目录 review.html 复核原帧，guards.json 保存完整时间序列。绿为接近新态，红为接近旧态，黄为无法判断，灰为切镜或丢失。每项汇总最多五段，详情看 trace。consistent 只恢复候选资格，继承仍需检查画面、源片、角色和剧情阶段。连续至少两帧接近旧态标为 old_like，单帧异常、切镜、失跟或陌生外观标为 uncertain。任何一处非 consistent，本次所有候选取消。只对本次启用检查的提案生效。不要重跑无检查版本绕过疑点。

先核框偏移、光色、焦距、遮挡和时间，必要时改用随动框。证实回退才考虑缩短采用范围、换现成镜头或补拍。修后用相同对照复测，并检查受影响的后镜。禁止凭像素距离自动验收、提交付费任务或改原片。

## 方法与验证

[Video QA](https://github.com/github774/claude-video-studio/blob/main/plugins/video-studio/skills/video-qa/SKILL.md)（MIT）将机器检测与目视复核结合。[VBench](https://github.com/Vchitect/VBench/blob/master/vbench/background_consistency.py)（Apache 2.0）比较首帧与相邻帧的特征，剧情要求破坏时首帧可能正是应排除的状态，因此改用两份明确的对照样本。[PySceneDetect](https://github.com/Breakthrough/PySceneDetect/blob/main/scenedetect/detectors/content_detector.py) 及[测试](https://github.com/Breakthrough/PySceneDetect/blob/main/tests/test_detectors.py)（BSD 3-Clause）强调差异和切点定位。沿用本地灰度切点候选，闪光、快速运动可能误报，等亮度切镜可能漏报。未移植外部模型或加载权重。

独立实现采用 160×90 RGB，每框按 6×6 分格取色，每格四次采样。新旧平均通道差低于 10 时拒判。最近距离至多为 36 与对照差 55% 中的更小值，远近差至少为 4 与对照差 18% 中的更大值。阈值是保守经验值，未按所有画风标定。纹理过小、运动模糊、反光与构图改变都可能干扰判断。

实测《断流》12–16 秒，13.75 秒起检查，14.7083 秒切镜后暂停。取到 14.7 秒时保留候选。故意提前到 12.05 秒时检出旧态外观，这只能验证提前检查的反例。真正的中途回退再恢复用合成像素序列覆盖。运行 python -m unittest discover -s scripts -p test_statewatch.py 复测。
