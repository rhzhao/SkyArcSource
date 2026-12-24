"""Reproduce the standalone M01/O01 MSL from pinned inputs. No I/O on import."""
from pathlib import Path
import hashlib

def pinned(path, sha):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError(f"I1 frozen input drift: {path}")
    return data.decode("utf-8")

def source():
    root=Path("/Volumes/SkyArcStorage")
    old=root/"Workspace/SkyArcEngine/bench/render031"
    a1=root/"Diagnostics/DuoGPU/219/R02/baseline/A1"
    shader=pinned(a1/"hardware.metal","20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9")
    native=shader[shader.index("metal::float2 nativeAny("):shader.index("metal::float4 material(\n    float index_2,")]
    if any(native.count(f+"(")!=1 for f in ("nativeAny","nativeHit","reflectedHit")):
        raise ValueError("native trio changed")
    body=pinned(old/"M01/meter.metal","a95ec133dc9cf35a52f2fd5d2bc94d1bdfb429ac7aac2a93bb95e22359c46667")
    check=pinned(old/"O01/meter_check.metal","bda67020e5329c4759fb611f899fe82bc5d5325e28a563172f97a22c8ef3bf87")
    # Keep the RT-off source fingerprint for compatibility. RT-off launches never dispatch.
    body=body.replace("#include <metal_raytracing>","").replace("using namespace metal::raytracing;","")
    body=body.replace("// NATIVE217", "#if METER_RT\n#include <metal_raytracing>\nusing namespace metal::raytracing;\n"+native+"#endif")
    body=body.replace("// Identical 64x64 cells.", "#if METER_RT\n// Identical 64x64 cells.")
    check=check[check.index("kernel void checkTrace"):]
    return body+"\n// O01 mixed geometry, checked separately from the timed kernels.\n"+check

if __name__=="__main__":
    path=Path(__file__).resolve().parent/"meter/meter.metal"
    path.write_text(source())
