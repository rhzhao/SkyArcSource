"""rustc type check of the patched xfull231 only (no cargo, no link, nothing run)."""
import subprocess, sys, re
from pathlib import Path
H=Path(__file__).resolve().parent; A=Path(sys.argv[1]).resolve()/'graphics/src/apple'; deps=Path(sys.argv[2]); rustc=sys.argv[3]
s=(A/'pipeline.rs').read_text()
i=s.index('impl Programs {\n    pub(super) fn xfull231('); body=s[i:].replace('pub(super) ','').replace('include_str!("',f'include_str!("{A}/')
fields=sorted(set(re.findall(r'\bp\.(\w+)=makep',body)))
src='''#![allow(unused,deprecated)]
use metal::*;
const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB; const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;
type Pipe=RenderPipelineState;
fn descriptors(_:&str)->Option<&VertexDescriptorRef>{None}
#[derive(Clone)] struct Programs{option231:Option<u8>,gp219:Option<u8>,'''+','.join(f'{f}:Pipe' for f in fields)+'}\n'+body
f=H/'tmp/typecheck.rs'; f.write_text(src)
rl=list(deps.glob('build/metal/*/out/libmetal-*.rlib')); assert len(rl)==1,rl
L=[x for d in sorted(map(str,deps.glob('build/*/*/out'))) for x in ('-L',f'dependency={d}')]
r=subprocess.run([rustc,'--edition','2021','--crate-type','lib','--emit','metadata',*L,'--extern',f'metal={rl[0]}','-o',str(H/'tmp/typecheck.rmeta'),str(f)],capture_output=True,text=True)
print('rustc',r.returncode,'errors',r.stderr.count('error')); print(r.stderr[-3000:]); sys.exit(r.returncode)
