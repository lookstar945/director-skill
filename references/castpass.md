# 分角色排练与声画核对

[工具](../scripts/castpass.py)接受人工排演或看片记录，可以给一场里同一句原话的不同说法各自定位。它不会自动辨人、认嘴形、听词或重新配音。快稿直接用[表演排法](actor-direction.md)。一条对白只需要普通镜内口型时沿用原有工程，不强制建立记录。

## 用法

技能根目录下执行。第一条使用[示例分镜](../examples/30-cast.md)与[排练样例](../assets/castpass.json)。第二条是自有工程的示意参数。无需网页可省 --out。只核人工记录时不填 shot，也不传 --plan 或 --board。

```text
python scripts/castpass.py assets/castpass.json --board examples/30-cast.md --out review/ticket.html
python scripts/castpass.py review/compare.json --plan director.json --out review/compare.html --embed review/source.mp4 --embed review/cut.mp4
```

不传 --embed 则不访问媒体。显式附片时每个版本对应一个按相同时钟截好的本地 MP4，每个不超过 12 MiB，按 takes 顺序嵌入 HTML。建议浏览器兼容的 H.264 与 AAC。页面包含原片段、原话和备注，分享前检查权限。仅本地播放。切换版本可回听同一事件，支持隐藏答案、静音看动作和只听声音。片段与记录的版本、时长与偏移应另核，工具不替你校准。每次输出使用新文件名。

## 如何登记

- title 为本场名称，cast 按人物登记阶段声线。lines 按原稿起音顺序填唯一 id、by、to、text、delivery。kind 默认为对白，也可填心声、旁白或回放。锁定文字与说话人来自原稿，不能从待检查的片子倒推。
- 绑定[计时分镜](storypass.md)时 shot 取任务号/镜次。该镜正文中每句中文双引号现场对白的 prefix 填从说话人称谓到引号前的连续片段，包含冒号。正文用“儿子”而 by 叫“小远”时另写 alias 为“儿子”。不在视频正文的独立音轨不填 prefix。仅检查文本与先后，无法判断代词指代及表演。文字道具或转述也有引号时，需人工复核。
- takes 是不同版本。name 为版本名，basis 为估排或看片，duration 是本地片段时长，offset 是可选的原时间轴入点。所有 at、cue 和 mouth 窗口都按**同一版选段内秒数**，不含 offset。visible 是该小段考察的画内人物，角色进出画在 business 交代，不能要求每人每帧都露面。
- turns 每条发声按原 id 登记实际 by、at 起止、mouth、business 和 note。听不清身份就填待核，heard 可填独立核出的文本，核字与核声线分开。business 给每个重点画内人物写可见行动或有意保持，note 写判断依据。mouth 是实际说词的画面身份、画外、遮挡、无口型或待核。切到听者的同一句用连续区间，如 `[[1,1.8,"阿禾"],[1.8,2.4,"画外"]]`。笑和咽话登记在表演里。心声或旁白不分配角色正在说词的嘴形。
- response 可选，by 是发生变化的人，word 是原句中触发变化的词，cue 为这个词已传到的时刻，at 为对方据此改变动作的时刻。第三人旁听另写 overhear 的条件。若听者被标为对心声或旁白作出反应，复核是否有独立线索或世界观中明确的感知能力。提前猜到、无关动作、对方抢答不硬绑因果。重叠时用 priority 的较小正整数标明主听，齐声出现并列提示时按实际意图复核。一次只登记一个主要反应，需多名旁听者时用 ensemble.listen。
- 退出 0 表示登记范围内未发现冲突，1 表示有复核提示，2 表示无效输入或读写失败。版本标签、演员身份和口型都来自人，不要照抄期望值充当实测。换声或错口型时先定位最早出现差异的事件，再判改声音、画面、走位或生成词。正式生成和剪辑按[群戏](ensemble.md)和[声音设计](audio-design.md)执行。
