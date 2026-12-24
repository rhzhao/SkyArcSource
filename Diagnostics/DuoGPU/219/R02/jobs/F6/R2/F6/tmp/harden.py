from pathlib import Path
p=Path('profile/selector.rs')
s=p.read_text()
s=s.replace('#[derive(Clone, Copy)]\npub struct Snapshot {','''// Validate the exact submitted index range before it becomes eligible.
// The caller supplies raw (part, paint.w) for each referenced vertex.
// A missing index, a changed generation, or a different LOD invalidates this proof.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RangeKey {
    pub key: Key,
    pub mesh_revision: u64,
    pub index_count: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Proof(RangeKey);

pub fn certify(range: RangeKey, vertices: impl IntoIterator<Item=Option<(f32,f32)>>) -> Option<Proof> {
    if range.index_count == 0 || range.index_count % 3 != 0 { return None; }
    let mut seen = 0;
    for input in vertices {
        let (part, w) = input?;
        if !part.is_finite() || !w.is_finite() || seen == range.index_count {return None;}
        let valid = match range.key.model {
            Aircraft::Arc07 => (part==0. || part==1. || part==15.) && w<9.75,
            Aircraft::Arc49 => (part==0. || part==1.) && w>=100. && w-100.<9.75,
            Aircraft::Quad => part>=20. && w<100.,
        };
        if !valid {return None;}
        seen+=1;
    }
    (seen==range.index_count).then_some(Proof(range))
}

#[derive(Clone, Copy)]
pub struct Snapshot {
    pub body_range: RangeKey,''')
s=s.replace('validated: Option<Key>', 'validated: Option<Proof>')
s=s.replace('validated != Some(f.raster)', 'f.body_range.key != f.raster || validated != Some(Proof(f.body_range))')
s=s.replace('            raster: k,','            body_range: RangeKey { key:k, mesh_revision:1, index_count:3 },\n            raster: k,')
s=s.replace('let p = Some(f.raster);','let p = Some(Proof(f.body_range));').replace('Some(q.raster)','Some(Proof(q.body_range))')
s=s.replace('Some(Key {\n                        model,\n                        generation: 99\n                    })','Some(Proof(RangeKey { mesh_revision: 99, ..f.body_range }))')
s=s.replace('    #[test]\n    fn switch_and_restore()', '''    #[test]
    fn proof_is_for_one_exact_range() {
        for (model,good,bad) in [
            (Aircraft::Arc07,(15.,1.),(2.,1.)),
            (Aircraft::Arc49,(0.,108.),(3.,1.)),
            (Aircraft::Quad,(20.,1.),(0.,1.))] {
            let range=frame(model,5).body_range;
            assert!(certify(range,[Some(good);3]).is_some());
            for invalid in [None,Some(bad),Some((good.0,f32::NAN))] {
                assert_eq!(certify(range,[Some(good),invalid,Some(good)]),None);
            }
            assert_eq!(certify(range,[Some(good);2]),None);
            assert_eq!(certify(range,[Some(good);4]),None);
        }
    }

    #[test]
    fn switch_and_restore()''')
p.write_text(s)
p=Path('check.py')
s=p.read_text().replace("""    src = re.sub(r'\\[\\[.*?\\]\\]', '', src)""","""    # Remove only recognised stage argument attributes. Reject any other
    # occurrence rather than erasing a newly introduced return attribute.
    src = re.sub(r'\\[\\[(?:stage_in|position|(?:buffer|texture|sampler)\\(\\d+\\))\\]\\]', '', src)
    if '[[' in src or re.search(r'inline\\s+\\w+_fsOutput', src):
        raise ValueError('unsupported stage attribute or helper output')""")
s=s.replace("D = HERE.parents[3]", "D = next(p for p in HERE.parents if (p/'baseline/A1.sha256').is_file())")
s=s.replace("def main():",'''def rejection_checks(original, reference):
    source = patch.transform(original, 'on')
    for old, bad in [('inline metal::float4 f6_air_fs','inline air_fsOutput f6_air_fs'),
                     ('s.local;', 's.local.xz;'), ('metal::discard_fragment();', '')]:
        assert old in source
        expect_error(stage_guard, source.replace(old, bad, 1))
    expect_error(adapt, 'inline air_fsOutput bad() {}')
    expect_error(adapt, 'float x [[color(0)]];')
    expect_error(patch.parameters, 'fragment X x(X q [[stage_in]], constant Globals& g [[buffer(1)]]')
    assert patch.block('float test() { /* } */ if (true) {\\n} // }\\nreturn 1.; }\\n', 'test').endswith('return 1.; }')
    pipe = (BASE/'src218/graphics/src/apple/pipeline.rs').read_text()
    assert patch.dispatch(reference, pipe, reference) == 1
    for old,bad in [('accel.sizes_for(self.block_count, quad, arc49)','accel.sizes_for(self.block_count, quad, false)'),
                    ('&pipes.air);\\n            plane.mid.draw','&pipes.skin);\\n            plane.mid.draw'),
                    ('if shock_visible {','if !shock_visible {'),
                    ('&pipes.rotor } else { &pipes.canopy','&pipes.canopy } else { &pipes.rotor')]:
        assert old in reference
        expect_error(patch.dispatch,reference.replace(old,bad,1),pipe,reference)
    for old,bad in [('skin: pipe("air_vs", "skin_fs")','skin: pipe("air_vs", "air_fs")'),
                    ('"settlement_vs", "land_fs", false','"air_vs", "air_fs", false')]:
        assert old in pipe
        expect_error(patch.dispatch,reference,pipe.replace(old,bad),reference)
    print('stage attributes, packed access, discard, parser and six dispatch negatives rejected')


def main():''')
s=s.replace("    assembled = patch.apply", """    rejection_checks(originals['hardware'], (BASE/'src218/graphics/src/apple/scene.rs').read_text())
    assembled = patch.apply""")
s=s.replace("    print('roundtrip, scope,", """    # Foreign edits are only allowed outside the checked slice.
    for n in LIBS:
        mixed = originals[n] + '\\n// unrelated extra module\\nfloat outside_f6() { return 3.0; }\\n'
        assert patch.transform(mixed).endswith(mixed[len(originals[n]):])
    print('roundtrip, scope,""")
p.write_text(s)
