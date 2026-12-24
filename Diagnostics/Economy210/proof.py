from pathlib import Path
import ast, os,hashlib
d=Path(os.environ['D']);s=Path(os.environ['S'])
expect=ast.literal_eval((s/'binaries210.log').read_text().splitlines()[0][5:])
with (d/'shaders-check.log').open('w') as f:
 for a in ['apple','hardware','daylight','clear_dusk','post']:
  b=(next((d/'target/release/build/sky-arc').glob('*/out/clear_dusk.metal')).parent/(a+'.metal')).read_bytes()
  h=hashlib.sha256(b).hexdigest()
  print(a,h,h==expect[a],flush=True);assert h==expect[a]
  for label in ('eco','whole','leaf','sweep'):
   assert b in (d/(label+'.test')).read_bytes(),(a,label)
   print(label,a,h,'embedded and matched',file=f)
