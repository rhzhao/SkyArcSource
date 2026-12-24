"""Light CPU and static checks only. No cargo, Metal build, GPU or device."""
import difflib
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import pins
from pins import PEERS

import patch
import chain
import endpoint
import rollback_test

D = patch.BASE
J = patch.HERE.resolve()
B = D / 'baseline/src218'
A = B / patch.APPLE
RUST = Path((B / '.local/rust-home').read_text().strip()) / 'rustup/toolchains/stable-aarch64-apple-darwin/bin'


def load(name, folder):
    spec = importlib.util.spec_from_file_location(name, folder / 'patch.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def reject(fn):
    try:
        fn()
    except ValueError as e:
        print('rejected:', e)
    else:
        raise AssertionError('failed to reject')


def verify_staging(out, src, edits):
    # No writes in the shared D/work. Mirror the path rules under our own
    # temporary directory, using only the files needed for this unit test.
    private = out/'boundary'
    demo = private/'work'/'scratch'
    apple = demo/patch.APPLE
    apple.mkdir(parents=True)
    for name in (*edits, 'render.rs'):
        (apple/name).write_text(src[name])
    for f in [D/'baseline/A1.sha256', *((D/'baseline/A1').glob('*.metal')),
              A/'scene.rs',A/'pipeline.rs']:
        dest = private/f.relative_to(D)
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(f.read_bytes())
    try:
        patch.BASE = private
        link = private/'work'/'linked'
        link.symlink_to(demo, target_is_directory=True)
        reject(lambda:patch.apply(link))
        app=private/'work'/'app'
        app.mkdir()
        reject(lambda:patch._target(app))
        rollback_test.exercise(demo,patch.apply_bundle,(*patch.SOURCES,*edits))
        rollback_test.exercise(demo,patch.apply,patch.SOURCES)
        patch.apply(demo)
        reject(lambda:patch.apply(demo))
        core=apple/'v219.rs'
        core.write_text(patch._one(src['v219.rs'],'EDGE_ENABLED: bool = false','EDGE_ENABLED: bool = true'))
        reject(lambda:patch.plan_adapter(demo))
        core.write_text(src['v219.rs'])
        assert patch.plan_adapter(demo)==edits
        assert all((apple/name).read_text()==src[name] for name in edits)
        rollback_test.exercise(demo,patch.apply_adapter,edits)
        patch.apply_adapter(demo)
        for name, changed in edits.items():
            assert (apple/name).read_text() == changed
        reject(lambda:patch.apply_adapter(demo))
        os.link(apple/'scene.rs', private/'hard')
        reject(lambda:patch._target(demo))
    finally:
        patch.BASE = D
    diff=[]
    for name, data in {**edits, **{n:(J/n).read_text() for n in patch.SOURCES}}.items():
        old=src.get(name,'')
        if not old: assert name in patch.SOURCES
        rel=str(patch.APPLE/name)
        diff.extend(difflib.unified_diff(old.splitlines(True), data.splitlines(True),
                                       fromfile='a/'+rel if old else '/dev/null',tofile='b/'+rel))
    (out/'minimal.patch').write_text(''.join(diff))
    print('private staging, duplicate/link checks, per-file overlay and minimal.patch OK')


def verify():
    if not __debug__ or not sys.dont_write_bytecode:
        raise RuntimeError('run with python3 -Bu, without optimization')
    os.environ['TMPDIR'] = str(J / 'tmp')
    (J/'tmp').mkdir(exist_ok=True)
    assert (J/'tmp').resolve(strict=True) == J/'tmp'
    out = Path(tempfile.mkdtemp(prefix='check-', dir=J / 'tmp'))
    print('artifacts:', out)
    for label, expected in [('218', '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'),
                            ('A1', '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')]:
        file = D / 'baseline' / (label + '.sha256')
        assert hashlib.sha256(file.read_bytes()).hexdigest() == expected
        if label == 'A1':
            for line in file.read_text().splitlines():
                sha, name = line.split()
                src = (D / 'baseline/A1' / name).read_bytes()
                assert hashlib.sha256(src).hexdigest() == sha
                if name != 'post.metal':
                    for vs in [b'ridge_vs(', b'land_vs(', b'facade_vs(']:
                        assert vs in src
            print('A1 seven frozen files match')
    print('MSL pinned graph:', patch.audit_shaders())
    hardware = (D/'baseline/A1/hardware.metal').read_text()
    reject(lambda:patch._coverage(hardware.replace('return ridge_fsOutput', 'metal::discard_fragment(); return ridge_fsOutput',1)))
    reject(lambda:patch._coverage(hardware.replace('struct facade_fsOutput {', 'struct facade_fsOutput { float z [[depth(any)]];',1)))
    at=hardware.index(') {',hardware.index('metal::float4 hills('))+3
    reject(lambda:patch._coverage(hardware[:at]+'metal::discard_fragment();'+hardware[at:]))
    reject(lambda:patch._coverage(hardware.replace('return sky_fsOutput','metal::discard_fragment(); return sky_fsOutput',1)))
    reject(lambda:patch._coverage(hardware.replace('struct land_vsOutput {','struct land_vsOutput { float d [[clip_distance]];',1)))
    manifest=(D/'baseline/218.sha256').read_text()
    for file in [A/n for n in ('geometry.rs','inputs.rs','scene.rs','pipeline.rs','render.rs',
                               'mod.rs','trial.rs','host.rs','notes.rs','lab218.rs','ui.rs','trace.rs')]+[B/'crates/sky-world/src/kovik.rs',B/'platform/Apple/duo-flight.py',B/'platform/Apple/duo-nora.py']:
        assert hashlib.sha256(file.read_bytes()).hexdigest()+'  '+str(file.relative_to(B)) in manifest.splitlines(), file
    print('218 touched source/fixture hashes OK')
    inputs = pins.verify()
    v3 = load('v3_patch', PEERS/'V3')
    files = ['mod.rs','geometry.rs','scene.rs','pipeline.rs','render.rs']
    def adapter(s):
        return patch._adapter(*(s[n] for n in files),s['v219.rs'])
    src=chain.before(PEERS)
    original = src.copy()
    default_add,default_changes=v3.prepare(original.__getitem__,False)
    default=chain.finish({**original,**default_add,**default_changes})
    assert 'EDGE_ENABLED: bool = false' in default['v219.rs']
    assert not any('hiz219' in s for s in default.values())
    assert 'self.ends = [0; PAGES]' in default['v219.rs']
    assert 'Ok(None) => return valid' in default['v219.rs']
    assert 'scene.experiment218.rejected == u32::MAX' in default['render.rs']
    assert default['mod.rs'].index('if t.finished(now) {') < default['mod.rs'].index('let v1_ok = geometry::v219::finish();') < default['mod.rs'].index('self.gpu.finalize_v3(v1_ok);')
    assert '8192 - 3' in default['v3_core.rs'] and 'words[len + 1..] != [1, 2]' in default['v3_core.rs']
    assert default['mod.rs'].count('lab218::trial_closed()')==1
    assert default['lab218.rs'].count('pub(super) fn trial_closed()')==1
    print('R6 static VA: edge disabled, no V2, C03 endpoint, V1 before V3, three controls')
    edits = adapter(src)
    assert edits['scene.rs'].endswith(src['scene.rs'].split('impl Scene {\n',1)[1])
    reject(lambda: adapter({**src, **edits}))
    reject(lambda: adapter({**src, 'geometry.rs':src['geometry.rs'].replace('pub facade: bool,','')}))
    reject(lambda: adapter({**src, 'scene.rs':src['scene.rs'].replace('0..m.cut','1..m.cut')}))
    reject(lambda: adapter({**src, 'scene.rs':src['scene.rs'].replace('GreaterEqual','Greater')}))
    reject(lambda: patch._target(B))
    reject(lambda: patch._target(J))
    reject(lambda: adapter({**src,'pipeline.rs':src['pipeline.rs'].replace('if !fs.is_empty() {','if true {')}))
    assert 'pipe("land_vs", "")' in edits['pipeline.rs']
    assert 'pipe("ridge_vs", "")' in edits['pipeline.rs']
    assert edits['geometry.rs'].index('let generation219') < edits['geometry.rs'].index('let hiz_solid219')
    assert 'gp.fine(' not in edits['scene.rs'].split('fn hiz_observe219')[1].split('    #[cfg(target_os = "ios")]')[0]
    reject(lambda:adapter({**src,'scene.rs':src['scene.rs'].replace('gp.fine(', 'gp.drift(')}))
    reject(lambda:adapter({**src,'v219.rs':src['v219.rs'].replace('use c04b219::shore;', '')}))
    verify_staging(out,src,edits)
    src.update(edits)
    additions,combined=v3.prepare(src.__getitem__,True)
    merged=combined
    merged_pipeline=combined['pipeline.rs']
    v3geo=combined['geometry.rs']
    assert 'hiz_depth219' in merged_pipeline and 'v3_depth' in merged_pipeline
    assert merged['scene.rs'].count('self.hiz_observe219(')==1
    assert 'fn hiz_query219' in v3geo and 'fn v3_indirect' in v3geo
    assert 'hiz219::Observer' in additions['v3.rs']
    assert 'hiz_veto219' in merged['v219.rs']
    assert 'v219::shore(' in v3geo
    clone=out/'replay'
    apple=clone/patch.APPLE
    apple.mkdir(parents=True)
    for name,data in original.items():
        (apple/name).write_text(data)
    deltas=[(out/'minimal.patch',{**edits, **{n:(J/n).read_text() for n in patch.SOURCES}})]
    assert (out/'minimal.patch').read_bytes()==(J/'minimal.patch').read_bytes()
    extra=PEERS/'V3/minimal-vb.patch'
    deltas.append((extra,{**additions,**combined}))
    reference=pins.read(PEERS/'V3/full-vb.sha256')
    assert reference=={n:hashlib.sha256(data.encode()).hexdigest() for n,data in {**additions,**combined}.items()}
    print('frozen V3 VB sources byte-exact',len({**additions,**combined}))
    for delta,expect in deltas:
        permitted={f'{prefix}/{patch.APPLE}/{n}' for n in expect for prefix in ('a','b')}
        for line in delta.read_text().splitlines():
            if line.startswith(('--- ','+++ ')):
                assert line[4:] in permitted or line[4:]=='/dev/null'
        subprocess.run(['/usr/bin/patch','-p1','-F','0','-f','-i',delta],cwd=clone,check=True)
        assert all((apple/n).read_bytes()==data.encode() for n,data in expect.items())
        print('delta matches script exactly',delta.name)
    final=chain.finish({**src,**combined,**additions})
    print('R5 I2/I1, R6 V1.plan, R5 C03 delayed hooks and registry, original G1 GC3, R6 V2/V3, motion, map')
    endpoint.exercise(endpoint.fixture(out,RUST,original,final,v3),'R5')
    compat=J/'compat/C03'
    try:
        chain.before(PEERS,compat)
    except ValueError as e:
        assert 'GP219 anchor count 0' in str(e) and 'post: make(' in str(e),e
        print('R6 C03 + optional R3 G1 rejected as expected:',e)
    else:
        raise AssertionError('unexpected G1 protocol change')
    bare=chain.before(PEERS,compat,with_g1=False)
    bare.update(adapter(bare))
    v3.prepare(bare.__getitem__,True)
    print('R6 C03 standalone no G1: V2 and V3 prepare OK')
    alt=chain.before(PEERS,compat,with_g1='compat')
    assert alt['pipeline.rs'].count('            seq219: 0,\n            gen219: 0,')==1
    assert 'gp219: None' in alt['pipeline.rs']
    with_v2={**alt,**adapter(alt)}
    added,changed=v3.prepare(with_v2.__getitem__,True)
    alt_final=chain.finish({**with_v2,**added,**changed})
    for name,tokens in [('scene.rs',['self.experiment218.seq = pipes.seq219;',
                         'self.experiment218.gen = pipes.gen219;', 'super::lab218::note_use(&self.experiment218);']),
                         ('pipeline.rs',['p.seq219 = super::lab218::next_programs_seq();',
                         'p.gen219 = super::lab218::build_gen();'])]:
        for token in tokens:
            assert alt_final[name].count(token)==alt[name].count(token)==1,token
    compat_out=out/'compat'
    compat_out.mkdir()
    print('R6 C03 + private G1 compatibility branch, original seq and generation references preserved')
    endpoint.exercise(endpoint.fixture(compat_out,RUST,alt,alt_final,v3),'R6')
    for name in ('mod.rs','lab218.rs','pipeline.rs','scene.rs','render.rs','geometry.rs'):
        (compat_out/name).write_text(alt_final[name])
        subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true',
                        '--emit','stdout',compat_out/name],check=True,stdout=subprocess.DEVNULL)
    for name,data in final.items():
        if not name.endswith('.rs'):
            continue
        (out/name).write_text(data)
        subprocess.run([RUST/'rustfmt','--edition','2021','--config','skip_children=true',
                        '--emit','stdout',out/name],check=True,stdout=subprocess.DEVNULL)
    shader = (J/'hiz219.metal').read_text()
    assert shader.count('kernel void ') == 2
    assert shader.count('{') == shader.count('}') and shader.count('(') == shader.count(')')
    assert 'blocker > target + vh_bias(blocker)' in shader and 'access::read' in shader
    assert not any(s in shader for s in ['indirect','discard_fragment','access::write','atomic_'])
    assert 'r.w < layer.y' in shader and 'r.z < layer.x' in shader
    assert 'bool previous = good == 0.75f && bad == 0.0f' in shader
    assert 'ptr.add(lane).write_unaligned(-1.)' in (J/'hiz219.rs').read_text()
    assert shader.count(' : -1.0f;') == 2 and shader.count('= previous ? vh_min(')==2
    assert 'control[0] = valid ? frame.stamp : uint4(0)' in shader
    assert '&& !vh_behind(good, good) && !vh_behind(0.5f, bad)' in shader
    print('MSL structural checks only')
    for local, other in [('ref_indirect.rs','indirect.rs'),('ref_core.rs','v3_core.rs')]:
        assert (J/local).read_bytes()==(PEERS/'V3'/other).read_bytes()
    v3vb = additions['v3_vb.rs']
    assert v3vb.count('.v3_indirect(') == 1
    assert '.v3_indirect(e, s.first..s.first + s.count, &full, i, offset)' in v3vb
    for token in ['if i != issued.len()', 'issued.push((i, offset));',
                  'bound != i || offset != i as u64 * STRIDE','full_instance,proposal_executed',
                  'if !slots.is_empty() || clear.len() != 1','return self.close_frame(serial);']:
        assert token in v3vb,token
    for token in ['args.contents().is_null()','(slot as u64).checked_mul(20)!=Some(at)',
                  'words != [ix.end-ix.start,1,ix.start,0,0]']:
        assert token in v3geo,token
    core=additions['v3.rs']
    assert 'n.div_ceil(GROUP).max(1)' in core and 'audit::actual(&p.expected, calls)' in core
    assert core.index('audit::controls(&words, records.len())?')<core.index('state.finish(cmd,serial,')
    assert 'c.set_buffer(1, Some(&proposed), 0)' in v3vb
    print('R6 VB-I call uses full only. Proposed is compute output. No VB-P.')
    for test in [J/'cpu_test.rs',J/'block_test.rs',J/'batch_test.rs',J/'binding_test.rs']:
        binary = out/test.stem
        subprocess.run([RUST/'rustc','--edition=2021','--test',test,'-o',binary],cwd=out,check=True)
        result = subprocess.run([binary,'--test-threads=1'],cwd=out,stdout=subprocess.PIPE,text=True)
        for line in result.stdout.splitlines():
            print(line.split('; finished in ')[0])
        result.check_returncode()
    assert inputs == pins.verify()
    print('PASS R6 CPU/static only. No renderer run, VB-P or execution evidence.')

if __name__ == '__main__':
    verify()
