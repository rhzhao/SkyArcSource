"""QX03 · assemble the probe MSL the way K/G02/prepare.py builds queue.metal.

Usage: python3 -I -B prepare.py <new-output.metal>
Env D defaults to /Volumes/SkyArcStorage/Diagnostics/Metal217 (read only).

Output = '#include <metal_stdlib>' + '#include <metal_raytracing>' +
'using namespace metal;' + 'using namespace metal::raytracing;' + the
nativeAny/nativeHit/reflectedHit cut of D/proof/AA/hardware.metal (checked to be
verbatim in clear_dusk.metal and daylight.metal) + K/QX03/probe.metal.
That is exactly G02's preamble + probe, so the parent may equally run
G02/prepare.py with the path swapped. Refuses to overwrite. Also checks that the
first part of K/QX03/probe.metal is K/Q03/probe.metal byte for byte.
Compiling is the parent's job.
"""
from pathlib import Path
import hashlib
import os
import re
import sys

D = Path(os.environ.get('D', '/Volumes/SkyArcStorage/Diagnostics/Metal217'))
k = Path(__file__).resolve().parent
aa = [(D / 'proof/AA' / f'{key}.metal').read_text() for key in ['hardware', 'clear_dusk', 'daylight']]
src = aa[0]
rt = src[src.index('metal::float2 nativeAny('):src.index('metal::float4 material(\n    float index_2,')]
assert rt.count('nativeHit(') == 1 and rt.count('reflectedHit(') == 1
assert all(rt in t for t in aa), 'native functions differ between AA libraries'
probe = (k / 'probe.metal').read_text()
q03 = (k.parent / 'Q03' / 'probe.metal').read_text()
assert probe.startswith(q03), 'QX03 probe.metal no longer starts with K/Q03/probe.metal'
assert not re.search(r'float2\s+(nativeAny|nativeHit|reflectedHit)\s*\(', probe), 'probe redefines a native function'
preamble = '#include <metal_stdlib>\n#include <metal_raytracing>\nusing namespace metal;\nusing namespace metal::raytracing;\n' + rt
full = preamble + probe
out = Path(sys.argv[1])
with open(out, 'x') as f:
    f.write(full)
fnv = 0xcbf29ce484222325
for b in full.encode():
    fnv = ((fnv ^ b) * 0x100000001b3) & 0xffffffffffffffff
print(out, len(full.encode()), 'sha256', hashlib.sha256(full.encode()).hexdigest(), 'fnv1a64', f'{fnv:016x}')
