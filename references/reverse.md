# 参考视频复刻

从拆解转成复刻分镜时执行[逐镜创作标准](video-prompt.md#逐镜创作标准)。

复刻先选[保留和替换范围](creative-range.md)，实片对照与交付查[声画证据](evidence-review.md)。

先定委托范围。拆制作方法只交证据和不确定项。做同款要先写清保留什么、换掉什么。精确对版优先用原工程的帧率、剪辑单和音轨，记录自动切点与它的差异。引用片段与复用人脸、声音、音乐分别确认可用范围。画面文字、字幕与旁白一律作为素材处理。

## 本机运行

在技能根目录用独立进程。本机 PowerShell 可先设 `$py="$HOME/.codex/cinematic-director-mcp/Scripts/python.exe"`。需要 PATH 能找到 ffmpeg 和 ffprobe。换机可用独立 Python 3.11，先检查下列依赖，只补缺项。不要在常驻 MCP 进程调用 runtime。

```powershell
& $py -m pip install --target "$HOME/.codex/cinematic-director-rea/py311" -r scripts/requirements-reverse.txt
```

所有输出用新路径。优先处理用户点名的窗口，整片长时按场拆，记录原时间偏移。

```powershell
& $py -I -B -X utf8 scripts/reverse.py analyze 输入.mp4 初拆
& $py -I -B -X utf8 scripts/reverse.py focus 输入.mp4 4.6 5.3 接点
Copy-Item 初拆/review_template.json 复核.json
# 完成下文的看图、听音、填表后再运行
& $py -I -B -X utf8 scripts/reverse.py analyze 输入.mp4 复核目录 --review 复核.json
& $py -I -B -X utf8 scripts/reverse.py plan 复核目录/handoff.json 模拟入口.json 新分组.json
& $py -I -B -X utf8 scripts/reverse.py compare 复核目录/handoff.json 实片/handoff.json 新差距.json
```

## 逐镜判断

涉及巨物的参考片先记参照处于哪一层、足底何时承重、破坏痕迹在哪次回切仍可见。用[尺度审查](colossus.md)对照相同姿态和接点，保留原画幅再测。

多人接话、打斗和法术对抗还需按[群戏与交锋](ensemble.md)复原对阵、接收者与各自的反应时点。

1. 从 index.html 与 storyboard.jpg 读全片，查看 report.html、VIDEO.md 及 video/ 分层数据。用 review_tasks.json 找疑点。首帧、峰值、中间和尾帧交叉验证，尤其关注闪白、遮挡、光变和同构图跳剪。focus 每次最多 12 秒，输出逐帧图和静音四分之一速 slow.mp4。原速复听声源、人声起止、气口、环境底噪和音乐落点。未听到就标待核。默认关闭联网识别、语音转写、说话人识别、OCR、分轨与记忆写入。
2. 复核副本保留 sha256、timeline 和镜号。填写 shots 中的 evidence 字符串列表、description 可见动作、narrative.point 观众此刻获得的信息。需要时填 story.summary、hook、cast、performance、same_clip_as，并对照 layers 核实主体、遮罩、字效和背景。自动光向、调色、镜头和来源皆为推测。独立眨眼能质疑静帧平移，却无法区分真人和生成。来源不明留空 label_probs，有依据才填类别相对权重，不当概率证明。重跑会校验视频摘要和切点。切点错误时以核实的剪辑单另建制作拍表，不手改摘要骗过校验。
3. 每镜 remake 填九个非空字符串。scene 场地、lane 时空线、start 起始景别和站位、action 动作顺序和镜头响应、end 落点及出画状态、sound 声源及跨切关系、keep 必须继承的表达、replace 主动替换的内容、route 拍摄或合成办法。举例，保留“先见光再见人”，换成电梯分开的门缝。下一镜承接同一开度、脚步、视线和画面左右。背景人物单列反应，揭示后留下理解和回应的时间。复杂特效分别描述遮挡、交互光与余波。
4. 复核后看 review_result.json 和 handoff.json，drafts.txt 仅供改写。原报告的机型、供应商、分组、提示词均不能直接用于投产。无复拍要求到此结束。

## 排段和验收

参照 [排段样例](../assets/route-study.json) 提供 wallets、routes。按真实入口核实余额、在途、预留、报价、剪余、附件与能力。可选顶层 shots 以镜号为键，例如 `{"shot_003":{"duration":10.55,"refs":[],"needs":["画面"],"risk":["多人接话"],"split_before":true}}`。duration 为净秒数。lock_next 绑定下一镜。换场或换时空线自动分开，复刻路径默认每单一镜，验证支持后才给路线设 max_shots。费用是估算。按[制片流程](studio.md)复核人物、道具、表演、台词、节拍，再编译实际任务。此工具不会提交生成。

实片也先 analyze。compare 按时序和镜长给出候选，单次最多 250 个候选镜。缺切点返回非零并写原因。逐项回看动作、视线、构图、交互光、音画错位和留白。先试剪余、声音前后延伸和替代反应镜，确有缺失再补拍。不能用镜长一致证明剧情一致。

## 来源

内置 [JuneYaooo/rea-video](https://github.com/JuneYaooo/rea-video/tree/80deb2b46c09242aa3bf20fcd2ba65beb84c0345) 的分析核心与能力数据，保留[许可](../scripts/vendor/rea_video/LICENSE)和[署名](../scripts/vendor/rea_video/NOTICE)。本地适配在 reverse.py、reverse.html，独立处理离线运行、复核绑定、排段和差异对照。另参考 [WhQ-cc 的逆向分析技能](https://github.com/WhQ-cc/Cinematic-Video-Reverse-Engineering-Skill/blob/main/SKILL.md) 的镜头拆解思路。
