from pathlib import Path
p=Path('check.py')
s=p.read_text().replace('import hashlib','import difflib\nimport hashlib')
s=s.replace('def verify():','''def verify_staging(out, src, edits):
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
        patch.apply(demo)
        reject(lambda:patch.apply(demo))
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


def verify():''')
s=s.replace("    v1 = load",'''    at=hardware.index(') {',hardware.index('metal::float4 hills('))+3
    reject(lambda:patch._coverage(hardware[:at]+'metal::discard_fragment();'+hardware[at:]))
    manifest=(D/'baseline/218.sha256').read_text()
    for file in [A/n for n in ('geometry.rs','inputs.rs','scene.rs','pipeline.rs','render.rs')]+[
        B/'crates/sky-world/src/kovik.rs',B/'graphics/assets/atlas148/grade.f32',
        B/'graphics/src/world.rs',B/'graphics/src/world/kovik.rs',B/'graphics/src/world/survey.rs']:
        assert hashlib.sha256(file.read_bytes()).hexdigest()+'  '+str(file.relative_to(B)) in manifest
    print('218 touched source/fixture hashes OK')
    partners=[J.parent/'V1/patch.py',J.parent/'V1/v219.rs',J.parent/'V1/c04b219.rs',
              J.parent/'C04/src/c04b219.rs',J.parent/'V3/patch.py',J.parent/'V3/indirect.rs',
              J.parent/'V3/v3.rs',J.parent/'V3/v3_vb.rs',J.parent/'V3/v3_core.rs',
              D/'jobs/02/R2/G1/patch.py',*(D/('jobs/01/R2/'+x+'/patch.py') for x in ('I1','I2','C03'))]
    inputs={f:hashlib.sha256(f.read_bytes()).hexdigest() for f in partners}
    assert inputs[partners[2]]==inputs[partners[3]]
    v1 = load''')
s=s.replace('    src.update(edits)', "    verify_staging(out,src,edits)\n    src.update(edits)")
s=s.replace("    print('PASS (CPU only)')",'''    assert all(digest==hashlib.sha256(f.read_bytes()).hexdigest() for f,digest in inputs.items())
    (out/'partners.sha256').write_text(''.join(f'{h}  {p.relative_to(D)}\\n' for p,h in inputs.items()))
    print('PASS (CPU only)')''')
p.write_text(s)
