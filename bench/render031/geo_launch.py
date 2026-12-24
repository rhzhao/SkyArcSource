"""Create a standalone GEO05 test build, retaining the inactive 217 renderer.
For serial captures harvest the final Metal result at drop, and fail closed
on a partial readback. The CPU verifier remains ahead of the GPU proof."""
from prep_host import once,os,Path,sys,apply
from GEO05 import patch
from SS07 import desktop
import spatial31
base=Path(os.environ['D'])
root=Path(sys.argv[1]).resolve()
assert root.parent==base and root.name.startswith('occgeom')
apply(root)
print(patch.apply(root))
for n in ['AA','M03stable']:print(n,patch.check_msl(base/'proof'/n))
spatial31.apply(root);desktop.use(root)
f=root/'graphics/src/apple/geo05.rs'
once(f,'        // Counters of frames still in flight are not waited for.', '''        // This test has already waited on each submission, including the last.
        // Never consider a short read or unfinished submission a successful audit.
        self.collect();''')
once(f,'        let n = p.probes.len().min(p.buf.length() as usize / 8);','''        let n = p.probes.len().min(p.buf.length() as usize / 8);
        if n != p.probes.len() {
            self.totals.gpu_unverified_frames+=1;
            self.misjudge(&format!("GEO05 MISJUDGE truncated buffer frame {}",p.frame));
            return;
        }''')
