"""R2 G2 standalone research clone. Explicitly install on an isolated 218 clone, never G/GS or GP."""
import hashlib
import pathlib

BASE = pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
TRACE = 'b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960'
SOURCES = {
    'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
    '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
}


def _read(name):
    return pathlib.Path(__file__).with_name(name).read_text(encoding='utf-8')


def _once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f'G2 anchor mismatch: {old[:70]!r}')
    return s.replace(old, new)


PASS = {
    '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
}


def transform(src: str, mode='on') -> str:
    """All seven rendering libraries stay byte-identical, including on."""
    if mode not in ('off', 'split', 'on') or hashlib.sha256(src.encode()).hexdigest() not in SOURCES | PASS:
        raise ValueError('expected pristine A1 input and off/split/on')
    return src


def replay_source(src: str, mode='on') -> str:
    """Isolated compute program. No change to the production reflectedHit ABI."""
    if mode not in ('on', 'off') or hashlib.sha256(src.encode()).hexdigest() not in SOURCES:
        raise ValueError('expected frozen 218 RT source for replay')
    f = src[src.index('__attribute__((noinline)) metal::float2 reflectedHit('):
            src.index('metal::float4 material(')]
    args = 'r.originBound.xyz, r.directionBias.xyz, r.originBound.w, r.directionBias.w, nativeScene'
    call = 'reflectedHit(' + args + ')'
    if mode == 'on':
        f = _once(f, 'metal::float2 reflectedHit(', 'metal::float2 gb219ReflectedHit(')
        f = _once(f, 'nativeScene\n) {    // A closest', '''nativeScene,
    device type_15 const& gbSurface, metal::uint4 gbSizes, thread metal::uint4& gbAudit
) {    // A closest''')
        f = _once(f, '    auto hit = opaque.intersect(r, nativeScene);', '''    gbAudit = metal::uint4(0xffffffffu, 0u, 0xffffffffu, 0u);
    auto hit = opaque.intersect(r, nativeScene);''')
        f = _read('gb219.metal') + '\n' + f
        call = 'gb219ReflectedHit(' + args + ', surfaceColors, sizes, audit)'
        f = _once(f, '    intersection_params params;', '''    gbAudit.x = hit.primitive_id;
    gbAudit.y = as_type<uint>(hit.distance);
    gbAudit.w = gb219Proposal(gbSurface, gbSizes, hit.primitive_id, hit.distance,
                               hit.triangle_barycentric_coord, r.origin, r.direction,
                               r.min_distance, r.max_distance);
    intersection_params params;''')
        f = _once(f, '        uint candidate = query.get_candidate_primitive_id();',
                  '''        uint candidate = query.get_candidate_primitive_id();
        if (candidate != hit.primitive_id) gbAudit.z = metal::min(gbAudit.z, candidate);''')
        f = _once(f, '    return metal::float2(closest, float(index));',
                  '''    if (index != gbAudit.x) gbAudit.w |= 8u;
    if (as_type<uint>(closest) != gbAudit.y) gbAudit.w |= 16u;
    return metal::float2(closest, float(index));''')
    kernel = _once(_read('replay.metal'), '// QUERY', 'metal::float2 winner = ' + call + ';')
    return ('#include <metal_raytracing>\n#include <metal_stdlib>\nusing metal::uint;\n'
            + 'typedef metal::float4 type_15[1];\n' + f + kernel)


REPLAY_METHOD = '''
    // Caller retains this Trace (including slots 2/3) until completion.
    pub(super) fn g2_replay_sizes(&self, count: u32) -> Option<[u32; 4]> {
        if self.g2_generation == 0 || count == 0 {
            return None;
        }
        Some([
            self.rays.triangles() as u32,
            self.surfaces.length() as u32,
            self.g2_generation,
            count,
        ])
    }
'''

SVE_METHOD = '''
    fn g2_bytes(&self) -> u32 {
        let n = self.rays.triangles();
        let original = n as u32 * 16;
        let bytes = self.surfaces.length() as usize;
        if self.g2_generation == 0 || bytes != 16 * (n + n.div_ceil(131072)) + 40 {
            return original;
        }
        // SAFETY: header is aligned and within the checked Shared allocation.
        // This Trace's material buffer is read-only after finish_fleet.
        let header = unsafe {
            std::slice::from_raw_parts(
                self.surfaces.contents().cast::<u8>().add(bytes - 40).cast::<u32>(),
                8,
            )
        };
        g2::verified_size(bytes, header, n, self.g2_generation).unwrap_or(original)
    }
'''


def trace_source(src: str, experiment='off') -> str:
    if hashlib.sha256(src.encode()).hexdigest() != TRACE or experiment not in ('off', 'replay', 'sve'):
        raise ValueError('expected exact 218 trace.rs and one G2 mode')
    if experiment == 'off':
        return src
    replay = experiment == 'replay'
    core = 'gb219.rs' if replay else 'sve219.rs'
    s = _once(src, 'use super::ray::Rays;', f'''#[path = "{core}"]
mod g2;
#[path = "g2_generation.rs"]
mod g2_generation;

use super::ray::Rays;''')
    s = _once(s, 'pub(super) struct Trace {', 'pub(super) struct Trace {\n    g2_generation: u32,')
    s = _once(s, '        Ok(Trace {', '        Ok(Trace {\n            g2_generation,')
    s = _once(s, 'impl Trace {', 'impl Trace {' + (REPLAY_METHOD if replay else SVE_METHOD))
    if not replay:
        s = _once(s, '''            block_count,
            self.rays.triangles(),
            self.vehicle(quad, arc49).rays.triangles() + 18,
        ]
        .map(|n| n as u32 * 16)''', '''            block_count as u32 * 16,
            self.g2_bytes(),
            (self.vehicle(quad, arc49).rays.triangles() + 18) as u32 * 16,
        ]''')
    marks = '''            // SAFETY: concatenate initialized exactly 3 * total packed
            // float3s before the first GPU read of this Shared allocation.
            let soup = unsafe {
                std::slice::from_raw_parts(points.contents().cast::<[f32; 3]>(), total * 3)
            };
            g2::build(soup, total, g2_generation)''' if replay else '''            g2::build(
                self.classes.iter().flat_map(|v| v.surfaces.iter()),
                total,
                g2_generation,
            )'''
    s = _once(s, '''                .map(|v| std::mem::take(&mut v.points)),
        )?;
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(d, total, self.classes.map(|v| v.surfaces))?;''',
              '''                .map(|v| std::mem::take(&mut v.points)),
            &[],
        )?;
        let g2_generation = g2_generation::next("''' + experiment + '''");
        let marks = if g2_generation != 0 && points.length() == (total * 36) as u64 {
''' + marks + '''
        } else {
            None
        };
        if g2_generation != 0 && marks.is_none() {
            eprintln!("G2 fallback: no proof for generation {g2_generation}");
        }
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(
            d,
            total,
            self.classes.map(|v| v.surfaces),
            marks.as_deref().unwrap_or_default(),
        )?;
        drop(marks);''')
    s = _once(s, '    chunks: [Vec<T>; CLASSES],', '''    chunks: [Vec<T>; CLASSES],
    tail: &[u32],''')
    s = _once(s, '    let out = shared(d, bytes as u64)?;', '''    let extra: &[u8] = bytemuck::cast_slice(tail);
    let (out, append) = if extra.is_empty() {
        (shared(d, bytes as u64)?, false)
    } else {
        match bytes
            .checked_add(extra.len())
            .and_then(|n| shared(d, n as u64).ok())
        {
            Some(buffer) => (buffer, true),
            None => {
                eprintln!("G2 fallback: optional surface extension unavailable");
                (shared(d, bytes as u64)?, false)
            }
        }
    };''')
    s = _once(s, '    assert_eq!(offset, bytes);', '''    assert_eq!(offset, bytes);
    if append {
        // SAFETY: append is set only for the checked extended allocation.
        // No existing material byte is overwritten or moved.
        unsafe {
            std::ptr::copy_nonoverlapping(
                extra.as_ptr(),
                out.contents().cast::<u8>().add(bytes),
                extra.len(),
            );
        }
    }''')
    return s


def apply(root: pathlib.Path, experiment='off'):
    """Opt-in only. Cannot install on public app or on top of a prior version."""
    root = pathlib.Path(root).resolve(strict=True)
    work = BASE / 'work'
    if work.resolve(strict=True) != work or work not in root.parents:
        raise ValueError('not a clone below D/work')
    if experiment == 'off':
        return
    if root == work / 'app' or work / 'app' in root.parents:
        raise ValueError('public app excluded')
    apple = root / 'graphics/src/apple'
    trace = apple / 'trace.rs'
    if trace.resolve(strict=True) != trace or trace.stat().st_nlink != 1:
        raise ValueError('G2 rejects linked sources')
    result = trace_source(trace.read_bytes().decode(), experiment)
    core = 'gb219.rs' if experiment == 'replay' else 'sve219.rs'
    extras = {apple / core: _read(core), apple / 'g2_generation.rs': _read('generation.rs')}
    if any(p.exists() or p.is_symlink() for p in extras):
        raise FileExistsError('prior G2 module present')
    for dest, text in extras.items():
        with dest.open('x', encoding='utf-8') as out:
            out.write(text)
    trace.write_text(result, encoding='utf-8')
