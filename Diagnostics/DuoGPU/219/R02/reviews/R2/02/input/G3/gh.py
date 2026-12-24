"""Experimental GH only. off=A, split=GS clone control, on=R1 G + sealed F4 winner block.
No public installer. The failed R1 parent is kept for forensic comparison only.
"""
import json
import runpy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
PATCH="512588b4aed75e7462d78adf339f1eb8fa837fb55f8fd3dd43a3f7e14014eee2"
G_LOCK="7993e005a5c4ed4eb4c7e31e7487e07f8ff2ca6899751cc72d667af3a7910617"
F4_LOCK="1a88334b3c150437835b1f547bf81a5fd19bcdb6cd514b3eb5abc68682da70eb"
OLD="        hit_3 = terrainReturn(p_20, r_3, best.d, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);"
NEW=OLD.replace("terrainReturn(","f4GlassReturn(")
BEFORE="    if (best.kind == terrainKind) {\n"
AFTER="\n    } else if (best.kind == cityKind) {"


def _read(path,expected):
    if path.is_symlink() or path.resolve()!=path:
        raise ValueError("GH refused redirected input")
    data=path.read_bytes()
    if sha256(data).hexdigest()!=expected:
        raise ValueError("GH dependency drift "+path.name)
    return data.decode()


def _modules():
    _read(HERE/"patch.py",PATCH)
    return SimpleNamespace(**runpy.run_path(str(HERE/"patch.py")))


def transform(src: str, mode="on") -> str:
    """Contract control must be pure. R1-G is a separate algorithm, never a pure split."""
    if mode=="split":
        return _modules().r1_transform(src,"split")
    return winner(src,mode)


def winner(src: str, mode="off") -> str:
    """Explicit F4 pairing. off=A, split=R1-G winner control, on=GH. Not a pure split."""
    if mode not in ("off","split","on"):
        raise ValueError("GH mode")
    p=_modules()
    # off must work even without the private material block.
    p.r1_transform(src,"off")
    digest=sha256(src.encode()).hexdigest()
    if mode=="off" or digest in p._PASS:
        return src
    refs=json.loads(_read(HERE/"fingerprints.json",G_LOCK))
    index=next(i for i,h in refs["production"]["A"].items() if h==digest)
    name=refs["libs"][index]
    parent=p.r1_transform(src,"on")
    if sha256(parent.encode()).hexdigest()!=refs["production"]["R1-G"][index]:
        raise ValueError("GH invalid R1 G parent")
    if mode=="split":
        return parent
    info=json.loads(_read(HERE/"f4/lock.json",F4_LOCK))["libraries"][Path(name).stem]
    if info["input"]!=digest:
        raise ValueError("GH invalid material library")
    block=_read(HERE/"f4"/name,info["on"])
    entry=p._function(parent,"metal::float3 city_reflection")
    glass=p._function(parent,"Bounce g3_glass_ray")
    scope=p._CALL.replace("scene_ray(","g3_glass_ray(")
    if (entry.count(scope)!=1 or parent.count("g3_glass_ray(")!=2 or
            parent.count("scene_ray(")!=3 or glass.count("terrainReturn(")!=1 or
            parent.count("f4GlassReturn(")!=0 or block.count("Bounce f4GlassReturn(")!=1):
        raise ValueError("GH must modify only the glass winner")
    replaced=p._one(glass,BEFORE+OLD+AFTER,BEFORE+NEW+AFTER)
    result=p._one(parent,glass,block+"\n\n"+replaced)
    if result.count("f4GlassReturn(")!=2 or result.count("// duo219 ")!=1:
        raise ValueError("GH injected more than once")
    return result
