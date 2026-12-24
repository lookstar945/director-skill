# 从原要求到交付文件

按委托范围结算，局部审片不改稿、不提交。短任务直接在回答中指出依据，只有明确需要工程核查或跨版本核对才建表。工程检查不会替观众判断一个笑话是否好笑、一场哭戏有没有感染力。把“已编译”“实物已取回”“关键窗口已核”“整片已看听”分开说。

## 一　从成片逆查七处

选一处删掉便改变故事、产品结论或风格的瞬间，再选一处最易失真的接缝。先不读创作说明看成片，写下观众此时能得到的事实，再把原约束逐条对回去。

| 查什么 | 能推翻“已完成”的例子 | 先修哪里 |
| --- | --- | --- |
| 美术 | 母图精致，实片遮掉了识别剪影，首尾物件凭空翻面 | 核采用的图、版本、裁幅、入口槽位与灯光 |
| 摄影 | 反打把侧门放在主座后，视线没指向原对象 | 找同向反应或重建方位的镜头 |
| 叙事 | 虽有结局，但没有让角色改变决定的瞬间 | 找回触发信息、决定与后果，核谁当时知情 |
| 表演和声音 | 台词都在，第二个说同一句的人却张错嘴 | 区分画面、原声和后配，按人按次听，静音再看口型 |
| 视效和动作 | 法术改变方向，下一镜的伤却在原目标身上 | 看出手、遮挡、实际落点和持续痕迹 |
| 剪辑 | 台词正确，声桥提前泄露身份，试探未完就切走 | 先移声音切点或还原反应尾部，保住原有好表演 |
| 交付 | 看片通过的是旧版，交付目录混入另一版音轨 | 对当前摘要、时间轴、分轨和实际交付副本复核 |

不适用的项略去。每一处偏差写清原意、两个版本的可见或可听事实、时码、影响、允许变化和最小修正。没有对应画面就记缺失，禁止勉强配到相近秒数。先试现有镜头和声轨，再看输入是否错绑，最后才判断需要补什么。修后连看相邻接缝、其他时间线的回收和最终导出。全片交付还要原速通看、静音看、单听混音，并在目标尺寸检查文字和构图。交付时说明验证范围、未验证项和文件位置。

## 二　换模型时用两份实际工程比对

按[入口适配](model-transfer.md)先各自编译，保留原计划。若主要差异是换模型、换档或拆段，而且两边表演拍一一对应，可用[转交检查](../scripts/transfercheck.py)。仅做本地检查，不发送请求。

    python scripts/transfercheck.py 母稿.json 适配稿.json 对照要求.json

对照要求示例为 {"from":["问答"],"to":["问","答"],"anchors":[[1,"手停在门闩上"],[2,"另一只手松开"]]}。from 与 to 各自列全生成视频任务，按放映顺序，有 shotmap 时必须一致。anchors 是从 1 起的全局表演拍序号及逐镜原文短句，按顺序列出最不能丢的动作、身份或揭示。检查落在对应任务正文且有先后，不能证明动作精确到了哪一帧。多场交错、跨语改写、增删拍或重新编排要先按原著事件人工对照，禁止伪造同拍关系。

每版先核入口容量、参考、声音、时长、字符和字节限制。漏拍、说话者变化、丢原句、拆开原锁定动作、漏掉锁定短句会报错。缩短动作或停顿、改参考、变声线等列入 review，返回 1，逐项解释或修正。主动换造型、获准的翻译等可以成立。输出只证明所列声明与文字约束，未核实际供应商能力、媒体内容、额外费用和表演效果。未知入口不猜功能。

## 三　把复刻与实际时间轴对起来

用[逆向拆解](reverse.md)找实际参考窗口，先分辨观察与推断。用[剪辑标记](cutbeats.md)记录成片来源，别把参考片秒数填进候选片。在[同一计划跟踪创作目标](flow.md)时由 flow 自动展开 targets 和 conform，不重复维护。工程 inspection 可选 targets、conform、require_heard。目标名与标记名各有用途，前者问要保留什么，后者定位画面或声音。

- conform 按 targets 中的名字填写。每项写 mark、keep、change。可选 reference，包含工程内相对 file、sha256 和参考片内 src 秒区间。每项可选不同参考片，同一时刻的不同对象也可分项。只作本地复核的参考不要挂成生成附件。没有参考时也可单独绑定时间轴。旧审美目标不要求增加时码映射。
- 先用 pairreview.py 读取参考摘要和时长，再用下列命令。对照页面沿用每侧 0.25–60 秒的窗口限制。极短接触可用包住前后的可读窗口。原速对照各自起点，长短不同不拉伸。缺源或偏移不明保留待核。独立剪辑表与完整制片工程结构不同，以下计划须为完整工程或其 director.json。
  
      python scripts/conform.py 工程/director.json
      python scripts/conform.py 工程/director.json --compare 当前片.mp4 --out 新对照目录
      python scripts/critique.py 当前片.mp4 工程/director.json 本版审片.json --init
      python scripts/critique.py 当前片.mp4 工程/director.json 本版审片.json

- 审片表由 --init 预填当前片摘要、basis 与受约束的成片窗口。按原片实际内容写 reference_observation，按成片写 observation、effect、reason 和 decision。at 用成片秒，须在指定窗口内。保留现状用 keep，有意变化用 deliberate，缺证据用 pending，需修用 repair。后两项不能结算。更换参考、改保留要求或改窗口须重新核对。不要直接改摘要或沿用旧结论。单独运行 critique 不批准成片。
- 锁定对白时在 edit.lines 按发生顺序填 speaker、text、at 和必要的 hold。inspection.require_heard=true 才要求实听记录后放行。render_edit 的 heard 接收独立实听列表，按成片秒写实际的 speaker、text、at。片子不变时补交或纠正记录只更新对照，原片不重渲染。不传 heard 保留旧差异。识别器输出需回听，脚本按规范化字词、顺序、发声人、时间窗和句后空隙比较，无法判定情感、口型和音色。
- 正式工程在 finish_film 把审片 JSON 作为 critique 传入，另传 sha256、note。批准后有新 blocker 仍会在 export_film 停下。只导出允许的内容。交付前验证 film.mp4、相对路径 plan.json、timeline.csv、checksums.json 和获准分轨。新版校验分轨名与渲染摘要，旧版缺摘要时仅核预期文件名和时长并提示另听。默认不附原片和分轨。

## 参考依据

[drama-skills 审查](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-review/SKILL.md)用于追查上下游与限定返修范围，[rea-video](https://github.com/JuneYaooo/rea-video)用于分镜证据和可观察事实分离，[cut-as-code 比较工具](https://github.com/WhiteTowerAI/cut-as-code/blob/main/skills/video-edit-compare/scripts/make_compare.py)用于原片时钟与剪辑结果对照，[DeerFlow 视频技能](https://github.com/bytedance/deer-flow/blob/main/skills/public/video-generation/SKILL.md)用于提交前检查。新增代码为本地实现，不执行外部仓库脚本。实际验证范围见[终验案例](../examples/33-conform.md)。
