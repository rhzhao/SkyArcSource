//! Arc07 Mac Dev. Only the batched main-view DAG receives private k32 vertices.
//! The per-face source relation is derived from the pinned SKYLOD04 collapses.
use super::{loader, Data};
use std::{borrow::Cow, sync::OnceLock};

include!("glass_rows.rs");
const TABLE: &[u8] = include_bytes!("glass.bin");
const STRIDE: usize = 24;
const _: () = assert!(super::FACADE_STRIDE == STRIDE as u64);
const OLD: &str = "s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0.";
const NEW: &str = "((s.paint.w>=53.9 && s.paint.w<60.1) || (s.paint.w==32. && min(s.n.x,s.n.z)< -1.004)) && dot(n,s.local)>0.";

fn active() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        cfg!(all(
            feature = "dev",
            target_os = "macos",
            not(any(feature = "survey143", feature = "apple-native"))
        ))
            && super::super::SCENE.matches(OLD).count() == 1
    })
}

// Only a protected private vertex can encode -128 in x or z. The original
// normal encoding multiplies a unit vector by 127 and cannot emit this tag.
// The dominant component carries the tag, so normalize(raw) still recovers
// the authored axis. The ordinary two-sided flip is then evaluated per fragment.
pub(in super::super) fn shader(scene: Cow<'static, str>) -> Cow<'static, str> {
    if !active() {
        return scene;
    }
    // The installer validates both the source and its D7 transformation.
    // city_bounds must receive its unmodified, audited shader first.
    assert_eq!(scene.matches(OLD).count(), 1, "B2 glass orientation contract changed");
    scene.replacen(OLD, NEW, 1).into()
}

fn entries(page: usize) -> Result<&'static [u8], String> {
    if loader::MANIFEST != HOST_REV || !(1..=PAGES.len()).contains(&page) {
        return Err("glass mapping generation mismatch".into());
    }
    let (count, crc) = PAGES[page - 1];
    let start = PAGES[..page - 1].iter().map(|q| q.0).sum::<usize>() * 8;
    let len = PAGES.iter().map(|q| q.0).sum::<usize>() * 8;
    if len != TABLE.len() {
        return Err("incomplete glass mapping".into());
    }
    let row = &TABLE[start..start + 8 * count];
    let mut check = flate2::Crc::new();
    check.update(row);
    if check.sum() != crc {
        return Err("glass mapping changed".into());
    }
    Ok(row)
}

fn triple(d: &Data, tri: u32, leaf: bool, limit: usize) -> Option<[[u8; STRIDE]; 3]> {
    let j = d
        .clusters
        .partition_point(|c| c.first <= tri)
        .checked_sub(1)?;
    let c = &d.clusters[j];
    if (c.error == 0.) != leaf || tri - c.first >= c.count {
        return None;
    }
    let mut out = [[0; STRIDE]; 3];
    let first = tri as usize * 3;
    for (v, &id) in out.iter_mut().zip(d.indices.get(first..first + 3)?) {
        let offset = id as usize * STRIDE;
        if offset >= limit {
            return None;
        }
        v.copy_from_slice(d.vertices.get(offset..offset + STRIDE)?);
        if v[12..16] != [0, 0, 0, 32] {
            return None;
        }
    }
    Some(out)
}

fn normal(tri: [[u8; STRIDE]; 3]) -> Option<[i8; 3]> {
    let [a, b, c] = tri.map(|v| {
        let f = |i| f64::from(f32::from_le_bytes(v[i..i + 4].try_into().unwrap()));
        [f(0), f(4), f(8)]
    });
    let [x, y, z] = [0, 1, 2].map(|i| b[i] - a[i]);
    let [u, v, w] = [0, 1, 2].map(|i| c[i] - a[i]);
    let (nx, ny, nz) = (y * w - z * v, z * u - x * w, x * v - y * u);
    if ny != 0. || !nx.is_finite() || !nz.is_finite() || nx * nx + nz * nz < 4e-6 {
        return None;
    }
    let ratio = |v: f64| (-128. * v).round().clamp(-128., 127.) as i8;
    Some(if nx.abs() >= nz.abs() {
        [-128, 0, ratio(nz / nx)]
    } else {
        [ratio(nx / nz), 0, -128]
    })
}

fn patch(d: &mut Data, row: &[u8], max: u64) -> Result<usize, String> {
    let limit = d.vertices.len();
    let add = row.len() / 8 * 3 * STRIDE;
    if limit % STRIDE != 0
        || row.len() % 8 != 0
        || limit
            .checked_add(add)
            .is_none_or(|n| n as u64 > max || n / STRIDE > u32::MAX as usize)
    {
        return Err("glass geometry exceeds existing page limits".into());
    }
    d.vertices
        .try_reserve_exact(add)
        .map_err(|e| e.to_string())?;
    let mut prev = None;
    for pair in row.chunks_exact(8) {
        let target = u32::from_le_bytes(pair[..4].try_into().unwrap());
        let source = u32::from_le_bytes(pair[4..].try_into().unwrap());
        if prev.is_some_and(|v| target <= v) || target <= source {
            return Err("invalid glass correspondence order".into());
        }
        prev = Some(target);
        // Unresolved glass is left exactly as authored by the old simplifier.
        let Some([x, y, z]) = triple(d, source, true, limit).and_then(normal) else {
            continue;
        };
        let Some(tri) = triple(d, target, false, limit) else {
            continue;
        };
        for (k, mut vertex) in tri.into_iter().enumerate() {
            vertex[12..15].copy_from_slice(&[x as u8, y as u8, z as u8]);
            d.indices[target as usize * 3 + k] = (d.vertices.len() / STRIDE) as u32;
            d.vertices.extend_from_slice(&vertex);
        }
    }
    Ok((d.vertices.len() - limit) / (3 * STRIDE))
}

pub(super) fn remap(page: usize, d: &mut Data, max: u64) -> Result<(), String> {
    if active() {
        let _ = patch(d, entries(page)?, max)?;
    }
    Ok(())
}
