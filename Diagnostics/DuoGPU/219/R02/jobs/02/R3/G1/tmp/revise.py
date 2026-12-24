from pathlib import Path
import os
def swap(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
p=Path('patch.py')
s=(Path(os.environ['O'])/p).read_text()
s=s.replace('Build 219 R02','Duo R02 R3')
s=swap(s,'    return snapshot_edits() + [','    return snapshot_edits() + source_edits() + upload_edits() + [')
s=s.replace("g3=False, gi=False", "g3=False, gc3=False")
s=swap(s,"""    if type(g3) is not bool or type(gi) is not bool or (gi and not g3):
        raise ValueError('GP219 GI requires g3=True and gi=True')
    if g3:
        variant = 'GI' if gi else 'G'""","""    if type(g3) is not bool or type(gc3) is not bool or gc3!=g3:
        raise ValueError('R3 only accepts g3=True and gc3=True together')
    if g3:
        variant = 'GC3'""")
s=swap(s,'    if gi:\n        reject_foreign_arms','    if gc3:\n        reject_foreign_arms')
s=swap(s,'host_sources(files, g3, gi)','host_sources(files, g3, gc3)')
s=swap(s,"    files = dict(files)","""    files = dict(files)
    if 'g2_generation' in files['trace.rs'] or 'gb219' in files['trace.rs']:
        raise ValueError('G1 and G2 require isolated research clones')""")
s=swap(s,"    files['scene.rs'] = replay(files['scene.rs'])","""    files['scene.rs'] = replay(files['scene.rs'])
    scene=files['scene.rs']
    head,tail=scene.split('    fn encode_snapshot(')
    site='e.set_fragment_texture(8, Some(&t.mirror));'
    if tail.count(site)!=2:
        raise ValueError('GP replay and main mirror attachment drift')
    files['scene.rs']=head+'    fn encode_snapshot('+tail.replace(site,site+
        '\\n        if let Some(gp)=&t.gp219 {gp.mirror_reader(&t.mirror);}')""")
s=s[:s.index('DIAGNOSTICS = {')]+'''DIAGNOSTICS = {
    'GC3': ('gc3','GC3_HASH','GC3_DELTA_HASH'),
}
'''+s[s.index('\n\ndef pair_sources'):]
s=s.replace("variant='G'","variant='GC3'").replace("variant == 'GI'","variant == 'GC3'").replace('INPLACE','PROBE').replace('GP219 GI','GP219 GC3')
s=s[:s.index("            if variant == 'GC3' and (value.count")]+"""            if ('g3_glass_ray(' in value or 'g3_air_shade(' in value or
                   value.count('g3_encode(obs,')!=24):
                raise ValueError('GP219 GC3 glass routing drift')
"""+s[s.index("            seen.add(digest)"):]
s=s[:s.index('# Derived from R2/G3')]+"""# Frozen R3/G3 outputs. No code from another job is executed during assembly.
PROBE = 'GC3_PROBE_HASH'
GC3_FORMAL = {}
"""+s[s.index('\n\ndef reject_foreign_arms'):]
s=s.replace('GI_FORMAL','GC3_FORMAL').replace('in-place family','GC3 family')
s+=Path('tmp/source_edits').read_text()+Path('tmp/packed').read_text()
p.write_text(s)
