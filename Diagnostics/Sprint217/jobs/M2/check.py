# M2 static checks: dry replica of stock_programs.make asserts (writes only to jobs/M2/out).
import runpy, re, hashlib, json, sys
from pathlib import Path
J=Path(__file__).parent; P=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030/M2/patch.py')
B=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/proof/M03stable')
libs={p.name:p.read_text() for p in sorted(B.glob('*.metal'))}
H=lambda s:hashlib.sha256(s.encode()).hexdigest()
assert (B/'SHA256SUMS').read_text()==''.join(H(s)+'  '+k+'\n' for k,s in sorted(libs.items()))
m={'__name__':'fleet','__file__':str(P)}; exec(compile(P.read_text(),str(P),'exec'),m)
ap=m['apply']; res={}
out={}
for k,orig in libs.items():
  if k in('post.metal','apple.metal'): out[k]=orig; continue
  t=ap(orig); assert t!=orig; out[k]=t
  assert ap(orig,enabled=False)==orig and ap(orig,keys=['off'])==orig and ap(orig,keys=['fp16'])==t and ap(orig)==t
  for bad in (lambda:ap(t), lambda:ap(t+orig)):
    try: bad(); raise SystemExit('double inject not caught '+k)
    except ValueError: pass
  res[k]=dict(src=H(orig),out=H(t),lines_added=t.count('\n')-orig.count('\n'))
# apple has same body except args; ensure it would also patch (not used by stock_programs)
ap(libs['apple.metal'])
for n,src in out.items():
  for pat in [r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',r'tracer.intersect\(',r'opaque.intersect\(']:
    assert re.findall(pat,src,re.M)==re.findall(pat,libs[n],re.M),(n,pat)
folded=out['daylight.metal'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
assert folded==out['clear_dusk.metal']
# identical patched body in daylight/hardware/night/nocturnal
bod=lambda s:s[slice(*m['_span'](s))]
assert len({bod(out[k]) for k in ['daylight.metal','hardware.metal','night.metal','nocturnal.metal']})==1
# mutation: each anchor broken -> must raise, never partial patch
s=libs['daylight.metal']
for needle in ['0.71 * exposure_2','metal::float3(0.63, 0.34, 0.14)','metal::float3(0.024, 0.036, 0.051)','0.23 * _e198','1.6 * fresnel']:
  try: ap(s.replace(needle,needle.replace(' ','  ',1),1)); raise SystemExit('mutation passed '+needle)
  except ValueError: pass
# second facade_glass copy -> raise
try: ap(s+bod(s)); raise SystemExit('dup fn passed')
except ValueError: pass
(J/'out/diff_daylight.diff').write_text(''.join(__import__('difflib').unified_diff(bod(s).splitlines(1),bod(out['daylight.metal']).splitlines(1),'M03stable/daylight.metal','M2/daylight.metal')))
(J/'out/hashes.json').write_text(json.dumps(dict(patch=H(P.read_text()),pin_M03stable=H((B/'SHA256SUMS').read_text()),libs=res),indent=1))
print('OK',json.dumps(res,indent=0))
