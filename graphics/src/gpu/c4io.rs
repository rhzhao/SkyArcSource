//! Optional single-upload facade path. Uses C5's shared draw helpers only.
//! The CPU Mesh remains untouched for all consumers up to publication.
use super::{c4span, c5_local_index::IndexPartition, w, Mesh};

pub(super) enum Plan {
    Span(Vec<IndexPartition>),
    Pack(c4span::Packed),
}

#[cfg(all(
    target_os = "macos",
    feature = "dev",
    not(any(feature = "apple-native", feature = "survey143"))
))]
fn mode() -> Option<&'static str> {
    let value = std::env::var("SKY261_C4_IO").ok()?;
    use crate::world::kovik::c4options;
    // Includes A6R + numeric revisions, B6 and C6_B6. Share one policy
    // with decode and compact so a foreign stream cannot regain an IO plan.
    c4options::mode()?;
    // A=full uses the ordinary index stream. External selectors, including
    // older A1 aliases and unknown HOUSE layouts, can require base_vertex=0.
    if (c4options::requested("SKY261_A") && std::env::var("SKY261_A").as_deref() != Ok("full"))
        || [
            "SKY261_A1",
            "SKY261_A2",
            "SKY261_A5",
            "SKY261_A6",
            "SKY261_HOUSE",
            "SKY261_D2",
            "SKY261_D2_PACK",
            "SKY261_C1_IO",
            "SKY261_C5",
        ]
        .into_iter()
        .any(c4options::requested)
    {
        return None;
    }
    match value.as_str() {
        "pack" => Some("pack"),
        "span" => Some("span"),
        _ => None,
    }
}
#[cfg(not(all(
    target_os = "macos",
    feature = "dev",
    not(any(feature = "apple-native", feature = "survey143"))
)))]
fn mode() -> Option<&'static str> {
    None
}

pub(super) fn prepare(m: &Mesh, facade: bool) -> Option<Plan> {
    if !facade
        || m.vertices.len() < 65_536
        || m.vertices.len() > 1_000_003
        || m.indices.len() > 1_500_006
        || !m.tiles.is_empty()
        || m.scenery.is_empty()
        || m.cut != 0
        || m.glass_start != 0
    {
        return None;
    }
    let policy = mode()?;
    if crate::world::stream::small_indices(m) {
        return None;
    }
    let mut ends = Vec::new();
    ends.try_reserve_exact(m.scenery.len()).ok()?;
    let mut prev = 0;
    for t in &m.scenery {
        if t.far.start != prev || t.far.end <= prev || t.far.end % 3 != 0 {
            return None;
        }
        prev = t.far.end;
        ends.push(prev);
    }
    if prev as usize != m.indices.len() {
        return None;
    }
    let result = if policy == "pack" {
        c4span::pack(&m.indices, m.vertices.len(), &ends)
            .filter(|p| !p.parts.is_empty() && p.parts.len() <= c4span::MAX_PARTS)
            .map(Plan::Pack)
    } else {
        c4span::plan(&m.indices, m.vertices.len(), c4span::MAX_PARTS).map(Plan::Span)
    };
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C4_TRACE").as_deref() == Ok("1") {
        let (parts, vertices) = match &result {
            Some(Plan::Pack(p)) => (p.parts.len(), p.source.len()),
            Some(Plan::Span(p)) => (p.len(), m.vertices.len()),
            None => (0, m.vertices.len()),
        };
        eprintln!(
            "C4 IO mode={policy} active={} vertices={vertices} indices={} parts={parts}",
            result.is_some(),
            m.indices.len()
        );
    }
    result
}
impl Plan {
    pub(super) fn source(&self) -> Option<&[u32]> {
        match self {
            Self::Pack(p) => Some(&p.source),
            Self::Span(_) => None,
        }
    }
    pub(super) fn indices(&self, d: &w::Device, ix: &[u32]) -> w::Buffer {
        let bytes = ix.len() * std::mem::size_of::<u16>();
        let buffer = d.create_buffer(&w::BufferDescriptor {
            size: (bytes as u64).next_multiple_of(w::COPY_BUFFER_ALIGNMENT),
            label: Some("Facade local u16 (C4)"),
            usage: w::BufferUsages::INDEX,
            mapped_at_creation: true,
        });
        {
            let mut mapped = buffer.slice(..).get_mapped_range_mut();
            let (payload, padding) = mapped.split_at_mut(bytes);
            let out = bytemuck::cast_slice_mut::<u8, u16>(payload);
            match self {
                Self::Pack(p) => out.copy_from_slice(&p.indices),
                Self::Span(parts) => c4span::encode(ix, parts, out),
            }
            padding.fill(0);
        }
        buffer.unmap();
        buffer
    }
    pub(super) fn into_parts(self) -> Box<[IndexPartition]> {
        match self {
            Self::Pack(p) => p.parts,
            Self::Span(p) => p,
        }
        .into_boxed_slice()
    }
}
