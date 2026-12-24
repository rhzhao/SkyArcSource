"""Small isolated geometry fixtures, no renderer or full-scene build."""
from pathlib import Path
import hashlib
import subprocess
import chain
import patch

J=Path(__file__).resolve().parent
def run(out,rust,dep):
    world=(chain.APPLE.parent/'world.rs').read_text()
    scene=(chain.APPLE/'scene.rs').read_text()
    survey=(chain.APPLE.parent/'world/survey.rs').read_text()
    assert 'let bake = Bake::Survey;' in scene and 'world::map_settlements(true, bake, Some(127))' in scene
    assert 'pub(crate) xyz: [f32; 3]' in survey and 'pub(crate) normal_class: [i8; 4]' in survey
    assert 'SURVEY_STRIDE == 28' in survey and 'std::mem::size_of::<Vertex>() == 44' in survey
    assert 'let class = if v.part == 3.5 { 127 } else { v.part as i8 };' in survey
    for name in patch.LIBS:
        msl=(chain.D/'baseline/A1'/(name+'.metal')).read_text()
        assert '(tag_1 == 127) ? 3.5 : static_cast<float>(tag_1)' in msl
        for vs in ('ridge_vs','land_vs','settlement_vs'):
            block=msl.split(f'vertex {vs}Output {vs}(',1)[1].split('\n}',1)[0]
            if vs=='settlement_vs':
                assert 'place(' in block and 'unpack_survey(' in block
            else:
                assert 'g.origin' in block and 'g.vp' in block and ' * metal::float4(p_' in block
    for n in ('batches219.rs','side219.rs','survey_test.rs'):
        (out/n).write_bytes((J/n).read_bytes())
    # Keep the original 16 m and 2 m patch indexing through m.cut, without
    # any decorations, lighting bake or persistent data.
    detail=world.split('pub(crate) fn detailed_map(',1)[1]
    detail=detail[detail.index('    let (i, j)'):detail.index('    m.decorate(')]
    detail=patch._one(detail,'    let mut m = Mesh { bake,atlas, ..Default::default() };','')
    (out/'fine.inc').write_text('{\n'+detail+'}\n')
    coarse=world.split('pub(crate) fn terrain_for(',1)[1]
    coarse=coarse[coarse.index('            let cascade ='):coarse.index('            let mid = (high + low)')]
    (out/'ridge.inc').write_text('{\n'+coarse+'}\n')
    assert 'radius: 790. + (high - low) * 0.5' in world
    assert 'part: 0.' in world.split('fn terrain_vertex(',1)[1].split('struct Dice(',1)[0]
    lake=world.split('fn map_sites(',1)[1]
    a=lake.index('        let (cx, cz, y, rx, rz, angle)')
    b=lake.index('        if bake == lighting::Bake::Sunset',a)
    c=lake.index('            const RINGS:',b)
    d=lake.index('        } else {\n            for k in 0..128',c)
    lake=lake[a:b]+lake[c:d]
    lake=patch._one(lake,'let legacy_shadow = bake == lighting::Bake::Sunset;','')
    lake=patch._one(lake,'-1. - if legacy_shadow { lighting::eclipse(point, bake.direction(false)) } else { 0. }','-1.')
    (out/'lake.inc').write_text('{\n'+lake+'}\n')
    cmd=[rust/'rustc','--edition=2021','survey_test.rs','-o','survey']
    names={'glam':'a9b74585eb23c0a3', 'sky_world':'e95172daf69d0bab'}
    for name,suffix in names.items():
        lib=dep/name.replace('_','-')/suffix/'out'/f'lib{name}-{suffix}.rlib'
        cmd.extend(['--extern',f'{name}={lib}'])
        print('fixture dependency',lib.name,hashlib.sha256(lib.read_bytes()).hexdigest())
    for path in dep.glob('*/*/out'):
        cmd.extend(['-L','dependency='+str(path)])
    subprocess.run(cmd,cwd=out,check=True)
    subprocess.run([out/'survey'],cwd=out,check=True)
