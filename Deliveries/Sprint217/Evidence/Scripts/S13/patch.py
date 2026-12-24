"""S13 · 凝结云保守空密度跳过（单项，条件激活）。

只改 root/graphics/shaders/vapour.wgsl 的 condensate() 中激波锥/尾迹块的三个守卫：
在 atan2 之前用解析上界判断两项贡献是否必为精确零，必为零时不进入原块。
原块内所有表达式、顺序、atan2、噪声、步数、抖动、相位逐字保留。
apply(root) 只写传入副本；锚点须唯一，已注入则拒绝。
"""
import hashlib, pathlib, sys

MARK = "// S13 conservative empty-density gate"
OLD_GATE = " var d=0.;\n if wake || cone {\n"
NEW_GATE = (
    " var d=0.;\n"
    " " + MARK + ": each bound adds >=.01 margin over |sin|,|cos|<=1, so a\n"
    " // skipped term is one the original multiplies by an exact smoothstep zero.\n"
    " let coneLive=cone && vapor+.132-.4*pulse.z+.192*abs(pulse.z)> -.27 && r+vapor*2.5<9.02;\n"
    " let wakeLive=wake && vapor> -.045 && abs(r-5.14-.38*plume-.83*pulse.z-1.6*vapor)<2.6;\n"
    " if wakeLive || coneLive {\n"
)
OLD_CONE = "    if cone {\n    let sweep=abs(cos(theta));\n"
NEW_CONE = "    if coneLive {\n    let sweep=abs(cos(theta));\n"
OLD_WAKE = "    if wake {\n    let shell=abs(r-5.14-.38*plume-.83*pulse.z-1.6*vapor-lobe);\n"
NEW_WAKE = "    if wakeLive {\n    let shell=abs(r-5.14-.38*plume-.83*pulse.z-1.6*vapor-lobe);\n"
CLEAR_READS = ("g.sun.w", "g.climate.x", "g.atmosphere.x")


def transform(src: str) -> str:
    if MARK in src or "coneLive" in src or "wakeLive" in src:
        raise RuntimeError("S13 already applied")
    head, sep, rest = src.partition("fn condensate(p:vec3f)->f32 {")
    if not sep or src.count(sep) != 1:
        raise RuntimeError("condensate anchor not unique")
    body, sep2, tail = rest.partition("\nstruct MistPixel")
    if not sep2:
        raise RuntimeError("condensate end anchor missing")
    for old, new in ((OLD_GATE, NEW_GATE), (OLD_CONE, NEW_CONE), (OLD_WAKE, NEW_WAKE)):
        if src.count(old) != 1 or body.count(old) != 1:
            raise RuntimeError("anchor not unique inside condensate: %r" % old[:40])
        body = body.replace(old, new)
    out = head + sep + body + sep2 + tail
    for k in CLEAR_READS:
        if out.count(k) != src.count(k):
            raise RuntimeError("clear read count changed: " + k)
    return out


def apply(root: pathlib.Path) -> None:
    root = pathlib.Path(root).resolve(strict=True)
    f = root / "graphics" / "shaders" / "vapour.wgsl"
    real = f.resolve(strict=True)
    if real != f or set(p.casefold() for p in real.parts) & {"proof","frozen","baseline","src217","workspace"}:
        raise RuntimeError("refuse to touch references, production, or symlinks")
    if real.stat().st_nlink != 1 or hashlib.sha256(real.read_bytes()).hexdigest() != "84aced57a4d106e18f9992cbfd9aa2f0ee115922c62d1a0142c79f185c1b6ffc":
        raise RuntimeError("unexpected S13 input or hard link")
    new = transform(f.read_text())
    f.write_text(new)


if __name__ == "__main__":
    apply(pathlib.Path(sys.argv[1]))
