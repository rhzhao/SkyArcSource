//! Draw-only immutable district pages. The base, live scene and ray inputs
//! retain their original numbering and contents.
use super::Mesh;
use crate::world::kovik::{c4_late, c4options, c4window::Window};
#[path = "local261.rs"]
mod local;
const QUAD: u32 = 1 << 31;
const OFFSET: u32 = (1 << 21) - 1;
const DETAIL: [f32; 4] = [3.5, 3.51, 3.52, 3.53];

// An installed B archive authenticates the original raw page, even for
// base-only loading. In that case, run the same Window on the verified
// draw page after Scene::add. Mesh::cluster preserves source vertex order.
// Recover the pre-cluster detail from each bin's exact visibility range.
fn label(rows: &mut [[u32; 11]], ix: &[u32], bins: &[crate::world::Tile]) -> bool {
    if !local::plan(rows, ix) {
        return false;
    }
    let mut k = 0;
    for t in bins {
        if t.far.start as usize != k || t.far.end as usize > ix.len() || t.far.end <= t.far.start {
            return false;
        }
        let Some(detail) = [f32::INFINITY, 2500., 5000., 10000.]
            .iter()
            .position(|&v| v == t.reach)
        else {
            return false;
        };
        while k < t.far.end as usize {
            let tag = &mut rows[ix[k] as usize][10];
            if *tag & !QUAD != k as u32 {
                return false;
            }
            *tag |= (detail as u32) << 21;
            k += if *tag & QUAD == 0 { 3 } else { 6 };
        }
        if k != t.far.end as usize {
            return false;
        }
    }
    k == ix.len()
}
pub(crate) fn replay<const LEVEL: u8>(m: &mut Mesh) -> Option<usize> {
    let (v, ix) = (&mut m.vertices, &mut m.indices);
    if v.is_empty()
        || v.len() > 1_000_003
        || ix.is_empty()
        || ix.len() > 1_500_006
        || ix.len() % 3 != 0
        || !m.tiles.is_empty()
        || m.scenery.is_empty()
        || v.iter()
            .any(|v| v.part != 3.5 || !(0.0..=127.0).contains(&v.paint[3]))
    {
        return None;
    }
    if !label(bytemuck::cast_slice_mut(v), ix, &m.scenery) {
        for row in v {
            row.part = 3.5;
        }
        return None;
    }
    let mut win = Window::new();
    let (mut read, mut first) = (0, 0);
    while read < v.len() {
        let tag = v[read].part.to_bits();
        let n = if tag & QUAD == 0 { 3 } else { 4 };
        let k = (tag & OFFSET) as usize;
        let detail = DETAIL[((tag >> 21) & 3) as usize];
        if first != read {
            v.copy_within(read..read + n, first);
        }
        for row in &mut v[first..first + n] {
            row.part = detail;
        }
        let ([a, b, c, d], out) = win.resolve::<LEVEL>(v, first, n);
        ix[k..k + 3].copy_from_slice(&[a, b, c]);
        if n == 4 {
            ix[k + 3..k + 6].copy_from_slice(&[a, c, d]);
        }
        first = out;
        read += n;
    }
    for row in &mut v[..first] {
        row.part = 3.5;
    }
    Some(first)
}
pub(super) fn page(mut m: Mesh) -> Mesh {
    let Some(mode) = c4options::mode() else {
        return m;
    };
    #[cfg(all(test, target_os = "macos"))]
    let (before, start) = (m.vertices.len(), std::time::Instant::now());
    let count = match mode {
        "auto" | "local" | "corner" => local::compact(
            bytemuck::cast_slice_mut(&mut m.vertices),
            &mut m.indices,
            mode,
        ),
        _ if !c4_late() => return m,
        "decode" => replay::<1>(&mut m),
        "decode_corner" => replay::<2>(&mut m),
        "decode_local" => replay::<3>(&mut m),
        "decode_tile" => replay::<4>(&mut m),
        "decode_plane" => replay::<5>(&mut m),
        _ => return m,
    };
    if let Some(n) = count {
        m.vertices.truncate(n);
    }
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C4_TRACE").as_deref() == Ok("1") {
        eprintln!(
            "C4 upload mode={mode} active={} vertices={before} kept={} corners={} cpu_us={}",
            count.is_some(),
            m.vertices.len(),
            m.indices.len(),
            start.elapsed().as_micros()
        );
    }
    m
}
