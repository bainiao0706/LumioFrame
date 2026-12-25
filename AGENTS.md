# LumioFrame

在 Meta Muse 中先读 [技能](lumio-frame/SKILL.md) 和 [完整制作流程](lumio-frame/references/muse-director.md)。一张图或一句目标即可开工，Muse 自己判断、执行、验证，按授权使用 Gemini 和 Google Flow。无明确要求时不向用户索要提示词。

在此仓库或解压目录中收到动态立绘、拆图、参考片动作、Zipzi 工程或循环导出请求时，直接读取 [LumioFrame 技能](lumio-frame/SKILL.md)，按当前对话和用户指定素材执行。脚本和参考文件从本目录的 `lumio-frame/` 解析。即使本会话未安装技能，也可从这里开始。只在用户要求交接时准备交接说明。

用户说“安装到 Codex”或“更新技能”时，在可信源码根目录用 Python 3.11+ 运行 `python -B -X utf8 toolkit.py install-skill`。此命令只部署技能，保留现有的工具路径和 MCP 设置。没有 Python 时可直接使用目录内的技能。需要制作依赖时读[运行环境](lumio-frame/references/environment.md)，不要把安装便携包当作使用前提。

维护仓库、安装或运行测试时按开发请求处理，不触发素材制作。Windows 包与发布检查见[维护指南](docs/release.md)。
