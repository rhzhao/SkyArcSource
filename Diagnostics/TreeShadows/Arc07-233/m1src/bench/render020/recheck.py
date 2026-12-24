"""Isolated Mac follow-up. Uses the ship hash set. No device/client changes.
Only the program library and the single legacy night-town PSO can differ.
Every swap discards shadow keys. Whole-scene colour, RT tables and depth
are rendered anew, from identical geometry, samples and uniform snapshots.
"""
import hashlib, os, subprocess, sys
from pathlib import Path
from variants import body

base=Path(os.environ['Y']).resolve()/'ship'
root=Path(os.environ['H']).resolve()/'msl'
assert root==Path('/Volumes/SkyArcStorage/Diagnostics/7h-20261218/msl')
assert base==Path('/Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/ship') and __debug__
sha=lambda text: hashlib.sha256(text.encode()).hexdigest()
def sub(s, before, after):
    assert s.count(before)==1,(before,s.count(before))
    return s.replace(before,after)

def lab():
    root.mkdir(exist_ok=False)
    with (root/'recheck.log').open('x') as log:
        subprocess.run(['shasum','-a','256','-c',base/'frozen.sha256'],cwd=base/'frozen',stdout=log,check=True)
        subprocess.run(['shasum','-a','256','-c',base/'variants.sha256'],stdout=log,check=True)
    dest=root/'src'
    subprocess.run(['cp','-cR',base/'frozen',dest],check=True)
    a=dest/'graphics/src/apple'
    # Match the 190/191 night PSO on the control and lamp-only arm too.
    # Never let the legacy pipeline mask a new night specialization.
    p=a/'scene.rs'
    s=p.read_text()
    assert s.count('#[cfg(target_os = "ios")]')==4
    s=s.replace('#[cfg(target_os = "ios")]','#[cfg(any(target_os = "ios", test))]')
    s=sub(s,'    night_town: Option<RenderPipelineState>,',
          '    night_town: Option<RenderPipelineState>,\n    pub(super) legacy_night: bool,')
    s=sub(s,'            night_town,','            night_town,\n            legacy_night:true,')
    s=sub(s,'if use_night_town(time,','if self.legacy_night && use_night_town(time,')
    s=sub(s,'self.daylight = None;', 'assert!(self.night_town.is_some());\n        self.daylight = None;')
    p.write_text(s)
    p=a/'review.rs'
    s=p.read_text()
    s=sub(s,'if mode != "time" {\n        assert_eq!','if counters {\n        assert_eq!')
    s=sub(s,'assert!("ANTCBHXZY".contains(candidate));','assert!("ADBNZOGWSCLHR".contains(candidate));')
    s=sub(s,'if "NT".contains(candidate)','if false')
    s=sub(s,'scene.use_reference();','''scene.use_reference();
        if env::var_os("SKYARC_D_BASE").is_some() {
            assert!(ids.iter().all(|id| *id<=28));
            let mut d_base=Programs::experiment(&d,&fs::read_to_string(root.join("D.metal")).unwrap()).unwrap();
            scene.swap_experiment(&mut d_base);
        }''')
    s=sub(s,'let tag = if use_other { candidate } else { \'A\' };',"""let tag = if use_other { candidate } else { 'A' };
                                scene.legacy_night=tag!='N';
                                scene.invalidate_shadows();""")
    s=sub(s,'let warm: usize = if frames == 1 { 0 } else { 3 };','let warm: usize = 3;')
    s=sub(s,'(frames == 1).then','(frames == 1 && idx==warm).then')
    # AA has its own PSOs. The D control runs the exact same library twice.
    s=sub(s,'let src = fs::read_to_string(root.join(format!("{name}.metal"))).unwrap();',
           '''let name=if candidate=='A' && env::var_os("SKYARC_D_BASE").is_some() { "D".to_string() } else { name.clone() };
                    let src = fs::read_to_string(root.join(format!("{name}.metal"))).unwrap();''')
    p.write_text(s)
    with (root/'lab.diff').open('x') as f:
        for item in ['scene.rs','review.rs']:
            assert subprocess.run(['diff','-u',base/'frozen/graphics/src/apple'/item,a/item],stdout=f).returncode==1

def sources(group):
    a,d=((base/'variants'/f'{x}.metal').read_text() for x in 'AD')
    assert body(body(a,'bool at_night','false'),'bool period_has','false')==d
    assert group in ('night','twilight','day','split','repair')
    entry=d if group in ('day','split','repair') else a
    variants=dict(A=a,Z=entry,D=d)
    if group=='night':
        variants['N']=body(body(a,'bool at_night','true'),'bool period_has','false')
        # This one is an omission control. Do not promote it.
        variants['O']=body(a,'metal::float3 lamp_irradiance','metal::float3(0.0f)')
    elif group=='twilight':
        variants['B']=body(body(a,'bool at_night','false'),'bool period_has','(bit & 23u) != 0u')
    elif group=='repair':
        from msl.sunlit import patch, isolate
        variants.update(G=patch.glass(d), L=isolate.factors(d)['L'])
    elif group=='split':
        from msl.sunlit.isolate import factors
        variants.update(factors(d))
    elif group=='day':
        from msl.sunlit import patch as sunlit
        from msl.marine import patch as marine
        variants.update(G=sunlit.glass(d),S=sunlit.shadow(d),W=marine.water(d),C=marine.sky(d))
    dst=root/group
    dst.mkdir()
    with (dst/'hashes').open('x') as f:
        for arm,source in variants.items():
            if arm not in 'AZD':assert source!=entry
            for token in ('tracer.intersect(', '[[texture(', '[[buffer(', '[[sampler(', 'fragment ','vertex '):
                assert source.count(token)==a.count(token),(arm,token)
            (dst/(arm+'.metal')).write_text(source)
            print(sha(source),arm+'.metal',sep='  ',file=f)
if __name__=='__main__':
    for item in sys.argv[1:]:
        lab() if item=='lab' else sources(item)
