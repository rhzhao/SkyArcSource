"""Photo-only variant derived from each exact compiled S07 input. No shader probes on timed path."""
import os,hashlib,json
from pathlib import Path
y=Path(os.environ['Y'])
out=y/'S07P'
out.mkdir(exist_ok=True)
manifest={}
match_lib=[]
for i,name in enumerate(('hardware','daylight','clear_dusk'),1):
    f=name+'.metal'
    s=(y/'S07'/f).read_text()
    assert '[[buffer(11)]]' not in s and s.count('float town_sun(')==1
    head,site=s.split('float town_sun(')
    site=site.replace('    constant M2Control07& k07,','    constant M2Control07& k07,\n    device metal::atomic_uint* audit07,')
    site=site.replace('constant M2Control07& k07 [[buffer(10)]]','constant M2Control07& k07 [[buffer(10)]]\n, device metal::atomic_uint* audit07 [[buffer(11)]]')
    site=site.replace('dir07, pool07, k07, ', 'dir07, pool07, k07, audit07, ').replace('m2_lookup07(dir07, pool07, k07, audit07, ', 'm2_lookup07(dir07, pool07, k07, ')
    end='''    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));'''
    assert site.count(end)==1
    diag=r'''    const float vis223 = 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e60.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));
    // Independent call at the same origin, gain, range and fade. Never alter the returned value.
    const uint lane223 = g.origin.w > 0.5f ? 16u : 0u;
    const bool hit223 = c07 == 1 || c07 == 2;
    uint hash223 = as_type<uint>(o07.x) * 0x9e3779b1u ^ as_type<uint>(o07.z) * 0x7f4a7c15u ^ as_type<uint>(o07.y);
    hash223 ^= hash223 >> 16u;
    if ((hash223 & 63u) == 0u) {
        const uint kind223 = hit223 ? uint(c07) : (c07 == 0 ? 3u : 4u);
        metal::atomic_fetch_add_explicit(audit07 + lane223 + kind223, 1u, metal::memory_order_relaxed);
        metal::atomic_fetch_add_explicit(audit07 + lane223 + LIBRARY223 + 8u, 1u, metal::memory_order_relaxed);
        if (hit223) {
            // Revisit this exact immutable pair solely to classify a sampled answer.
            S4Head07 head223 = {};
            S4Work07 work223 = {};
            metal::uint2 coarse223 = metal::uint2(0u);
            if (s4_prepare07(dir07,o07,_e57.xyz,k07.frame,head223,coarse223,work223)==4) {
                work223.readRows = false;
                const bool day223 = head223.columns.w == 1u;
                const int stage223 = s4_coarse07(dir07,pool07,head223.grid.y,head223.columns.x,head223.columns.z != 0u,work223,day223);
                uint unused223=0u;
                const int replay223 = stage223==4 ? s4_fine07(pool07,work223,unused223,day223) : stage223;
                uint bucket223 = replay223!=c07 ? 7u : (stage223==4 ? 6u : 5u);
                metal::atomic_fetch_add_explicit(audit07 + lane223 + bucket223, 1u, metal::memory_order_relaxed);
            } else {
                metal::atomic_fetch_add_explicit(audit07 + lane223 + 7u, 1u, metal::memory_order_relaxed);
            }
        }
    }
    if (hit223) {
        const CityHit ref223 = city_query(o07, _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);
        const float a223 = 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, ref223.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));
        if (as_type<uint>(vis223) != as_type<uint>(a223)) {
            metal::atomic_fetch_add_explicit(audit07 + lane223 + 8u, 1u, metal::memory_order_relaxed);
            if (metal::abs(vis223-a223) > 1.0e-5f) {
                const uint rank223 = metal::atomic_fetch_add_explicit(audit07 + lane223 + 12u, 1u, metal::memory_order_relaxed);
                if (rank223==0u) {
                    const uint base223 = 32u + lane223;
                    metal::atomic_store_explicit(audit07 + base223, uint(c07), metal::memory_order_relaxed);
                    metal::atomic_store_explicit(audit07 + base223 + 1u, as_type<uint>(o07.x), metal::memory_order_relaxed);
                    metal::atomic_store_explicit(audit07 + base223 + 2u, as_type<uint>(o07.y), metal::memory_order_relaxed);
                    metal::atomic_store_explicit(audit07 + base223 + 3u, as_type<uint>(o07.z), metal::memory_order_relaxed);
                    metal::atomic_store_explicit(audit07 + base223 + 4u, as_type<uint>(ref223.d), metal::memory_order_relaxed);
                    metal::atomic_store_explicit(audit07 + base223 + 5u, as_type<uint>(vis223), metal::memory_order_relaxed);
                    metal::atomic_store_explicit(audit07 + base223 + 6u, as_type<uint>(a223), metal::memory_order_relaxed);
                }
            }
        }
    }
    return vis223;'''.replace('LIBRARY223',str(i)+'u')
    s=head+'float town_sun('+site.replace(end,diag)
    (out/f).write_text(s)
    manifest[name]={}
    for flavour in ['S07','S07P','S07S']:
        source=(y/flavour/f).read_bytes()
        pin=hashlib.sha256(source).hexdigest()
        manifest[name][flavour]=pin
        match_lib.append(f'        ({i},"{flavour}") => ("{pin}",include_str!("{flavour}/{f}")),')
(y/'pin223.rs').write_text('''pub fn identify(lib: u8, kind: &str) -> (&'static str, &'static str) {
    match (lib,kind) {
'''+'\n'.join(match_lib)+'''
        _ => ("",""),
    }
}
''')
(y/'libraries223.json').write_text(json.dumps(manifest,indent=2)+'\n')
