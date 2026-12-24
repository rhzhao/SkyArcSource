"""Final invariant and provenance checks for the delivered A1 tables."""
import sys,json
from pathlib import Path
from collections import Counter
from packets import rows,sha,check_pins
from policy import PACK,K,B,D1
HERE=Path(__file__).resolve().parent
D=HERE.parent.parent
def digest(p): return sha(Path(p).read_bytes())
def main():
    check_pins()
    assert sys.dont_write_bytecode
    assert [int(rows(f'proof{i:02d}.csv')[0]['face_stream_exact']) for i in PACK]==[1]*8
    assert all(rows(f'proof{i:02d}.csv')[0]['registration_exact']=='1' and rows(f'proof{i:02d}.csv')[0]['metadata_exact']=='1' for i in range(1,8))
    assert len(rows('registry.csv'))==len(rows('scope.csv'))==1566
    assert len(rows('apertures.csv'))==1372 and len(rows('procedural08.csv'))==68
    assert len(rows('source31.csv'))==96 and all(r['id']=='07-7568ffc566' for r in rows('source31.csv'))
    assert [int(r['centres']) for r in rows('summary31.csv') if r['window']=='all']==[175,191]
    assert all(not int(r['unoccluded']) for r in rows('summary31.csv'))
    assert all(not int(r['unresolved']) for r in rows('low_summary.csv'))
    assert len(rows('frames.csv'))==691*3 and len(rows('new_frames.csv'))==971*6
    assert len(rows('compare.csv'))==54 and len(rows('new_summary.csv'))==36
    assert len(rows('new_parent.csv'))==33732
    assert len(rows('expected-02-f.csv'))==971
    assert len(rows('audit.csv'))==2899 and len(rows('p1_faults.csv'))==84 and len(rows('counterexamples.csv'))==71
    assert len(rows('package_payloads.csv'))==20 and all(x['embedded_exact']=='1' for x in rows('package_payloads.csv'))
    assert len(rows('n01_sources.csv'))==126 and len(rows('n01_boundaries.csv'))==399
    for name in ['routes','audit','new_audit']:
        assert {r['route'] for r in rows(name+'.csv')}=={'F'}
    for name in ['summary','compare','new_summary']:
        for r in rows(name+'.csv'):
            assert not int(r['proved_draws']) and not r['visible_samples'] and int(r['hint_changes_max'])<=2
    assert all(r['static_table_label_deltas'] in ('','0') for r in rows('new_summary.csv'))
    for old,new in zip(rows('tile_materials.csv'),rows('tiles.csv')): assert all(new[k]==v for k,v in old.items())
    refs=set(PACK.values())|{D1/f for f in ['whole.csv','parent.csv','poses.csv','tiles.csv','frozen.rs','frozen.sha256','materials.csv','pages.csv']}
    refs|={B/'graphics/src'/f for f in ['world.rs','world/survey.rs','world/kovik.rs','apple/route/nora.rs','apple/scene.rs','apple/geometry.rs','apple/pipeline.rs','apple/bench219/F/clear_dusk.metal','apple/bench219/F/daylight.metal']}
    refs|={D/'jobs/B2/ability'/f for f in ['routes.csv','frames.csv','tiles.csv','summary.csv','positive31.csv','visible31.csv']}
    refs|={D/'jobs/A3/material_semantics_checker.py',D/'jobs/D1/data/inputs.sha256',D/'jobs/D1/data/outputs.sha256'}
    refs|=set((D/'jobs/D1/data').glob('owner-*.le.z'))
    refs|={D/'snapshots/b231'/f for f in ['audit.json','spec.json','source.sha256']}
    refs|={D/'logs'/f'manifest-{arm}-b231.txt' for arm in ('ios','mac')}
    refs|={D/'work/f231'/r['name'] for r in rows('package_sources.csv')}
    for r,seal in [('01-f','exception.json'),('02-f','record.json')]:
        refs|={D/'runs'/r/f for f in ['spec.json',seal,'data/nora.csv','data/nora219.json','data/flight.csv','data/route218.csv']}
    for file in Path('.').glob('*.reads.sha256'):
        for rec in file.read_text().splitlines():
            sig,name=rec.split('  ',1)
            assert digest(name)==sig
            refs.add(Path(name))
    assert digest(D/'jobs/A3/material_semantics_checker.py')=='91f691d6cc354f6f4316e58a00fb3214e4a0e590a387054b1dc329898b077f5f'
    manifest=''.join(digest(p)+'  '+str(p)+'\n' for p in sorted(refs))
    tgt=Path('inputs.sha256')
    if tgt.is_file(): assert tgt.read_text()==manifest,'inputs changed'
    else: tgt.write_text(manifest)
    print('PASS A1. Input hashes',len(refs),'immutable geometry, 1566 addresses, 691 archived entries and 971 variable poses. P2 all F.')
if __name__=='__main__': main()
