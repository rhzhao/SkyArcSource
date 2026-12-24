"""Q03 · assemble the full probe MSL exactly as the parent does (M01 cut).

Usage: python3 -I prepare.py <new-output.metal>
Env D defaults to /Volumes/SkyArcStorage/Diagnostics/Metal217.
Reads D/proof/AA/hardware.metal and clear_dusk.metal (read only), refuses to
overwrite. Output = metal_stdlib + metal_raytracing + nativeAny/nativeHit/
reflectedHit (verbatim) + probe.metal. Pass the output to Probe::new as `msl`
or to the standalone test as Q03_MSL. Compiling is the parent's job.
"""
from pathlib import Path
import hashlib
import os
import sys

D = Path(os.environ.get('D', '/Volumes/SkyArcStorage/Diagnostics/Metal217'))
k = Path(__file__).resolve().parent
src = (D / 'proof/AA/hardware.metal').read_text()
raw = src[src.index('metal::float2 nativeAny('):src.index('metal::float4 material(\n    float index_2,')]
assert raw.count('nativeHit(') == 1 and raw.count('reflectedHit(') == 1
assert raw in (D / 'proof/AA/clear_dusk.metal').read_text()
probe = (k / 'probe.metal').read_text()
import re
assert not re.search(r'float2\s+(nativeAny|nativeHit|reflectedHit)\s*\(', probe), 'probe redefines a native function'
full = '#include <metal_stdlib>\n#include <metal_raytracing>\n' + raw + '\n' + probe
out = Path(sys.argv[1])
with open(out, 'x') as f:
    f.write(full)
print(out, len(full), hashlib.sha256(full.encode()).hexdigest())
