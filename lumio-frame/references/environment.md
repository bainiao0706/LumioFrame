# 在 Codex 中选择运行环境

从本次读取的 SKILL.md 所在目录定位脚本。保持用户项目为工作目录，使用绝对脚本路径。无需复制素材到技能目录。只规划动作、写建议或交接时不检测环境。

## 版本兼容

用 doctor 的 versions 字段确认实际选用的 zipzi 和 zipzi-native。本版锁定 0.9.0a2，编辑器为 0.9.0-alpha.2。更新技能不会替换原有运行时。旧工程先留副本，新版写出的 v48 工程无法用 0.8.0-alpha.2 及更早版本打开。含旧骨骼附件的开发版 v25–v37 工程需用原构建版本处理，详见[上游说明](https://github.com/getzipzi/zipzi-2d/releases/tag/v0.9.0-alpha.2)。

## 独立技能与源码

1. 用可用的 Python 3.11+ 执行 `python -B -X utf8 "<技能目录>/scripts/run.py" doctor`。启动器依次查找技能旁的 `runtime-root.txt` 指向的便携包、仓库自带运行时、`CODEX_HOME/toolkits/lumio-frame`、旧版 `CODEX_HOME/toolkits/yua-motion`、`CODEX_HOME/toolkits/zipzi-live-art`，最后使用启动它的解释器。`CODEX_HOME` 默认是 `~/.codex`。没有系统 Python 时，直接使用上述位置的 `runtime/python/python.exe` 启动脚本。
2. 读取 JSON 中的 `python` 作为自定义制作脚本的解释器。`ready` 列出已实测的工具，`errors` 是逐项异常。任一项失败返回 1，其他可用项仍可执行。PSD 只要求 psd，工程只要求 rig，渲染需 render，视频复核用 video，导出并复核需要两者。检测不启动编辑器或 Chrome。
3. 若缺少所需依赖且用户允许安装，Windows x64 上用 `python -B -X utf8 "<技能目录>/scripts/run.py" setup`。它按[锁定清单](../scripts/upstream-lock.json) 下载校验嵌入式 Python 和制作库，安装到 `CODEX_HOME/toolkits/lumio-frame/runtime`，不覆盖已有目录，不写 MCP 配置。无需单独安装 SDK、FFmpeg 或全局 Python 包。没有可启动的 Python 时，直接用 PowerShell 执行 `& "<技能目录>/scripts/setup.ps1"`。该脚本先校验官方嵌入版 Python，再执行相同的 setup。完成后使用返回的 python 路径启动 run.py。再次运行只检查已有独立运行时。
4. [Muse 直控 Flow](muse-flow.md) 需要浏览器和 Gemini 对话，只有备用路线需要 Gemini Agent。直接通过 MCP 在线拆图时需要 Chrome DevTools MCP。优先用当前会话已有的服务，按 [Flow 操作步骤](flow-mcp.md) 验证。离线引擎与 Chrome、编辑器连接互相独立。

网络较慢或多次安装时，可把当前进程的 `LUMIOFRAME_CACHE` 设为单独的可写绝对目录。安装器会保存校验通过的上游归档，重试时按文件名复用并重新验哈希。发现不匹配时停止，核对后换用空缓存目录。不要将缓存打入分发包。

## 只安装或更新技能

打开源码目录后，在仓库根目录运行 `python -B -X utf8 toolkit.py install-skill`。仅复制技能与许可，保留配置及已有的 runtime-root.txt。已解压便携包也可用 `& ./bootstrap/python/python.exe -B -X utf8 ./toolkit.py install-skill`。从 GitHub 直接安装时只需仓库的 lumio-frame 子目录，无需根目录脚本。

## 可选的 Windows x64 便携包

完整解压到固定的可写目录。Codex 可在包根目录运行以下 PowerShell 命令，无需等待交互式窗口。用户只需离线制作时可跳过最后的 install，直接用包内 Python 启动技能。

```powershell
if (!(Test-Path -LiteralPath './runtime/python/python.exe')) {
    & ./bootstrap/python/python.exe -I -B -X utf8 -c "import runpy,sys; sys.path.insert(0,sys.argv[1]); runpy.run_module('bootstrap_runtime',run_name='__main__')" "$PWD"
    if ($LASTEXITCODE) { throw '组件安装失败' }
}
& ./runtime/python/python.exe -B -X utf8 ./toolkit.py install
```

| 入口 | 作用 |
|---|---|
| 安装工作流.cmd | 校验包内文件，首次安装从上游下载并校验组件，将技能复制到 CODEX_HOME 下的 skills，默认使用用户目录中的 .codex。已有技能的同名文件先备份到 backups。检测到已有 Chrome DevTools MCP 时保留原配置，缺少时添加包内 MCP。新开 Codex 会话使用。 |
| 环境检测.cmd | 检查本地组件、编辑器连接、MCP 握手和已打开的 Flow 页面。Chrome 可能要求确认连接，只在认可此次连接时允许。不会创建项目、填提示、上传或生成。 |
| 启动Zipzi.cmd | 打开包内编辑器。已有 Zipzi 编辑器在运行时先复用当前实例。仅用离线引擎时无需打开。 |

## 便携包完整检查

在已安装技能目录读取 `runtime-root.txt` 获取本机工具包根目录。若直接使用解压版，根目录就是 `lumio-frame` 的上一级。以下 PowerShell 示例在工具包根目录运行。

```powershell
$py = './runtime/python/python.exe'
& $py -B -X utf8 ./toolkit.py check --json
& $py -B -X utf8 ./toolkit.py check --browser
& $py -B -X utf8 ./toolkit.py verify
& $py -B -X utf8 ./toolkit.py mcp-config
```

- 只需本地制作时用第一条。检查会临时启动包内 MCP 做握手和工具枚举，默认不连接 Chrome。已有 Codex MCP 时优先在当前会话用 list_pages 和 take_snapshot 核对连接；独立检查可用第二条。脚本仅查看最多三个符合条件的 Flow 标签页，不打印页面内容。看见创作框不代表额度或提交权限充足，模型名出现也不等于当前选中。提交前按 [Flow 操作步骤](flow-mcp.md) 复查实际设置。
- OK 表示该项实测成功，INFO、SKIP 或 WARN 表示待确认、未检查或可选项受限。FAIL 表示组件检测失败，脚本返回 1。按当前任务选择需要的组件。例如离线制作不要求开 Chrome，编辑器没启动也可以运行 zipzi.local()。
- 第三条校验包内文件。第四条只打印按当前路径生成的 MCP 配置，供其他工具参考，或移动目录后核对原条目。安装器不会修改已有 MCP 条目，包括已停用的条目。若原条目指向已移动的包，请先核对路径，再按需更新该条目。重跑安装可更新技能的本地路径记录。
- 包内 Python 使用隔离搜索路径。运行独立脚本可用 `& $py -B -X utf8 脚本.py`。需要导入项目内其他模块时，在自己的脚本中显式添加受信任的项目目录，或沿用该工程已验证的解释器。

## 完成首次安装后的运行时

- `runtime/zipzi_tools/editor/lib/app/zipzi-editor.exe` 为 Zipzi 编辑器 0.9.0-alpha.2，保留原目录结构、构建信息与许可文件。对应 [Zipzi 源代码版本](https://github.com/getzipzi/zipzi-2d/tree/e480048a21ab7c6371ae5d2e57e5a55f752f0989)。旧工程在副本上打开和保存。
- `runtime/python` 内含 CPython 3.14.10、Zipzi SDK 与 native 0.9.0a2、Pillow、psd-tools、NumPy、OpenCV 和 imageio-ffmpeg。使用工程原生画面输出。检查与单轮导出示例见 [本机工具](checks.md)。
- `runtime/node` 和 `runtime/chrome-devtools-mcp` 内含 Node.js 24.21.0 和 Chrome DevTools MCP 1.16.0。启动参数开启自动连接并关闭用量统计和 CrUX 查询。不需要 npx 在线拉包。
- Chrome、Codex、Flow 账号、浏览器用户数据和项目素材需要在使用端自行提供。包内不保存个人登录状态或 Codex 配置。
