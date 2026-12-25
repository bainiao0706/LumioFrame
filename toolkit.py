"""LumioFrame toolkit for Windows x64. Use the bundled interpreter with -B -X utf8."""

import argparse
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tomllib
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parent
R = ROOT / "runtime"
SKILL = ROOT / "lumio-frame"
NODE = R / "node/node.exe"
MCP = R / "chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools-mcp.js"
EDITOR = R / "zipzi_tools/editor/lib/app/zipzi-editor.exe"
ARGS = [str(MCP), "--autoConnect", "--no-usage-statistics", "--no-performance-crux"]
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
CONFIG = HOME / "config.toml"
REQUIRED = {
    "list_pages",
    "select_page",
    "take_snapshot",
    "click",
    "fill",
    "upload_file",
    "wait_for",
}


def config_text():
    quote = lambda v: json.dumps(v, ensure_ascii=False)
    return (
        "[mcp_servers.chrome-devtools]\ncommand = "
        + quote(str(NODE))
        + "\nargs = "
        + quote(ARGS)
        + "\ncwd = "
        + quote(str(ROOT))
        + "\n"
    )


def config_state():
    data = CONFIG.read_bytes() if CONFIG.exists() else b""
    servers = tomllib.loads(data.decode("utf-8-sig")).get("mcp_servers", {})
    found = {
        k: v
        for k, v in servers.items()
        if k.replace("_", "-") == "chrome-devtools"
        or "chrome-devtools-mcp" in str(v.get("args", []))
        or "chrome-devtools-mcp" in str(v.get("command", ""))
    }
    return data, found


def rpc_check(browser, emit):
    """Probe the shipped stdio server without opening a tab or sending a user prompt."""
    child = subprocess.Popen(
        [str(NODE), *ARGS],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    messages = queue.Queue()

    def reader():
        for line in child.stdout:
            try:
                messages.put(json.loads(line))
            except ValueError:
                continue
        messages.put(None)

    threading.Thread(target=reader, daemon=True).start()

    def call(idx, method, params):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if idx is not None:
            msg["id"] = idx
        child.stdin.write((json.dumps(msg) + "\n").encode())
        child.stdin.flush()
        if idx is None:
            return
        while True:
            try:
                answer = messages.get(timeout=25)
            except queue.Empty:
                raise RuntimeError("MCP 响应超时，请检查 Chrome 连接授权") from None
            if answer is None:
                raise RuntimeError("MCP 进程提前结束")
            if answer.get("id") == idx:
                if "error" in answer or answer["result"].get("isError"):
                    raise RuntimeError("MCP 调用失败 " + method)
                return answer["result"]

    def tool(idx, name, **args):
        result = call(idx, "tools/call", {"name": name, "arguments": args})
        return "\n".join(x.get("text", "") for x in result["content"])

    try:
        init = call(
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "lumioframe-env", "version": "1.0"},
            },
        )
        call(None, "notifications/initialized", {})
        names = {t["name"] for t in call(2, "tools/list", {})["tools"]}
        if REQUIRED - names:
            raise RuntimeError("缺少 " + str(sorted(REQUIRED - names)))
        emit(
            "OK",
            "包内 Chrome DevTools MCP",
            f"{init['serverInfo']['version']}，{len(names)} 个工具，拆图所需接口齐全",
        )
        if not browser:
            emit("SKIP", "浏览器与 Flow", "传入 --browser 只读检查已打开的 Flow 页")
            return
        try:
            pages = tool(3, "list_pages")
            emit("OK", "Chrome 连接", "list_pages 成功")
            ids = re.findall(
                r"(?mi)^\s*(\d+):[^\n]*?https://(?:flow\.google\.com(?:/|[)\s])|labs\.google/[^)\s]*tools/flow)",
                pages,
            )
            if not ids:
                emit(
                    "INFO", "Google Flow", "未发现已打开的 Flow 页面，登录与模型待核实"
                )
                return
            # No page activation, form edits, navigation or service calls.
            seen = [
                tool(4 + i, "take_snapshot", pageId=int(page))
                for i, page in enumerate(ids[:3])
            ]
            prompt = any(
                re.search(
                    r"您希望创作什么|开始生成|what do you want to create|start generat",
                    s,
                    re.IGNORECASE,
                )
                for s in seen
            )
            model = any(
                re.search(
                    r"(?:button|radio|combobox)[^\n]{0,90}Nano Banana 3",
                    s,
                    re.IGNORECASE,
                )
                for s in seen
            )
            login = any(
                re.search(r'(?:link|button)\s+"(?:Sign in|登录)"', s, re.IGNORECASE)
                for s in seen
            )
            emit(
                "OK" if prompt else "INFO",
                "Flow 页面",
                "可见创作控件，提交权限未测试"
                if prompt
                else (
                    "看到登录入口，请核对账号"
                    if login
                    else "未看到创作框，请在项目页核对登录状态"
                ),
            )
            emit(
                "INFO",
                "Nano Banana 3",
                "控件中出现模型名，执行前核对选中状态"
                if model
                else "当前快照未显示模型名，待核对图片设置",
            )
        except (RuntimeError, OSError, KeyError, ValueError) as exc:
            emit("WARN", "浏览器或 Flow", f"{exc}，请检查 Chrome 是否允许当前 MCP 连接")
    finally:
        try:
            child.stdin.close()
        except BrokenPipeError:
            pass
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def check(browser=False, as_json=False):
    rows = []

    def emit(state, key, message):
        rows.append({"state": state, "name": key, "detail": message})
        if not as_json:
            print(f"[{state}] {key}  {message}", flush=True)

    def test(label, action):
        try:
            res = action()
            if res:
                emit("OK", label, res)
        except Exception as ex:  # noqa: BLE001 - report each failed provider independently
            emit("FAIL", label, f"{type(ex).__name__} {ex}")

    def editor():
        if not EDITOR.is_file():
            raise FileNotFoundError(EDITOR)
        return (
            (EDITOR.parent / "BUILD-INFO.txt")
            .read_text(encoding="utf8")
            .splitlines()[0]
        )

    def sdk():
        import zipzi

        with zipzi.local() as rt:
            rt.sessions.list()
        emit(
            "OK",
            "Zipzi 离线引擎",
            "SDK " + version("zipzi") + " / native " + version("zipzi-native"),
        )
        try:
            with zipzi.connect(start=False, timeout=3) as rt:
                emit(
                    "OK",
                    "Zipzi 编辑器连接",
                    f"可读取会话列表，共 {len(rt.sessions.list())} 个",
                )
        except Exception:  # noqa: BLE001 - an unavailable editor is optional
            emit(
                "INFO",
                "Zipzi 编辑器连接",
                "未连接。离线制作可用，需要实时联动时再启动编辑器",
            )

    def libraries():
        from importlib import import_module

        for name in ("numpy", "cv2", "psd_tools", "PIL"):
            import_module(name)

        return " / ".join(
            f"{n} {version(n)}"
            for n in ("numpy", "opencv-python-headless", "psd-tools", "Pillow")
        )

    def encoder():
        import imageio_ffmpeg as ff

        return ff.get_ffmpeg_version()

    def configuration():
        _, found = config_state()
        if not found:
            emit(
                "INFO",
                "Codex MCP 配置",
                "未找到 Chrome DevTools MCP 条目，运行安装工作流可新增",
            )
        elif any(c.get("enabled", True) for c in found.values()):
            emit("OK", "Codex MCP 配置", "检测到已有条目。实际会话另用 list_pages 验证")
        else:
            emit("WARN", "Codex MCP 配置", "已有条目被禁用，保留原设置")

    emit("OK", "Python", sys.version.split()[0])
    test("Zipzi 编辑器文件", editor)
    test("Zipzi SDK", sdk)
    test("PSD 与视频检查", libraries)
    test("FFmpeg", encoder)
    test(
        "Node.js",
        lambda: subprocess.check_output(
            [str(NODE), "-v"], text=True, timeout=10
        ).strip(),
    )
    test("MCP 服务", lambda: rpc_check(browser, emit))
    test("Codex 配置", configuration)
    target = HOME / "skills" / SKILL.name
    if (target / "SKILL.md").is_file():
        emit(
            "OK",
            "Codex 技能",
            "已安装"
            if (target / "SKILL.md").read_bytes() == (SKILL / "SKILL.md").read_bytes()
            else "已安装其他版本",
        )
    else:
        emit("INFO", "Codex 技能", "可从解压目录直接使用，或运行安装工作流")
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    return int(any(row["state"] == "FAIL" for row in rows))


def verify_entries(manifest, base=None, within=None):
    base = base or ROOT
    if not manifest.is_file():
        raise RuntimeError(
            "缺少便携包清单。从源码只安装 Codex 技能时请使用 toolkit.py install-skill。"
        )
    entries = manifest.read_text(encoding="utf8").splitlines()
    if not entries:
        raise RuntimeError("校验清单为空")
    verified = set()
    for line in entries:
        digest, rel = line.split("  ", 1)
        path = (base / rel).resolve()
        if not path.is_relative_to(within or base) or path in verified:
            raise ValueError(rel)
        with path.open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != digest:
                raise RuntimeError("文件校验失败 " + rel)
        verified.add(path)
    return verified


def verify():
    verified = verify_entries(ROOT / "SHA256SUMS.txt")
    if (
        ROOT / "bootstrap_runtime.py" in verified
        and ROOT / "bootstrap/python/python.exe" in verified
    ):
        verified |= verify_entries(R / "LumioFrame-runtime.sha256", within=R)
    missing = {SKILL / "SKILL.md", NODE, MCP, EDITOR} - verified
    if missing:
        raise RuntimeError("校验清单缺少必需组件")
    print(f"校验通过，共 {len(verified)} 个文件。")
    return verified


def standalone_files():
    """Use the same explicit file list as the skill ZIP, including for source installs."""
    manifest = ROOT / "SHA256SUMS.txt"
    verified = verify_entries(manifest) if manifest.exists() else None
    if verified is not None and ROOT / "tools/build_release.py" not in verified:
        raise RuntimeError("便携包清单缺少打包文件列表。")
    if verified is None and (ROOT / "bootstrap").exists():
        raise RuntimeError("便携包缺少校验清单，请重新解压。")
    sys.path.insert(0, str(ROOT / "tools"))
    from build_release import FILES

    files = {}
    for name in FILES:
        if not name.startswith("lumio-frame/") and name != "LICENSE":
            continue
        path = ROOT / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"技能文件缺失或为链接 {name}")
        if verified is not None and path not in verified:
            raise ValueError(f"便携包清单未包含 {name}")
        relative = Path("LICENSE") if name == "LICENSE" else path.relative_to(SKILL)
        files[relative] = path
    return files


def install(skill_only=False):
    if skill_only:
        files = standalone_files()
    else:
        verified = verify()
        before, existing = config_state()
        files = {
            p.relative_to(SKILL): p
            for p in sorted(verified)
            if p.is_relative_to(SKILL) and p.name != "runtime-root.txt"
        }
    target = HOME / "skills" / SKILL.name
    marker = target / "runtime-root.txt"
    if target.resolve() == SKILL.resolve():
        raise RuntimeError("请将工具包解压到 Codex 技能目录外再安装")
    for relative in files:
        path = target / relative
        if path.resolve() != path or (path.exists() and not path.is_file()):
            raise ValueError(f"安装目标存在链接或非文件，请检查 {path}")
    backups = (
        HOME / "backups" / ("lumio-frame-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    )

    def save(path, data):
        if path.exists():
            if path.read_bytes() == data:
                return
            backup = backups / path.relative_to(HOME)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp-" + str(os.getpid()))
        with temp.open("xb") as f:
            f.write(data)
        temp.replace(path)

    if not skill_only and not existing:
        after = before + b"\n" + config_text().encode("utf8")
        tomllib.loads(after.decode("utf-8-sig"))
    for relative, source in files.items():
        save(target / relative, source.read_bytes())
    if not skill_only:
        save(marker, (str(ROOT) + "\n").encode("utf8"))
    if skill_only:
        print("已保留已有 Codex 配置和工具路径。")
    elif existing:
        print("保留已有 Chrome DevTools MCP 配置。")
    else:
        if (CONFIG.read_bytes() if CONFIG.exists() else b"") != before:
            raise RuntimeError("配置已发生变化，未写入。请重新运行安装。")
        save(CONFIG, after)
        print("已新增指向包内 Node 与 Chrome DevTools MCP 的配置。")
    if backups.exists():
        print("修改前备份", backups)
    print("技能已安装到", target)
    if not skill_only:
        print("请保留工具包的当前位置。")
    print("重新打开 Codex 会话后使用 $lumio-frame。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=("check", "install", "install-skill", "verify", "mcp-config")
    )
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "check":
            sys.exit(check(args.browser, args.json))
        elif args.action in ("install", "install-skill"):
            install(skill_only=args.action == "install-skill")
        elif args.action == "verify":
            verify()
        else:
            print(config_text())
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(f"LumioFrame · {exc}")
