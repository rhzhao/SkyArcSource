//! Optional C1 + C4 two-stage path. The C1 stream has source IDs. C4
//! partitions those exact IDs into base-vertex ranges, without welding,
//! reordering any triangle, or exposing packed aliases to a 44-byte Mesh.
use super::{c4io, c4span, city261, Mesh};

fn allowed() -> bool {
    cfg!(all(
        target_os = "macos",
        feature = "dev",
        not(any(feature = "apple-native", feature = "survey143"))
    )) && std::env::var("SKY261_C1_IO").as_deref() == Ok("pack")
        && matches!(
            std::env::var("SKY261_C").as_deref(),
            Ok("compact" | "compact_strict")
        )
        && !["SKY261_C4", "SKY261_C4_IO"].into_iter().any(|k| {
            std::env::var(k).is_ok_and(|v| !matches!(v.as_str(), "" | "0" | "off" | "base"))
        })
}

fn valid(ix: &[u32], pack: &c4span::Packed) -> bool {
    if pack.parts.is_empty() || pack.parts.len() > 128 || pack.indices.len() != ix.len() {
        return false;
    }
    let mut end = 0;
    let mut vertex = 0;
    for part in &pack.parts {
        let stop = part.indices.end as usize;
        if part.indices.start as usize != end
            || stop <= end
            || stop > ix.len()
            || stop % 3 != 0
            || c4span::diagonal(ix, stop)
            || part.base_vertex < 0
            || part.base_vertex as usize != vertex
            || !(1..=65535).contains(&part.vertex_count)
        {
            return false;
        }
        let count = part.vertex_count as usize;
        let Some(source) = pack.source.get(vertex..vertex + count) else {
            return false;
        };
        for (&global, &local) in ix[end..stop].iter().zip(&pack.indices[end..stop]) {
            if source.get(local as usize) != Some(&global) {
                return false;
            }
        }
        vertex += count;
        end = stop;
    }
    end == ix.len() && vertex == pack.source.len()
}

pub(super) fn prepare(m: &Mesh, facade: bool) -> Option<c4io::Plan> {
    if !facade
        || !allowed()
        || !(65_536..=1_000_003).contains(&m.vertices.len())
        || m.indices.len() > 1_500_006
        || !m.tiles.is_empty()
        || m.scenery.is_empty()
        || m.cut != 0
        || m.glass_start != 0
        || crate::world::stream::small_indices(m)
    {
        return None;
    }
    let mut ends = Vec::new();
    ends.try_reserve_exact(m.scenery.len()).ok()?;
    let mut last = 0;
    for t in &m.scenery {
        if t.far.start != last || t.far.end <= last || t.far.end % 3 != 0 {
            return None;
        }
        last = t.far.end;
        ends.push(last);
    }
    if last as usize != m.indices.len() {
        return None;
    }
    let ix = city261::pack_source(m)?;
    let p = c4span::pack(&ix, m.vertices.len(), &ends)?;
    if !valid(&ix, &p) {
        return None;
    }
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C_TRACE").as_deref() == Ok("1") {
        eprintln!(
            "C1 IO mode=pack active=true vertices={} retained={} indices={} parts={} bytes={}",
            m.vertices.len(),
            p.source.len(),
            ix.len(),
            p.parts.len(),
            24 * p.source.len() + (2 * ix.len()).next_multiple_of(4)
        );
    }
    Some(c4io::Plan::Pack(p))
}
