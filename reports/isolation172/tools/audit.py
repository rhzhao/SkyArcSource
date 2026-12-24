"""Release review. Reconstruct per-effect evidence and verify numbered image sources offline."""
from analyze import raw,read,base,cams,write,groups,span
from hashlib import sha256
from matrix import labels,codes
import json, re
def audit():
    manifest=read(base/'manifest.csv')
    ids=[r['id'] for r in manifest]
    assert ids==sorted(ids)
    paths={r['path'] for r in manifest}
    assert len(paths)==len(manifest)
    for row in manifest:
        path=base/row['path']
        assert path.name.startswith(row['id']) and sha256(path.read_bytes()).hexdigest()==row['sha256']
    for r in read(base/'restored.csv'):
        for k in ['172','174']:
            assert (base/r['build'+k]).name==r['id']+'.png'
            assert sha256((base/r['build'+k]).read_bytes()).hexdigest()==r['sha'+k]
        paths.add(r['build174'])
    assert not {str(f.relative_to(base)) for f in (base/'images').glob('*/*.png')}-paths
    for name in ('motion','images'):
        assert all(r[k] in paths for r in read(base/(name+'.csv')) for k in ('file','reference'))
    stages=read(base/'stages-pairs.csv')
    timing=read(base/'timing-pairs.csv')
    raw_arms=set(labels)
    for paired in [stages,timing]:
        assert set(r['group'] for r in paired)==raw_arms
        for ident in cams:
            matched=[r for r in paired if r['matched']=='1' and r['heat']=='2' and r['id']==ident]
            assert {r['group'] for r in matched}==raw_arms
    evidence=[]
    names={'B':'terrain_irradiance,land_radiance','C':'town_sun','D':'city_reflection',
           'E':'water_radiance,sea_fs,night lake','F':'canopy_visibility,leaf depth,terrain transfer',
           'G':'city BLAS,face records,solar bounds','H':'landscape,hills,tree_fs,sea_fs,terrain_irradiance',
           'K':'kovik_pane,kovik_surface,kovik_rooms','L':'town_sun intersector','M':'reflectWater,water_radiance,sea_fs',
           'N':'at_night,period_has,sun.w,optics.xy','O':'land_radiance,windows,rooms','P':'land_radiance scope'}
    frames=read(base/'images.csv')
    overlap=read(base/'checks/reflection-overlap.csv')
    assert [r['id'] for r in overlap]==list(cams)
    assert all(int(r['M_changed'])==int(r['M_equal_E_RGBA'])==
               int(r['M_in_D_changed'])+int(r['M_outside_D']) for r in overlap)
    assert all(r[k] in paths for r in overlap for k in 'ADEHM')
    order=read(base/'checks/proxy-order.csv')
    assert len(order)==6
    for r in order:
        match=next(t for t in timing if t['group']=='G' and t['id']==r['id'] and t['run']==r['run'])
        assert match['X_minus_A_fps']==r['delta_fps'] and match['abs_A_drift_pct']==r['drift_pct']
    for i in cams:
        choice={r['variant']:r for r in frames if r['id']==i}
        assert int(choice['return']['changed'])==0
        for arm in labels:
            sample=choice['return' if arm=='A' else arm]
            assert sample['id']==i
            def runs(pairs):
                return span(r['run'] for r in pairs if r['id']==i and r['group']==arm and r['matched']=='1')
            extra={'M':'checks/reflection-overlap.csv','E':'checks/reflection-overlap.csv',
                   'G':'checks/proxy-order.csv' if i in ('07','21','35') else ''}.get(arm,'')
            evidence.append(dict(change='ISO173-'+codes.get(arm,arm)+'-'+i,object_id=names.get(arm,'A/J original full scene'),
                indirect_dependency='scene_ray,city_reflection' if arm in 'ME' else '',crosscheck=extra,
                owner='main',shot=i,period=(int(i)-1)//14,quality=1,before=sample['reference'],after=sample['file'],
                method='hardware RT, 1536x1081 to 2853x2007',stages=runs(stages),timing=runs(timing),
                diff_gt8=sample['gt8'],diff_max=sample['max'],rgb_equal=int(int(sample['changed'])==0),
                control_return=choice['return']['file'],product_174=choice['174']['file'],
                review='baseline' if arm=='A' else 'cost probe only' if arm in 'BCDEFGH' else 'nonidentical sample' if int(sample['changed']) else 'sample equal'))
    write('checks/effects.csv',evidence)
    print('Verified PNG identifiers and checksums',len(paths),'effect/shot combinations',len(evidence))
    runs=read(base/'checks/runs.csv')
    assert all(int(r['missing_after_warmup'])==0 for r in runs if r['mode'] in ('timing','city'))
    assert all(r['rt']=='1' and r['streaming']=='0' for r in runs if r['build']=='173')
    assert all(str(int(k)) in (base/'checks'/f'install{k}.log').read_text() for k in (173,174))
    assert '回读 172 → 173' in (base/'checks/install173.log').read_text()
    assert '回读 173 → 174' in (base/'checks/install174.log').read_text()
    print('Version readbacks verified. Presentation captures valid after warmup.')
    s=[r for r in runs if r['build']=='173' and r['mode']=='timing']
    print('Timing raw / after warmup / missing after warmup',*(sum(int(r[key]) for r in s) for key in ('frames','timed','missing_after_warmup')))
    for name in ['README.md','METHOD.md','impact.md','TABLES.md']:
        for link in re.findall(r'\]\(([^)]+)\)',(base/name).read_text()):
            assert (base/link.split('#')[0]).exists(),link
    print('Markdown resource paths verified.')
if __name__=='__main__':audit()
