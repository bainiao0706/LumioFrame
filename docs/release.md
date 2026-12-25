# 维护与发布

## 从源码使用

直接在 Codex 打开仓库，按 [AGENTS.md](../AGENTS.md) 使用当前源码。跨项目安装只需完整的 `lumio-frame/` 目录。独立目录自带脚本与锁定清单，不需要仓库根目录的文件。已有 Python 3.11+ 时，在仓库根目录运行 `python -B -X utf8 toolkit.py install-skill` 安装或更新本机技能。按发布清单复制文件，同名文件有差异时先备份，不修改 MCP 设置。下方命令只检查已有制作环境。

```powershell
python -B -X utf8 lumio-frame/scripts/run.py doctor
```

## 构建独立技能包

运行 `python tools/build_portable.py --skill-only` 离线生成 `dist/lumio-frame.zip` 和同名 SHA-256 文件。解压到 Codex 的 skills 父目录，确认只有一层 `lumio-frame/SKILL.md`。归档只包含技能文件和许可，不含机器路径和素材。

## 构建公开 Windows 便携包

在仓库根目录用 Python 3.11 或更新版本运行：

```powershell
python -m unittest discover -s tests -v
python tools/build_portable.py
```

装有离线引擎时，另用 doctor 报告的解释器执行 `-B -X utf8 tests/test_runtime.py -v`。集成测试在临时目录中创建可运动的网格，检查单循环、多动作选择和实际编码文件，无需角色素材。

构建脚本下载并校验官方 Windows x64 CPython 嵌入版，保留原始许可，然后以明确的文件清单打包项目。同时生成独立技能包。Windows 包输出到 dist（可用 --out 指定目录）：LumioFrame-Windows-x64.zip、外层 SHA-256 文件。包内 SHA256SUMS.txt 校验初始文件；首次安装在独立临时目录下载并解压其余上游构件，所有校验通过后才建立 runtime，并生成运行时文件清单。首次安装必须联网，已下载的本地组件不用联网重装。

lumio-frame/scripts/upstream-lock.json 固定文件名、URL 和 SHA-256。更新前核对上游版本和校验值，记录许可证及对应源码，再从空目录试装。不要把个人配置、旧项目素材或已安装的 runtime 上传到 Release。tools/build_release.py 的既有完整运行时归档仅供本地留存；**不要将它的输出与公开 ZIP 混用**。

## 发布检查

1. 按需发布由 build_portable.py 构建的独立技能包、Windows 包及各自的 .sha256，核对归档没有 runtime 或外部素材。
2. 从新目录验证 SHA-256、首次安装、已有 MCP 的重复安装、环境检测、PSD 读取和 Zipzi 原生导出。Flow 是否可用另在使用端验证。
3. 将 Release 标签指向生成归档的同一源码提交。附加 ZIP 和校验文件，重新下载对比 SHA-256。
