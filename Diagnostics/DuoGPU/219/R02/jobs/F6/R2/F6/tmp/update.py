from pathlib import Path
import re
f=Path('cpu.hpp')
s=f.read_text().replace('with contraction disabled by check.py.', 'with both separate and contractible expressions.')
s=s.replace('struct Surface { F4 clip; F3 p,n; F4 paint; F3 local;', '''// Host model of packed_float3: no member swizzles, 12 bytes, lane indexing.
struct PackedF3 {
    float values[3];
    PackedF3() = default;
    PackedF3(F3 v):values{v.x,v.y,v.z} {}
    operator F3() const {return F3{values[0],values[1],values[2]};}
    float operator[](uint i) const {return values[i];}
    float& operator[](uint i) {return values[i];}
};
static_assert(sizeof(PackedF3)==12 && alignof(PackedF3)==4);
struct Surface { F4 clip; F3 p,n; F4 paint; PackedF3 local;''')
s=s.replace('float footprint;', '''float footprint;
struct QuadInputs {
    F3 points[4];
    int lane;
    int branch;
};
QuadInputs quad;
int flipped,degenerate,brightSky,closeHit,backHit,farHit,missHit;
''')
s=s.replace('return F3{footprint,0,0};','''int first=quad.lane & 2;
    return quad.points[first+1]-quad.points[first];''')
s=s.replace('return F3{0,footprint,0};','''int first=quad.lane & 1;
    if(quad.branch==1) ++flipped;
    if(quad.branch==2) ++degenerate;
    return quad.points[first+2]-quad.points[first];''')
s=s.replace('return 0.47f+r*0.2f;', '''if(quad.lane==2){ ++brightSky; return F3{2.6f,1.3f,0.4f}+r*0.16f; }
    return 0.47f+r*0.2f;''')
s=s.replace('return {p.x<0?620.f:509.f,F3{0,1,0},F4{0.5f,0.2f,0.7f,49}};', '''float d=quad.lane==0?129.f:quad.lane==1?410.f:quad.lane==2?509.f:620.f;
    bool back=quad.lane==0 || quad.lane==2;
    closeHit+=d<410.f; farHit+=d>410.f && d<620.f; missHit+=d>=620.f;
    backHit+=back && d<620.f;
    return {d,F3{0,back?-1.f:1.f,0},F4{0.5f,0.2f,0.7f,49}};''')
f.write_text(s)
f=Path('cases.hpp')
s=f.read_text()
for i,k in enumerate("xyz"):s=s.replace('s.local.'+k, 's.local['+str(i)+']')
s=s.replace('        compareAircraft(i,s,g);','''        // Within each group of four, use the same position plane and
        // horizontal/vertical neighbour differences. Include reversed
        // winding and zero-area triangles. Other attributes remain synthetic.
        quad.lane=i%4;quad.branch=(i/4)%3;
        const float dx=width[(i/4)%6];
        const F3 u{dx,0,0}, v=quad.branch==2?u:F3{0,quad.branch==1?-dx:dx,0};
        for (int j=0;j<4;++j) quad.points[j]=F3{0.f,0.f,-0.85f}+(j&1?u:F3{})+(j&2?v:F3{});
        s.p=quad.points[quad.lane];
        if (i%32<4) {
            s.n=F3{};
            s.part=1.f;g.seat.z=-6.0f;s.occlusion.x=1.f;
            s.paint.w=quad.lane<2?5.f:4.899f;
        }
        compareAircraft(i,s,g);''')
s=s.replace('    printf("exact CPU', '''    if(!(flipped && degenerate && brightSky && closeHit && backHit && farHit && missHit)) return 3;
    printf("per side reversed=%d degenerate=%d brightSky=%d hitNear=%d backFace=%d fade=%d miss=%d\\n",
        flipped/2,degenerate/2,brightSky/2,closeHit/2,backHit/2,farHit/2,missHit/2);
    printf("exact CPU''')
f.write_text(s)
f=Path('check.py')
s=f.read_text().replace("D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')","D = HERE.parents[3]")
s=s[:s.index('def fn(')]+'''def fn(src, name):
    return patch.block(src, name)


def stage_guard(src):
    # Run before CPU adaptation can strip attributes.
    code = patch._mask(src)
    for name in patch.ENTRIES:
        helper = patch.block(src, 'f6_'+name, code)
        entry = patch.block(src, name, code)
        if not helper.startswith('inline metal::float4 f6_') or any(t in helper for t in ('[[', 'Output', '.local.')):
            raise ValueError('stage-only type or packed field in helper')
        if entry.count('return '+name+'Output { f6_'+name+'(')!=1:
            raise ValueError('missing stage output wrapper')
        if helper.count('discard_fragment(') != {'air_fs':2,'canopy_fs':1}.get(name,0):
            raise ValueError('discard drift')


'''+s[s.index('def static_check'):]
s=s.replace('    reduced = b.replace(marker, \'\')',"""    stage_guard(b)
    reduced = b.replace(marker, '')
    am, bm = patch._mask(a), patch._mask(b)""")
s=s.replace('orig = fn(a, name)','orig = patch.block(a, name, am)').replace('wrap = fn(b, name)','wrap = patch.block(b, name, bm)').replace("helper = fn(b, 'f6_' + name)","helper = patch.block(b, 'f6_' + name, bm)")
s=s.replace('            assert new == original, name',"""            restored = re.sub(r'\\breturn ([^;{}]+);', r'return '+name+r'Output { \\1 };',new)
            assert restored == original, name""")
s=s.replace('def cpu(bases, test):',"def cpu(bases, test, contract='off'):")
s=s.replace("            code = [fn(src, n) for n", """            masked = patch._mask(src)
            code = [patch.block(src, n, masked) for n""")
s=s.replace("code.append(fn(src, 'f6_' + n))","code.append(patch.block(src, 'f6_' + n, masked))").replace("code.append(fn(src, n))","code.append(patch.block(src, n, masked))")
s=s.replace("""            params = fn(a, name).split(') {')[0].splitlines()[3:]
            args = ['s', 's.clip']
            for k, p in enumerate(params):
                args.append('g' if 'Globals&' in p else 'Resource{' + str(k+1) + '}')""","""            params = patch.parameters(fn(a, name).split(') {')[0])
            args = []
            for k, (typ, param, attr) in enumerate(params):
                args.append({'stage_in':'s', 'position':'s.clip'}.get(attr,
                      'g' if param=='g' else 'Resource{' + str(k+1) + '}'))""")
s=s.replace("('fixture-' + sha256", "('fixture-' + contract + '-' + sha256")
s=s.replace("'-ffp-contract=off'", "'-ffp-contract='+contract")
s=s.replace("        expect_error(patch.transform, src+'\\n', 'on')\n        expect_error(patch.transform, src+'\\n', 'split')","""        if name in LIBS:
            for mode in ('split', 'on'):
                for old in ('[[texture(12)]]', 'float _e235 = g.seat.z;', 'float _e8 = sat(metal::dot(n_17, h_8));'):
                    assert old in src
                    expect_error(patch.transform, src.replace(old, old+' '), mode)""")
s=s.replace("            cpu(originals, outputs)", """            for policy in ('off','on'):
                print('Clang CPU -O0 -ffp-contract='+policy, flush=True)
                cpu(originals, outputs, policy)""")
f.write_text(s)
