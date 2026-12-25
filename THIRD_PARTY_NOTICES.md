# 第三方组件与分发

LumioFrame 派生自 [YukiRinne/YuaMotion](https://github.com/YukiRinne/YuaMotion)。感谢原作者及贡献者。上游内容沿用 MIT，LumioFrame 的原创增量受[非商业使用与修改标注许可](LICENSE)约束，详见[修改记录](lumio-frame/MODIFICATIONS.md)。公开 Windows ZIP 只分发 LumioFrame，以及原样解出的官方 **CPython 3.14.10 Windows x64 embeddable package**，保留其中的 [Python 许可](https://docs.python.org/release/3.14.10/license.html) 和第三方声明（见 ZIP 内的 bootstrap/python/LICENSE.txt）。CPython 对应源代码见 [3.14.10 官方下载页](https://www.python.org/downloads/release/python-31410/) 或 [CPython v3.14.10](https://github.com/python/cpython/tree/v3.14.10)。该 ZIP 的 SHA-256 与官方发布页一致，内含 python.exe 的 Windows 签名显示发布者为 Python Software Foundation。其嵌入式路径配置仅在用户本机生成的 runtime 里调整，用于加载本地 wheel，不修改 CPython 二进制。

下表中的其他二进制文件 **不由 LumioFrame 托管或重新打包**。第一次安装直接从官方上游下载原始发行文件并逐个校验 [锁定清单](lumio-frame/scripts/upstream-lock.json) 中的 SHA-256。安装过程保留实际使用的组件许可；不安装全局 Python、Node.js，也不复制账号或浏览器数据。

| 组件 | 对应版本、源码与许可入口 |
| --- | --- |
| Zipzi Editor 0.9.0-alpha.2 | [官方同版本发行](https://github.com/getzipzi/zipzi-2d/releases/tag/v0.9.0-alpha.2) 同时提供 Windows 包和具名 source.tar.gz。BUILD-INFO 指向 [固定提交](https://github.com/getzipzi/zipzi-2d/tree/e480048a21ab7c6371ae5d2e57e5a55f752f0989)；编辑器是 GPL-3.0-only，其他组件和依赖以该版本 LICENSING.md 及 THIRD_PARTY_NOTICES.md 为准。 |
| Zipzi SDK / zipzi-native 0.9.0a2 | [SDK](https://pypi.org/project/zipzi/0.9.0a2/#files) / [native](https://pypi.org/project/zipzi-native/0.9.0a2/#files) 的 wheel 和同版源码包，保留各自 .dist-info 内的许可文件。 |
| Chrome DevTools MCP 1.16.0 | [npm 原包](https://www.npmjs.com/package/chrome-devtools-mcp/v/1.16.0) 对应 [源码提交](https://github.com/ChromeDevTools/chrome-devtools-mcp/commit/8c6159ed34145b0010343e89996c508dbfbdabec)。校验了 npm 发布的 SHA-512，再把该原包的 SHA-256 固定到锁文件；保留 Apache-2.0 及包内声明。 |
| Node.js 24.21.0 | [官方版本目录](https://nodejs.org/dist/v24.21.0/) 中的 Windows ZIP、源码包与官方 SHA-256 清单。只在用户本机提取 node.exe 和原始 LICENSE。 |
| Pillow 13.0.0、NumPy 2.5.5、psd-tools 1.28.0、attrs 26.1.0 | [Pillow 源码](https://pypi.org/project/Pillow/13.0.0/#files)、[NumPy 源码](https://pypi.org/project/numpy/2.5.5/#files)、[psd-tools v1.28.0 源码](https://github.com/psd-tools/psd-tools/tree/v1.28.0)、[attrs 源码](https://pypi.org/project/attrs/26.1.0/#files)；运行时保留对应 wheel 的声明。 |
| OpenCV 5.1.0.95 及附带的视频库 | [官方 wheel 和同版源码包](https://pypi.org/project/opencv-python-headless/5.1.0.95/#files)；wheel 内含 opencv_videoio_ffmpeg510_64.dll；实测 avcodec 和 avformat 均为 63.1.102。依赖许可另见其 LICENSE-3RD-PARTY.txt。源码包入口不等于已经核对该视频 DLL 的全部对应构建材料，因此 LumioFrame 不分发该 wheel 或 DLL。 |
| imageio-ffmpeg 0.6.0 / FFmpeg 7.1 | [原始 Windows wheel 和包装器源码](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files)，视频工具本体是该 wheel 的 FFmpeg 7.1 Windows 构建，实测启用 GPL、version3、静态链接和 libx264。可用 -L 与 -buildconf 查看它的许可及编译选项。[FFmpeg 源码下载](https://ffmpeg.org/download.html) 与 [FFmpeg 许可说明](https://ffmpeg.org/legal.html) 是参考入口，不是对这个 Windows 构建整套对应源码的确认。LumioFrame 不分发该 wheel 或 exe。 |

Codex、Chrome、Google Flow 和 Nano Banana 3 由使用者自行安装或访问。Flow 的生成和在线服务不属于离线功能。
