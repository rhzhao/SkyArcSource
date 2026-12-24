"""G-B only. Explicitly install on an isolated 218 clone, never G/GS or GP."""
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


def transform(src: str, mode='on') -> str:
    if mode == 'off':
        return src
    if mode not in ('on', 'split') or hashlib.sha256(src.encode()).hexdigest() not in SOURCES:
        raise ValueError('G2 expects on/split with a pristine frozen 218 A1 hardware source')
    start = src.index('__attribute__((noinline)) metal::float2 reflectedHit(')
    end = src.index('CityHit city_ray(', start)
    f = src[start:end]
    f = _once(f, 'nativeScene\n) {    // A closest', '''nativeScene,
    device type_15 const& gbSurface, uint gbBytes, thread metal::uint4& gbAudit
) {    // A closest''')
    f = _once(f, '    auto hit = opaque.intersect(r, nativeScene);', '''    gbAudit = metal::uint4(0xffffffffu, 0u, 0xffffffffu, 0u);
    auto hit = opaque.intersect(r, nativeScene);''')
    f = _once(f, '    metal::float2 _e39 = reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene);',
              '''    metal::uint4 gbAudit;
    metal::float2 _e39 = reflectedHit(p_17, ray_3, limit_2, 0.11, nativeScene,
                                      surfaceColors, _buffer_sizes.size15, gbAudit);''')
    if mode == 'on':
        f = _read('gb219.metal') + '\n' + f
        f = _once(f, '    intersection_params params;', '''    gbAudit.x = hit.primitive_id;
    gbAudit.y = as_type<uint>(hit.distance);
    gbAudit.w = gb219Proposal(gbSurface, gbBytes, hit.primitive_id, hit.distance,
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
    return src[:start] + f + src[end:]


def trace_source(src: str) -> str:
    if hashlib.sha256(src.encode()).hexdigest() != TRACE:
        raise ValueError('G2 expects the frozen 218 trace.rs')
    s = _once(src, 'use super::ray::Rays;', '''#[path = "gb219.rs"]
mod gb219;

use super::ray::Rays;''')
    s = _once(s, '''            block_count,
            self.rays.triangles(),
            self.vehicle(quad, arc49).rays.triangles() + 18,
        ]
        .map(|n| n as u32 * 16)''', '''            block_count as u32 * 16,
            self.surfaces.length() as u32,
            (self.vehicle(quad, arc49).rays.triangles() + 18) as u32 * 16,
        ]''')
    s = _once(s, '''                .map(|v| std::mem::take(&mut v.points)),
        )?;
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(d, total, self.classes.map(|v| v.surfaces))?;''',
              '''                .map(|v| std::mem::take(&mut v.points)),
            &[],
        )?;
        // SAFETY: concatenate filled exactly 3*total packed float3s in
        // fresh shared storage. The CPU borrow ends before the first GPU
        // submission. Use this exact soup, never a separate scene lookup.
        let marks = if points.length() == (total * 36) as u64 {
            let soup = unsafe {
                std::slice::from_raw_parts(points.contents().cast::<[f32; 3]>(), total * 3)
            };
            gb219::build(soup, total)
        } else {
            None
        };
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
            None => (shared(d, bytes as u64)?, false),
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


def apply(root: pathlib.Path):
    work = (BASE / 'work').resolve(strict=True)
    root = root.resolve(strict=True)
    if root == work or not root.is_relative_to(work) or work != BASE / 'work':
        raise ValueError('G2 may only be applied to a clone below D/work')
    apple = root / 'graphics/src/apple'
    trace = apple / 'trace.rs'
    helper = apple / 'gb219.rs'
    if trace.resolve(strict=True) != trace or trace.stat().st_nlink != 1:
        raise ValueError('G2 rejects linked sources')
    updated = trace_source(trace.read_text(encoding='utf-8'))
    core = _read('gb219.rs')
    with helper.open('x', encoding='utf-8') as out:
        out.write(core)
    trace.write_text(updated, encoding='utf-8')


def replay_source(src: str, mode='on') -> str:
    """Separate diagnostic program. off replays the untouched 218 query."""
    if mode not in ('on', 'off') or hashlib.sha256(src.encode()).hexdigest() not in SOURCES:
        raise ValueError('G2 replay expects on/off with a pristine A1 hardware source')
    probed = transform(src, mode)
    anchor = '// G-B: proposal only.' if mode == 'on' else '__attribute__((noinline)) metal::float2 reflectedHit('
    hit = probed[probed.index(anchor):probed.index('metal::float4 material(')]
    kernel = _read('replay.metal')
    if mode == 'off':
        kernel = _once(kernel, '    metal::uint4 audit;\n    metal::float2 winner',
                       '    metal::uint4 audit = metal::uint4(0u);\n    metal::float2 winner')
        kernel = _once(kernel, 'nativeScene, surfaceColors, sizes.size15, audit);', 'nativeScene);')
    return ('#include <metal_raytracing>\n#include <metal_stdlib>\nusing metal::uint;\n'
            + 'typedef metal::float4 type_15[1];\n' + hit + kernel)
