from pathlib import Path
import os,sys
D=Path(os.environ['D']);K=Path(os.environ['K'])
root=D/'kernels'/sys.argv[1];root.mkdir(parents=True)
aa=[(D/'proof/AA'/f'{key}.metal').read_text() for key in ['hardware','clear_dusk','daylight']]
src=aa[0]
rt=src[src.index('metal::float2 nativeAny('):src.index('metal::float4 material(\n    float index_2,')]
assert all(rt in t for t in aa)
preamble='#include <metal_stdlib>\n#include <metal_raytracing>\nusing namespace metal;\nusing namespace metal::raytracing;\n'+rt
(root/'bench.metal').write_text(preamble+(K/'G02/bench.metal').read_text())
for key,dest in [('Q03','queue'),('BOUND','bounds')]:
 if key in sys.argv:
  path=K/key/('probe.metal' if key=='Q03' else 'bounds.metal')
  (root/(dest+'.metal')).write_text(preamble+path.read_text()+('' if key=='Q03' else (K/'G02/bench.metal').read_text()+(K/'G02/proof.metal').read_text()))
