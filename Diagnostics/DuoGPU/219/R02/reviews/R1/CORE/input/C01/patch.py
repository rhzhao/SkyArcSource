"""Duo219 R1 · C01 · 可插拔补丁。

apply(root)        只新增 graphics/src/apple/budget219.rs，不碰任何已有文件。
apply_hooks(root)  供 C03 可选调用一次：在 mod.rs 的 `mod lab218;` 后加一行 `mod budget219;`。
revert(root)       撤掉上面两步。

root 必须是 D/work/ 下的母本克隆。锚点不是恰好一处就拒绝。导入本文件没有副作用。
"""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
WORK = HERE.parents[3] / "work"
SOURCE = HERE / "budget219.rs"
TARGET = "graphics/src/apple/budget219.rs"
MOD = "graphics/src/apple/mod.rs"
ANCHOR = "mod lab218;\n"
HOOK = "mod budget219;\n"


def _root(root):
    root = pathlib.Path(root).resolve()
    if WORK.resolve() not in root.parents:
        raise RuntimeError(f"拒绝：{root} 不在 {WORK} 下")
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
    if text.count(HOOK) == 1:
        return "C01 hook 已在"
    if text.count(HOOK) or text.count(ANCHOR) != 1:
        raise RuntimeError(f"拒绝：{MOD} 锚点 {ANCHOR!r} 出现 {text.count(ANCHOR)} 次")
    path.write_text(text.replace(ANCHOR, ANCHOR + HOOK), encoding="utf-8")
    return "C01 hook 已装"


def revert(root):
    root = _root(root)
    path = root / MOD
    text = path.read_text(encoding="utf-8")
    if text.count(ANCHOR + HOOK) == 1:
        path.write_text(text.replace(ANCHOR + HOOK, ANCHOR), encoding="utf-8")
    elif text.count(HOOK):
        raise RuntimeError(f"拒绝：{MOD} 中的 hook 不在原位置")
    target = root / TARGET
    if target.exists():
        if target.read_bytes() != SOURCE.read_bytes():
            raise RuntimeError(f"拒绝：{TARGET} 已被改动，不删除")
        target.unlink()
    return "C01 已撤回"
