"""S10 · Arc49 飞机单项：air_intersection 空组判定前移（纯早退重排，逐位等价）。

root 形态：apply(root) 只改 root/graphics/src/apple/lighting.wgsl（若传入的是 .../src 则自动取 graphics）。
原：flap 门 → center/start/span → span<=.035 早退 → group → vehicleBox(2*group).w<.5 早退 → 求交。
新：flap 门 → group → vehicleBox(2*group).w<.5 早退 → center/start/span → span<=.035 早退 → 求交。
三处早退都 return best 且无副作用；非早退路径的每个值按原表达式、原顺序计算，FP32 结果逐位相同。
Arc49 尾翼组 1/2 为空（trace.rs 写 box.w=0），solar_depth 每个 512² 纹素和 flying() 每条近机反射射线都省去两次 center/start/span。
不改 sun.wgsl、air.wgsl、宿主、绑定、ABI、射线语义、样本、导数或 g.sun.w/g.climate.x/g.atmosphere.x 读取。
"""
import hashlib, pathlib

KEYS = ("empty_group_first",)
REL = "src/apple/lighting.wgsl"
BASE_SHA = "df4962c6efa251dc68b1f395abfcb56395bb3657740acd1b1367cc8d04d337a0"

OLD = """ if g.flap.w>.5 && id>0u {return best;}
 let center=-dot(o,r)/max(dot(r,r),.00001);
 let start=max(0.,center-15.);
 let span=min(center+15.,best.d)-start;
 if span<=.035 {return best;}
 let group=select(id,id-5u,id>=8u);
 // Most texels of the 512² solar pass miss both moving tails.
 // Avoid hardware queries when the actual bounded ray misses a part.
 let box=vehicleBox(2u*group);
 if box.w<.5{return best;}
"""
NEW = """ if g.flap.w>.5 && id>0u {return best;}
 let group=select(id,id-5u,id>=8u);
 // S10: empty submeshes (Arc49 tail slots) leave before any ray math.
 let box=vehicleBox(2u*group);
 if box.w<.5{return best;}
 let center=-dot(o,r)/max(dot(r,r),.00001);
 let start=max(0.,center-15.);
 let span=min(center+15.,best.d)-start;
 if span<=.035 {return best;}
 // Most texels of the 512² solar pass miss both moving tails.
 // Avoid hardware queries when the actual bounded ray misses a part.
"""
MARK = "// S10: empty submeshes"

def _sha(b): return hashlib.sha256(b).hexdigest()

def transform(text: str) -> str:
    if MARK in text:
        raise RuntimeError("S10 already applied")
    if text.count(OLD) != 1:
        raise RuntimeError("S10 anchor not unique: %d" % text.count(OLD))
    if text.count("fn air_intersection(") != 1:
        raise RuntimeError("S10 air_intersection drift")
    out = text.replace(OLD, NEW)
    for s in ("g.sun.w", "g.climate.x", "g.atmosphere.x"):
        assert out.count(s) == text.count(s), s
    return out

def apply(root, keys=KEYS) -> dict:
    root = pathlib.Path(root)
    if (root / "graphics" / REL).exists():
        root = root / "graphics"
    keys = tuple(keys)
    if not keys:
        return {}
    if keys != KEYS:
        raise ValueError("unknown keys %r" % (keys,))
    f = root / REL
    before = f.read_bytes()
    if MARK.encode() in before:
        raise RuntimeError("S10 already applied")
    if BASE_SHA != "__BASE__" and _sha(before) != BASE_SHA:
        raise RuntimeError("S10 input sha mismatch: %s" % _sha(before))
    after = transform(before.decode()).encode()
    f.write_bytes(after)
    return {str(f.relative_to(root)): (_sha(before), _sha(after))}
