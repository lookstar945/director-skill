# 光影与听点的跨镜继承

在[共享布局](multiview.md)上排练。只需单句提示词时，先回答光从哪来、落在哪、什么挡住、谁在听、何时改变。复杂场次再用[雨夜城门示例](../assets/atmosphere.json)和预演核对。示例是人为布置的 20 秒场次，素材路径为占位。

## 从镜头意图到交接

- 美术先把稳定地标、光源和可变化部件分开。火盆的形状、灯柱位置可沿用底图，亮焰、湿地高光、脸部暖色属于燃烧阶段。熄火后改用已核准的熄火参考，或只取无焰结构局部。若原图中暖光仍主导画面，单靠提示词很难消除。
- 保持世界方向。反打按新机位重算投影。台词特写看不到火盆时，写接收面上的明暗边界和颜色。天气延续时看发梢、旗面、雨丝是否受同一风场影响，正对风时可能只剩纵深变化。换场或回忆分线记录。
- 区分照亮现场的火、雷和法术，以及画面叠层。前者跟随登记点移动，用遮挡和受光面证明，熄灭后检查倒影、投影、眼神光与烟尘。后者按视效设计单独处理。余烬、余辉有持续时间时另设中间阶段。多段变化拆开登记。
- 声音先选听点。隔墙保留有距离感的呼声，墙倒后在露出路径的时刻恢复清晰度，反打保持同一条河声。角色听觉转主观、耳鸣或刻意静音要另写动机和入出点。环境底声与台词分开审核。
- 本例南机位先听到闷声，3 秒石屏倒下才看清人脸和暖色。东机位延续三秒，8 秒雨灭火，留两秒给人物反应。10 秒俯拍核对空间，15 秒反打改写画面风向，听点仍在信使。出片后复看变化前、第一帧结果、下一镜开头和回场，单独听切口。错在参考图先换参考，错在时机先改对应节拍，只复查受影响的后镜。

## 数据和检查范围

运行 python scripts/framing.py assets/atmosphere.json --out 雨夜.html。整案通过 inspect_storyboard 看 positions 中的 environment，通过 check_production 查后镜依赖及正文。预演页实线表示直达，虚线表示路径受挡，远光只画方向。页面无音轨。

1. shotmap.layouts 下按场写 environment。独立 key 在 world 分线初始化，逐镜 before 承接，变化镜写 after、cause 和机位 env_switch（镜内秒数，落在采样格）。障碍的 switch 独立。变化后同场同线的后续任务等待变化镜，仍须审核实际回片。
2. states 每阶段写 active 源名列表、weather、bed、水平 wind 三维向量。无风填零向量。lights 每源填 color、receivers 和 at 或 toward（从受光点指向天空）。点光可写 pool，依次为水平地面矩形的最小 x、最小 y、最大 x、最大 y。sounds 每源填 at，listener 选听点。所有点登记在固定 points 或 walkers，活动点补完整轨迹。追踪火把时用火焰中心，受光点取需要验证的脸或物件。
3. beats 在切镜和状态变化处拆开。air 填需要拦截的预期值，air_proof 写按时间顺序落到该镜实际正文的短句。检查天气、底声、风向、声源名、光源.光色、光源.受光点、光源.受光点.影向、光源.倒影。只核对所填字段和证据原文，无法判别自然语言中所有矛盾。
4. 假设遮挡盒实体不透光，声路只分直达、隔挡、停止。影向按受光点垂足到水平地面投影的横向差计算，不保证在画框内。倒影只验有限水平镜面、视角和两段无遮挡路径。天气和光色是声明值。未模拟曝光、间接光、粗糙面、衍射、混响或真实音量。小于采样步长的瞬态需提高采样率。实际亮度、音色、画面闪烁仍须验片。

## GitHub 对照与取舍

- [Lighting Direction](https://github.com/calesthio/generative-media-skills/blob/main/skills/production/creative-direction/lighting-direction/SKILL.md) 和 [Seedance 灯光预设](https://github.com/byteplus-sa/ark-director/blob/main/.agents/skills/seedance-lighting-presets/SKILL.md) 用于光向、动机和转变时机。保留跨模型的光源描述，舍去专有格式。
- [Three.js 灯光](https://github.com/mrdoob/three.js/blob/dev/src/renderers/shaders/ShaderChunk/lights_pars_begin.glsl.js)、[平面反射](https://github.com/mrdoob/three.js/blob/dev/examples/jsm/objects/Reflector.js) 和 [平面测试](https://github.com/mrdoob/three.js/blob/dev/test/unit/src/math/Plane.tests.js) 用于区分方向光、位置光和镜面交点。当前只做几何检查，不由距离猜测曝光。
- [Sound Design Foley](https://github.com/calesthio/generative-media-skills/blob/main/skills/production/audio-craft/sound-design-foley/SKILL.md) 和 [Steam Audio](https://github.com/ValveSoftware/steam-audio/blob/master/core/src/core/direct_simulator.cpp) 提示分离听点、遮挡和透射。无材质参数时保留听审任务，避免把隔挡误判为静音。

独立实现，无新增渲染或音频依赖。用 python -m unittest discover -s scripts -p test_atmosphere.py 复核 240 个采样点的变化边界、反打、听点、倒影、依赖及错误输入。
