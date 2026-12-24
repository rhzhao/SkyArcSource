"""Same 690-pose Mac route, only select which frames are read back in strip mode."""
from pathlib import Path
import os
h=Path(os.environ['D'])/'stock/hostcbd'
assert h==Path.cwd()
f=h/'bench/render025/nora.rs'
s=f.read_text()
assert s==Path(__file__).with_name('nora.rs').read_text()
a='((252..=276).contains(&frame) || (424..=559).contains(&frame))'
assert s.count(a)==1
# Three neighbouring samples per stamp plus additional 03->04 transitions
landmarks=[150,194,222,264,282,309,345,365,394,405,415,429,438,448,458,466,475,484,495,504,514,527,540,549,558,573,600]
sel=sorted({i+j for i in landmarks for j in [-1,0,1]})
f.write_text(s.replace(a,str(sel)+'.contains(&frame)'))
print('CBD frames',len(sel))
# Capture the real BGRA8 main image before the FXAA / saturation / vignette pass.
# Keep the original readback for non-coded runs.
def once(name,a,b):
 p=h/'graphics/src/apple'/name;s=p.read_text();assert s.count(a)==1
 p.write_text(s.replace(a,b))
once('scene.rs','    image: Texture,\n    depth: Texture,','    pub(super) image: Texture,\n    depth: Texture,')
once('review.rs','blit.copy_from_texture(\n            &targets.color,','blit.copy_from_texture(\n            if std::env::var_os("NORA_MASK").is_some() { &targets.image } else { &targets.color },')
