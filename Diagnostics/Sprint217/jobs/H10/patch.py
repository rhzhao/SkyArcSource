"""H10. Hand-scheduled MSL reads within two straight-line regions only."""
from hashlib import sha256
import re

KEYS = ("H10",)
B = {
    "hardware":"909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a",
    "daylight":"e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a",
    "clear_dusk":"6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34",
    "nocturnal":"01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931",
    "night":"f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a",
}
def digest(src):
    return sha256(src.encode()).hexdigest()

def _schedule(src, anchor, expected, first, order):
    if src.count(anchor) != 1:
        raise ValueError(anchor)
    a = src.index(anchor)
    b = src.index("\n}\n", a) + 3
    block = src[a:b]
    if digest(block) != expected:
        raise ValueError("function changed")
    lines = block.splitlines(True)
    names = order.split()
    group = lines[first:first+len(names)]
    decls = {line.split()[1]:line for line in group}
    if len(decls) != len(names) or set(names) != decls.keys():
        raise ValueError("invalid schedule")
    pending = set(names)
    for name in names:
        if pending.intersection(re.findall(r'\b\w+\b', decls[name].split('=',1)[1])):
            raise ValueError("dependency " + name)
        pending.remove(name)
    lines[first:first+len(names)] = [decls[n] for n in names]
    return src[:a] + ''.join(lines) + src[b:]

def apply(src: str) -> str:
    if digest(src) not in B.values():
        raise ValueError("expected original B")
    # Keep grain late to avoid extending its lifetime across all reads.
    src = _schedule(src, "Crag crag_core(\n",
        "58c85a8c42df300882b2793d85be08bc191f5d60b225408bbddb5abfc2ccda07", 5,
        """_e28 _e42 _e121 t_9
           warp q_21 _e47 _e75 _e146 bedrock _e137
           joint_3 _e67 _e109 _e81
           gully cut_1 splits patina_1 ledge fold_2 stone_2""")
    # Start dependent tree noise before grass mixing.
    return _schedule(src, "metal::float4 terra_ridge(\n",
        "fd81fccb676e54c9ac55e766e0490f511748be64c6b0bffc1032c6602f3fe9c8", 14,
        "_e18 _e14 _e47 _e52 _e66 rock_2 grass scale_1")
