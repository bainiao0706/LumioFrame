# 修改记录与派生声明

LumioFrame 是 [YukiRinne/YuaMotion](https://github.com/YukiRinne/YuaMotion) 的独立派生版本。感谢 YukiRinne 和 YuaMotion 贡献者提供 Zipzi 制作、运行时部署、网格分析、动作返修及循环检测的基础实现。

**本版修改者** 为 [bainiao0706](https://github.com/bainiao0706)，使用 Codex 辅助开发。修改日期为 2026-12-25。基线为 [9a5d9bc](https://github.com/YukiRinne/YuaMotion/commit/9a5d9bc42a556143319cea11796a24f7378bc747)。本版发布于 [bainiao0706/LumioFrame](https://github.com/bainiao0706/LumioFrame)。路径均相对于仓库根目录，独立技能包可省略 lumio-frame/ 前缀。

## 本版变更

原目录 yua-motion/ 整体迁至 lumio-frame/，以下按新路径列出。未改内容的文件仅变更路径。原作保留 MIT 许可，本版新增的原创表达按随附 LICENSE 授权。

| 文件 | 修改位置 | 原因及行为影响 |
|---|---|---|
| lumio-frame/scripts/muse_flow.py | 整文件新增，prepare、gemini_request、dispatch、collect、run | 分离视觉判断和网页操作，按轮记录费用、附件摘要、卡片和审图结果，主备共用提交锁 |
| lumio-frame/references/muse-flow.md | 整文件新增 | 规定 Muse 直控、Gemini 审图、返修、备用路线和中断恢复 |
| tests/test_muse_flow.py | 整文件新增，MuseTests | 覆盖跨轮回执、预算、重复提交、旧任务保护 |
| lumio-frame/MODIFICATIONS.md | 整文件新增 | 记录上游来源、改动位置及后续派生模板 |
| README.md | 主页重写 | 增加上游致谢、首次使用、调参、故障定位与授权范围 |
| LICENSE | 在原 MIT 许可前新增独立条款 | 对本版原创内容限制商业使用并要求标注修改，保留原许可全文 |
| THIRD_PARTY_NOTICES.md | 引言及分发主体 | 区分上游、原创改动和外部依赖的授权 |
| AGENTS.md | 项目入口、安装说明 | 分派 Muse 与 Gemini 职责并切换技能路径 |
| lumio-frame/SKILL.md | 元数据、在线拆图、工具选择 | 默认 Muse 操作 Flow，保留 Codex 与备用路线 |
| lumio-frame/agents/openai.yaml | display_name、default_prompt | 更新显示名及调用名 |
| lumio-frame/references/environment.md | 解释器查找、安装与在线依赖 | 增加旧环境回退并区分浏览器要求 |
| lumio-frame/references/separation.md | 跨工具交接段 | 引导 Muse 使用单独的调度流程 |
| lumio-frame/references/checks.md | 示例脚本路径 | 改用新目录，沿用上游验收算法 |
| lumio-frame/scripts/run.py | LOCAL、interpreter、main | 新安装目录与旧运行时兼容 |
| lumio-frame/scripts/setup.ps1 | engine、缓存与临时目录 | 复用已安装引擎并更新新安装路径 |
| lumio-frame/scripts/runtime_setup.py | 缓存变量及 User-Agent | 统一新环境变量前缀 |
| lumio-frame/scripts/workdir.py | 临时目录前缀 | 区分新旧项目临时文件 |
| lumio-frame/scripts/motion_lab.py | draft 标题 | 修改工程编辑记录名称，算法不变 |
| toolkit.py | SKILL、MCP 客户端名、校验、安装和备份 | 部署新技能，隔离原安装目录 |
| bootstrap_runtime.py | RUNTIME_MANIFEST 和错误信息 | 更新校验清单名称与显示名 |
| tools/build_release.py | NAME、FILES、脚本路径 | 纳入新增脚本、测试、操作指南及修改记录 |
| tools/build_portable.py | 脚本路径、build_skill、public_files | 更新包名与技能根目录，使发布包包含新增内容 |
| docs/guide.md、docs/release.md | 所有调用示例及发布路径 | 更新项目名、入口和归档名称 |
| tests/test_bootstrap.py、tests/test_toolkit.py | 脚本导入和技能目录 | 验证新目录下构建与安装 |
| tests/test_runtime.py | SCRIPTS、临时文件检查 | 适配脚本和临时目录改名 |
| tests/test_skill.py | StandaloneTests 的安装、缓存、路径查找 | 验证新包和旧引擎回退 |
| 启动Zipzi.cmd、安装工作流.cmd、环境检测.cmd | 各文件的项目名称 | 更新 Windows 入口提示 |
| lumio-frame/references/animation.md、lumio-frame/references/flow-mcp.md | 仅目录迁移 | 原文不变 |
| lumio-frame/scripts/check_loop.py、inspect_psd.py、inspect_rig.py、reference.py、render_loop.py、upstream-lock.json（均在同目录） | 仅目录迁移 | 保留上游检测、渲染实现和依赖锁定值 |

## 仓库改名

bainiao0706 于 2026-12-25 基于 d39ac1e 将 GitHub 仓库更名为 LumioFrame，保留上游来源和原许可。

- README.md 的“安装和环境自检”更新克隆地址。
- LICENSE 的“项目”字段指向更名后的仓库。
- lumio-frame/MODIFICATIONS.md 的派生声明更新发布地址，并增加本节记录。

## 从目标到交付的场景流程

bainiao0706 于 2026-12-25 基于 3faeaa2a36520d9d7ca4699d3410069a2b79d89b 使用 Codex 辅助开发。以下路径相对于仓库根目录。

| 文件 | 具体位置与操作 | 目的及行为影响 |
|---|---|---|
| AGENTS.md | 首段改为整图或文字目标入口 | Muse 先看素材，按需调用在线服务 |
| README.md | 新增“只给一张图也能开始”，更新起点及测试命令 | 区分本地执行与网页操作 |
| lumio-frame/SKILL.md | description、Muse 的首选入口 | 增加自动规划和按需生图路径 |
| lumio-frame/agents/openai.yaml | short_description | 更新技能发现提示 |
| lumio-frame/references/muse-director.md | 整文件新增 | 规定视觉询问、四类图片任务、预算、验收、循环及故障恢复 |
| lumio-frame/references/muse-flow.md | 引言后的入口分流 | 兼容旧单件任务，避免新场景重复准备 |
| lumio-frame/scripts/muse_scene.py | 整文件新增，ask、validate、run | 整图或纯文字询问，校验动作范围并分配各件额度 |
| lumio-frame/scripts/muse_flow.py | prepare、read、gemini_request、dispatch、collect、check_scene、run | 支持无图、分件审图、解码、额度复核、抗重复返修和异常记录检查 |
| lumio-frame/scripts/wallpaper.py | 整文件新增，geometry、build、main | 编译局部运动与透明眼睑差分，生成原生工程及可验证视频 |
| lumio-frame/scripts/render_loop.py | render、main | 可选 --loop-quality 提高编码接缝质量，保持旧命令默认行为 |
| lumio-frame/scripts/run.py | TOOLS | 增加 scene、flow、wallpaper 三个运行时入口 |
| tools/build_release.py | FILES | 发布时纳入新脚本、文档和测试 |
| tests/test_scene.py | 整文件新增，SceneTests | 离线模拟、错误路径及原生渲染回归 |
| lumio-frame/MODIFICATIONS.md | 本节 | 记录上述变更与基线 |


## 后续二次修改模板

保留以上历史，每次在下面追加。每个修改文件单列一行，重命名时同时写出原路径和新路径。用可定位的符号或章节，行号应对应所写版本。

| 修改者 | 日期 | 基线提交 | 相对路径 | 函数、配置键或章节 | 操作及原因 | 行为影响 |
|---|---|---|---|---|---|---|
| @账号 | YYYY-MM-DD | 完整提交号 | 旧路径 → 新路径 | 函数名或章节名 | 新增、修改、删除或迁移的具体内容 | 受影响的输入、输出或兼容性 |
