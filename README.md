# LumioFrame · 流光帧

**从角色原画到可编辑的 Zipzi 动态立绘。** 用 Muse 调度 Google Flow 拆图，用 Gemini 分析原画和复审结果，在本地检查 PSD、调整动作曲线、诊断网格变形并导出单周期预览。已有分层或工程时，可以完全跳过在线生成。

> **Fork 来源与致谢**
> 本项目是 [YukiRinne/YuaMotion](https://github.com/YukiRinne/YuaMotion) 的独立派生版，基于 [9a5d9bc](https://github.com/YukiRinne/YuaMotion/commit/9a5d9bc42a556143319cea11796a24f7378bc747)。感谢 [YukiRinne](https://github.com/YukiRinne) 和所有上游贡献者提供 Zipzi 制作工具、网格分析、动作返修和循环验收流程。LumioFrame 在此基础上加入 Muse 调度、Gemini 对照审图、逐轮预算与失败恢复。由本仓库独立维护，详见[逐文件修改记录](lumio-frame/MODIFICATIONS.md)。

**授权摘要**　LumioFrame 的原创增量仅限非商业使用，二次修改须标注文件及具体位置。上游原作保留 MIT 权利。请先阅读[完整许可](LICENSE)和[第三方声明](THIRD_PARTY_NOTICES.md)。

[首次运行](#首次运行) · [拆图与审图](#拆图与审图) · [动作微调](#动作微调) · [导出与验收](#导出与验收) · [二次开发](#二次开发)

## 只给一张图也能开始

把本仓库的 [技能文件夹](https://github.com/bainiao0706/LumioFrame/tree/main/lumio-frame) 提供给能访问本地文件的 Muse。先读 [SKILL.md](lumio-frame/SKILL.md) 和 [Muse 完整操作手册](lumio-frame/references/muse-director.md)。使用者说目标即可，工作流中的 JSON、脚本、提示词和验收表由 Muse 处理。

> 把这张图做成能循环的壁纸，构图和气氛按原图，动作你决定。先在本地做，交付 MP4 和可编辑工程。

> 请 Gemini 分析我附的原画。若必须补画，先告诉我具体缺口和 Flow 的报价。不要把可以本地完成的动作交给生图。

> 用 Google Flow 画一张雨后电车站的竖屏夜景，画面留白给时钟。让 Gemini 帮你写提示词、审图。先查价格，不要扣费。

| 入口 | Muse 的责任 | 可核查产物 |
|---|---|---|
| run.py scene | 读图、规划固定区和运动区、决定生图必要性、分配预算 | scene.json、plan.json，按需生成 allocation.json |
| run.py flow | 操作真实页面、复查项目与报价、登记原件和对照审图 | 每轮派发记录、原尺寸下载件、回执与审图结论 |
| run.py wallpaper | 用确认过的区域构造 Zipzi 参数网格、检查翻转、渲染并解码 | LumioLoop.zipzi、geometry.json、可选 LumioLoop.mp4 |

完整开发示例见[分支选择、JSON 字段、具体提示词与故障恢复](lumio-frame/references/muse-director.md)。此流程通过 Muse 的电脑操作能力连接 Gemini 与 Flow，命令行只执行本地部分。无浏览器权限时可继续本地制作。

## 选择工作起点

| 已有素材 | 从哪里开始 | 判定依据 |
|---|---|---|
| 单张立绘 | 先圈定固定区与软区，有遮挡缺口才试做一件 | 遮挡区有底图，部件可按原坐标叠回 |
| 分层 PSD | 本地检查图层、蒙版和重叠率 | 默认表情唯一，关节旋转时不露底 |
| Zipzi 工程 | 读取动作 ID 和网格清单，再按帧诊断 | 对照基准检查极限姿态、接缝和受保护区域 |
| 参考视频 | 从固定机位片段估计关键点轨迹 | 骨长、肘部拟合和腕部可达性合理 |
| 成片 MP4 | 解码单周期视频，比较帧数和接缝 | 时基正确，画面有预期运动，连续播放无跳变 |

Muse 通过电脑或浏览器界面操作服务。Gemini 普通对话接收图片，输出分析、提示词与审图意见。Python 脚本维护本地记录和执行几何、视频检查。**脚本不会自动登录、发送图片或点击生成。** 已有运动区域方案时可直接生成局部形变工程。 制作骨骼、网格和物理约束需要按具体素材在 Zipzi 编辑器或 SDK 中完成，参见[绑定与动画指南](lumio-frame/references/animation.md)。

## 首次运行

### 安装和环境自检

Windows PowerShell 示例。已有源码时直接在仓库根目录运行，从设置 $run 开始。使用 Python 3.11 或更高版本，以下命令以 3.12 为例。

~~~powershell
git clone https://github.com/bainiao0706/LumioFrame.git LumioFrame
Set-Location LumioFrame
$run = (Resolve-Path .\lumio-frame\scripts\run.py).Path
py -3.12 -B -X utf8 $run doctor
~~~

检查 JSON 的 python、ready、errors、versions。完整制作环境应能加载 psd、rig、video、ffmpeg、motion、reference、render。只做局部工作时按需检查。启动器可复用旧版运行时。**若缺少依赖**，Windows x64 可运行以下命令，首次安装需联网。

~~~powershell
py -3.12 -B -X utf8 $run setup
py -3.12 -B -X utf8 $run doctor
~~~

无系统 Python 时参见[PowerShell 引导安装](lumio-frame/references/environment.md)。当前锁定的 Zipzi SDK 与 native 为 0.9.0a2，配套编辑器为 0.9.0-alpha.2。保存为 v48 格式后，旧版编辑器可能无法打开，请从工程副本开始。

### 启用 Muse 或 Codex

**Muse**　把解压后的 lumio-frame 文件夹提供给具有电脑操作权限的 Muse。第一次只做只读预检，确保登录的是目标账号，并核实项目、模型与费用。

> 读取 lumio-frame/SKILL.md 和 references/muse-flow.md。检查你能否直接操作 Google Flow，确认目标项目可用的图片模型、画幅和 x1 积分。检查 Gemini 能否附图。不要上传、生成或购买。

**Codex**　在仓库内直接读取 [SKILL.md](lumio-frame/SKILL.md)。要跨项目使用，运行下方命令后新开会话。安装技能会保留已有 MCP 配置，制作依赖由上一步单独管理。

~~~powershell
py -3.12 -B -X utf8 toolkit.py install-skill
~~~

> 用 $lumio-frame 检查这份 PSD。目标是 4 秒循环、60 FPS，发梢有轻微惯性，脸和手保持稳定。先列分层风险和需要补绘的遮挡区，不上传。

## 拆图与审图

### 先确定运动自由度

以刘海摆动为例，沿发根建立固定区，中段负责曲率变化，末端负责摆幅。将需要独立偏转的发束拆开，保留同一运动块内部的高光与阴影。先检查摆到左右极值时露出的额头和眉眼，再决定底图需要补到哪里。只拆一件验证坐标与遮挡，之后才批量处理。

**第一轮示例**　仅在确认实际消耗后使用。示例预算可自行降低。

> 允许把指定审核图和本轮下载件传给 Gemini，把审核图传到已确认的 Flow 项目。只拆刘海，保留原画布、发根位置、线条和高光，排除后发、眉眼与脸部。由 Muse 直接提交 x1，限一次、最多 5 积分。下载原尺寸成品，与原画一起交 Gemini 审图。列出错位、缺边、重影和色差，暂不返修。

### 对照审图与重试控制

| 状态 | 操作者与下一步 |
|---|---|
| prepared | Muse 将原画及分析请求交给 Gemini，保存带任务号的 JSON |
| ready | 核对本轮 id、修订提示词、实际费用及剩余额度，选择一个操作者 |
| reserved / check_existing | 本轮已锁定。核对原对话和 Flow 卡片，不能据此认定已提交或已扣费 |
| pending_review | 附原画和本轮下载件，请 Gemini 对照审图。缺图时补证据，不重生成 |
| passed | Muse 再检查真实 Alpha、像素对齐及合成效果，合格后进入 PSD 制作 |
| needs_revision | 返修次数已用尽，保留问题和修订建议，停止生成 |

每个部件版本使用独立目录。--credits 是该件总预算，--attempts 含首次生成，--cost 是本轮页面报价。脚本按预留金额扣减，多部件总预算由 Muse 统一分配。**只有在本轮尚未锁定时才能用 --fallback 改由 Gemini Agent 操作 Flow**。网络超时先查原卡，禁止删锁重发。完整命令和无脚本操作见 [Muse 调度手册](lumio-frame/references/muse-flow.md)。

### PSD 像素级检查

以下示例共用同一 PowerShell 会话。替换素材路径、动作名和网格全名，所有报告及另存工程使用新文件名。

~~~powershell
$art = 'D:\Art\Hero'
$base = "$art\base.zipzi"
$loop = 'Breeze'
py -3.12 -B -X utf8 $run psd "$art\hero.psd"
py -3.12 -B -X utf8 $run psd "$art\hero.psd" --pair 4 22 --threshold 32
~~~

先从第一份报告选择图层 ID。第二条命令将 Alpha ≥ 32 的像素视作前景，计算交并比 IoU = 交集面积 / 并集面积。可再用 128 复测。若重叠大幅下降，优先排查半透明边缘；若高阈值仍有大面积重叠，检查是否重复保留实体轮廓。关节、遮挡和补绘底图允许相交，不能只按 IoU 自动抠除。详见[拆图与合成规则](lumio-frame/references/separation.md)。

## 动作微调

这里的微调是对分层、动画曲线、网格权重与物理响应的迭代，不涉及训练 Gemini 或调整模型权重。每轮只改一个变量，保持动作时基、镜头和输出尺寸一致。

### 从基准工程定位问题

~~~powershell
py -3.12 -B -X utf8 $run rig $base
py -3.12 -B -X utf8 $run rig $base --loop $loop
py -3.12 -B -X utf8 $run motion $base --loop $loop --substeps 2 --report "$art\audit.json"
~~~

先从 motions 读取唯一动作名或 ID，从 mesh_setup 查网格全名。rig 快查周期边界，motion 逐帧采样。--substeps 2 增加半帧检查，有助于定位关键帧之间的插值过冲。flips 统计采样中出现翻转或塌缩的三角形次数。若非零，先查峰值附近姿态和影响骨链，再调整绑定。

| 症状 | 优先调整项 | 对照方法 |
|---|---|---|
| 发根滑动，刘海带动脸部 | 缩小根部受摆动骨影响的权重范围，固定发根邻域 | 叠看左右极值帧，保护脸部网格后复测位移 |
| 发梢停不下来 | 保持驱动不变，小幅提高阻尼；响应过慢时再单独调整刚度 | 比较峰值相位与回摆次数，实时约束调整后重新烘焙 |
| 手腕拉长或肘部折叠 | 检查父骨旋转、关节权重过渡和静态退化三角形 | 查看受影响骨链及翻转位置，单独复测该段 |
| 眨眼闪烁 | 检查开闭眼差分的可见性键与插槽顺序 | 对照切换前后各一帧，排除双眼层同时显示 |
| 首尾位置相同仍有顿挫 | 核对端点切线、速度方向、停拍与重复末帧 | 对照 T−1、0、1 帧及跨周期位移，连续播放三轮 |

### 曲线精简与误差约束

~~~powershell
py -3.12 -B -X utf8 $run motion $base --loop $loop --optimize --substeps 2 --protect '脸' --protect '手掌' --tolerance 0.003 --max-error 0.5 --protected-error 0.2 --output "$art\slim.zipzi" --report "$art\fit.json"
~~~

| 参数 | 默认值 | 如何调 |
|---|---|---|
| --tolerance | 0.003 | 骨骼旋转曲线拟合容差，平移按其 10 倍计算。细微表情受损时可先降至 0.0015 做对照 |
| --max-error | 0.5 | 所有可见顶点相对基准的最大允许偏差，单位为模型坐标单位，不能直接等同于输出像素 |
| --protected-error | 0.2 | 受保护网格更严格的位移偏差上限。对手指等敏感区可从 0.1 试起 |
| --protect | 无 | 可重复传入唯一网格全名。限制相对基准的新增偏差，保留基准原有动作 |

只有键数减少、候选无翻转且偏差在限内时才另存。若 accepted 为 false，查看 keys_before、candidate.keys_after 和 difference。拟合过度先降低容差；若原动作已有翻转，先修网格。不要为了得到输出而直接放宽保护阈值。

### 基准对照与局部回退

~~~powershell
py -3.12 -B -X utf8 $run motion "$art\edited.zipzi" --loop $loop --against $base --protect '手掌' --report "$art\diff.json"
py -3.12 -B -X utf8 $run motion "$art\edited.zipzi" --loop $loop --against $base --restore auto --protect '手掌' --output "$art\repaired.zipzi" --report "$art\repair.json"
~~~

只在明确要恢复基准动作时执行第二条。两版必须同源、动作标识及时基一致。auto 要求只有一条标量轨道变化，且对应骨骼影响峰值网格。若多条曲线变化，先定位骨骼，再用 --restore '骨骼全名' 指定恢复范围。回退不处理贴图、事件或附件替换。

### 参考视频与两段式逆运动学

~~~powershell
py -3.12 -B -X utf8 $run reference "$art\shot.mp4" --arm 720 300 630 440 815 420 --joint-radii 40 55 40 --report "$art\arm.json"
~~~

--arm 依次为首帧肩、肘、腕的像素坐标，原点在左上角。三个搜索半径应覆盖关节纹理且尽量避开背景。先检查光流丢点、骨长漂移和腕部不可达距离，再把上臂世界角与前臂相对角转换到目标骨骼局部空间。需扣除父骨旋转和绑定姿态。输出是运动参考，不会直接写回工程。

## 导出与验收

以下示例假设原动作确为 60 FPS、4 秒、240 帧，输出为 1920 × 1080。按实际工程修改，render 沿用原动画帧率。

~~~powershell
py -3.12 -B -X utf8 $run render $base "$art\base.mp4" --loop $loop --size 1920 1080 --verify
py -3.12 -B -X utf8 $run video "$art\base.mp4" --fps 60 --seconds 4
~~~

--verify 会解码核对尺寸、帧率和周期帧数。确认 timing_matches 为 true 后，还要检查 all_frames_identical 及 mean_abs_bgr_delta.last_to_first。若接缝差超过片内所有相邻帧差，优先检查切换帧和端点速度。输出为 H.264 无声 MP4，另存可编辑工程。

两版使用相同视口、帧率、分辨率和时长渲染后，执行局部像素对照。

~~~powershell
py -3.12 -B -X utf8 $run reference "$art\base.mp4" --compare "$art\slim.mp4" --roi 600 180 480 540 --sheet "$art\worst.png" --report "$art\pixels.json"
~~~

reference 的 ROI 为像素坐标“左、上、宽、高”，render 的 ROI 为模型坐标“左、下、右、上”。最差帧对照图依次展示基准、候选及放大差异的热图。压缩噪声也会进入差分，结合[检查指标说明](lumio-frame/references/checks.md)判读。

## 二次开发

1. 从当前提交创建分支，保留上游署名、完整 LICENSE 和既有修改记录。按[记录模板](lumio-frame/MODIFICATIONS.md)逐文件注明作者、日期、基线、相对路径、函数或章节、修改原因和行为影响。
2. 新增要分发的文件时更新 [构建清单](tools/build_release.py)。用以下命令验证，原生测试请使用 doctor 返回的解释器。普通测试会跳过缺少原生依赖的项目。
3. 公开分发时不要打包本地运行时、账号配置、素材或授权链接。商业使用 LumioFrame 原创部分须事先取得书面授权。原作及第三方组件按各自许可使用。

~~~powershell
py -3.12 -B -X utf8 -m unittest discover -s tests -v
$envInfo = py -3.12 -B -X utf8 $run doctor | ConvertFrom-Json
& $envInfo.python -B -X utf8 tests/test_runtime.py -v
& $envInfo.python -B -X utf8 tests/test_scene.py -v
py -3.12 -B -X utf8 tools/build_portable.py --skill-only
~~~

更多资料见[使用示例](docs/guide.md)、[运行环境](lumio-frame/references/environment.md)和[发布指南](docs/release.md)。
