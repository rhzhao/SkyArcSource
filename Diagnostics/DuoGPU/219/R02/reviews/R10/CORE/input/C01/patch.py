"""Duo219 R5 · C01 · 可插拔补丁（最小：只新增一个文件）。静态主稿，本轮仍不接线。

222 诊断用的采集模块已锁定在 dry222a，本脚本不碰它；诊断目录只有离线工具，不需要补丁。

apply(root)        只新增 graphics/src/apple/budget219.rs，不碰任何已有文件。
apply_hooks(root)  可选，本轮裁定为不接入。只加一行 `#[cfg(test)] mod budget219;`，仅测试编译。
revert(root)       撤掉上面两步。

root 必须是 D/work/ 下的母本克隆。D 取环境变量 D；没有时从本文件位置向上找同时含
baseline/src218 和 work 的目录，所以本文件被复制到 D/reviews/ 之类的位置也能用。
锚点不是恰好一处就拒绝。导入本文件没有副作用。
"""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE / "budget219.rs"
TARGET = "graphics/src/apple/budget219.rs"
MOD = "graphics/src/apple/mod.rs"
ANCHOR = "mod lab218;\n"
HOOK = "#[cfg(test)]\nmod budget219;\n"


def work():
    env = os.environ.get("D")
    if env:
        return pathlib.Path(env).resolve() / "work"
    for p in (HERE, *HERE.parents):
        if (p / "baseline" / "src218").is_dir() and (p / "work").is_dir():
            return p / "work"
    raise RuntimeError("拒绝：找不到 D，请设置环境变量 D")


def _root(root):
    root = pathlib.Path(root).resolve()
    allowed = work()
    if allowed not in root.parents:
        raise RuntimeError(f"拒绝：{root} 不在 {allowed} 下")
    if root == allowed / "app":
        raise RuntimeError("拒绝：D/work/app 是固定的 dry222a 树，请用独立克隆")
    if not (root / MOD).is_file():
        raise RuntimeError(f"拒绝：{root} 不是母本克隆，缺少 {MOD}")
    return root


def apply(root):
    root = _root(root)
    target = root / TARGET
    wanted = SOURCE.read_bytes()
    if target.exists():
        if target.read_bytes() != wanted:
            raise RuntimeError(f"拒绝：{TARGET} 已存在且内容不同")
        return "C01 budget219.rs 已在"
    target.write_bytes(wanted)
    return "C01 budget219.rs 已新增"


def apply_hooks(root):
    root = _root(root)
    if not (root / TARGET).is_file():
        raise RuntimeError("拒绝：先运行 apply(root)")
    path = root / MOD
    text = path.read_text(encoding="utf-8")
    if text.count("mod budget219;") == 1 and text.count(ANCHOR + HOOK) == 1:
        return "C01 hook 已在"
    if text.count("mod budget219;") or text.count(ANCHOR) != 1:
        raise RuntimeError(f"拒绝：{MOD} 锚点 {ANCHOR!r} 出现 {text.count(ANCHOR)} 次，或已有其他形式的 hook")
    path.write_text(text.replace(ANCHOR, ANCHOR + HOOK), encoding="utf-8")
    return "C01 hook 已装（仅测试编译）"


def revert(root):
    root = _root(root)
    path = root / MOD
    text = path.read_text(encoding="utf-8")
    if text.count(ANCHOR + HOOK) == 1:
        path.write_text(text.replace(ANCHOR + HOOK, ANCHOR), encoding="utf-8")
    elif text.count("mod budget219;"):
        raise RuntimeError(f"拒绝：{MOD} 中的 hook 不在原位置")
    target = root / TARGET
    if target.exists():
        if target.read_bytes() != SOURCE.read_bytes():
            raise RuntimeError(f"拒绝：{TARGET} 已被改动，不删除")
        target.unlink()
    return "C01 已撤回"
