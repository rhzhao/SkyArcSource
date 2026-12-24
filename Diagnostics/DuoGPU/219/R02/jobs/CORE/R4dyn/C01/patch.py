"""Duo219 R4dyn · C01 · 最小补丁：只新增一个文件。

apply(root)          新增 graphics/src/apple/dyn219_evidence.rs（--dynamic219 发布证据采集）。
apply_dynamic(root)  同上，保留 R3 的名字。
revert(root)         删除该文件（内容被改过则拒绝）。
fingerprint()        返回采集模块的 sha256，供 C03 组装时记录。

mod 声明、调用点和其他公共接线全部由 C03 写，本脚本不碰任何已有文件。
root 必须是 D/work/ 下的独立克隆；D/work/app 和 proof/src 原件一律拒绝。
D 取环境变量 D；没有时从本文件位置向上找同时含 baseline/src218 和 work 的目录。
导入本文件没有副作用。
"""
import hashlib
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE / "dyn219_evidence.rs"
TARGET = "graphics/src/apple/dyn219_evidence.rs"
MOD = "graphics/src/apple/mod.rs"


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
        raise RuntimeError("拒绝：D/work/app 是固定的对照树，请用独立克隆")
    if not (root / MOD).is_file():
        raise RuntimeError(f"拒绝：{root} 不是源码克隆，缺少 {MOD}")
    return root


def fingerprint():
    return hashlib.sha256(SOURCE.read_bytes()).hexdigest()


def apply(root):
    target = _root(root) / TARGET
    wanted = SOURCE.read_bytes()
    if target.exists():
        if target.read_bytes() != wanted:
            raise RuntimeError(f"拒绝：{TARGET} 已存在且内容不同")
        return "C01 dyn219_evidence.rs 已在"
    target.write_bytes(wanted)
    return "C01 dyn219_evidence.rs 已新增"


apply_dynamic = apply


def revert(root):
    target = _root(root) / TARGET
    if target.exists():
        if target.read_bytes() != SOURCE.read_bytes():
            raise RuntimeError(f"拒绝：{TARGET} 已被改动，不删除")
        target.unlink()
    return "C01 已撤回"
