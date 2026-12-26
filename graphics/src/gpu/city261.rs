//! Opt-in, upload-only experiment. The source Mesh and vertex numbering
//! remain available to all other consumers, including A and B.
use super::{array, w, FacadeVertex, Mesh, SurveyVertex};

#[path = "city261_core.rs"]
mod remap261;

fn option(name: &str) -> Option<String> {
    if !cfg!(all(target_os = "macos", not(feature = "survey143"))) {
        return None;
    }
    let mode = std::env::var(name).ok()?;
    match mode.as_str() {
        "d04" | "plane" | "near" | "plane_strict" => Some(mode),
        "compact" | "compact_strict" if name == "SKY261_C" => Some(mode),
        _ => None,
    }
}

pub(super) fn local_indices(packed: &[[u32; 6]], ix: &[u32], mode: &str) -> Option<Vec<u32>> {
    remap261::remap(packed, ix, mode)
}

fn indices(m: &Mesh, packed: &[[u32; 6]], mode: &str) -> Option<Vec<u32>> {
    super::cache261::get(m, packed, mode,
        || local_indices(packed, &m.indices, mode),
        |ix| validate(packed, &m.indices, ix))
}

fn validate<const N: usize>(v: &[[u32; N]], old: &[u32], new: &[u32]) -> bool {
    old.len() == new.len()
        && old.iter().zip(new).all(|(&a, &b)| {
            v.get(a as usize)
                .is_some_and(|x| Some(x) == v.get(b as usize))
        })
}

#[cfg(all(test, target_os = "macos"))]
fn trace(mode: &str, kind: &str, m: &Mesh, out: Option<&[u32]>, start: std::time::Instant) {
    if std::env::var("SKY261_C_TRACE").as_deref() != Ok("1") {
        return;
    }
    let changed = out.map_or(0, |x| {
        x.iter().zip(&m.indices).filter(|(a, b)| a != b).count()
    });
    eprintln!(
        "C1 kind={kind} mode={mode} vertices={} corners={} remapped={} active={} cpu_us={}",
        m.vertices.len(),
        m.indices.len(),
        changed,
        out.is_some(),
        start.elapsed().as_micros()
    );
}

pub(super) fn facade(d: &w::Device, m: &Mesh, out: &mut Option<Vec<u32>>) -> Option<w::Buffer> {
    let mode = option("SKY261_C")?;
    #[cfg(all(test, target_os = "macos"))]
    let start = std::time::Instant::now();
    let dense = matches!(mode.as_str(), "compact" | "compact_strict");
    let other =
        |k| std::env::var(k).is_ok_and(|v| !matches!(v.as_str(), "" | "0" | "off" | "base"));
    // An auxiliary draw may still use source vertex IDs. On those pages
    // preserve the full vertex array and use the corresponding R1 index rule.
    let source_lod = other("SKY261_B") && std::env::var("SKY261_B_BASE").as_deref() != Ok("only");
    let external_ids = dense
        && (source_lod
            || other("SKY261_C6_PAGE")
            || other("SKY261_C6_KEY")
            || other("SKY261_C5")
            || other("SKY261_A5")
            || (other("SKY261_A") && m.scenery.iter().any(|t| t.reach.is_finite())));
    let mode = match mode.as_str() {
        "compact" if external_ids => "d04",
        "compact_strict" if external_ids => "plane_strict",
        mode => mode,
    };
    if matches!(mode, "compact" | "compact_strict") {
        let key = |i: u32| {
            bytemuck::cast::<FacadeVertex, [u32; 6]>(FacadeVertex::encode(&m.vertices[i as usize]))
        };
        let n = m.vertices.len();
        let result = if mode == "compact" {
            remap261::compact(n, &m.indices, key)
        } else {
            let mut packed = Vec::new();
            packed.try_reserve_exact(n).ok()?;
            packed.extend((0..u32::try_from(n).ok()?).map(key));
            let original = local_indices(&packed, &m.indices, "plane_strict")
                .filter(|ix| validate(&packed, &m.indices, ix))?;
            drop(packed);
            remap261::renumber(n, original)
        };
        #[cfg(all(test, target_os = "macos"))]
        if std::env::var("SKY261_C_TRACE").as_deref() == Ok("1") {
            eprintln!("C1 kind=facade mode={mode} vertices={n} corners={} retained={} active={} cpu_us={}",
                m.indices.len(),result.as_ref().map_or(n,|x|x.source.len()),result.is_some(),start.elapsed().as_micros());
        }
        let result = result?;
        *out = Some(result.index);
        return Some(super::packed_buffer(
            d,
            "Facade",
            w::BufferUsages::VERTEX,
            &result.source,
            |&i| FacadeVertex::encode(&m.vertices[i as usize]),
        ));
    }
    let mut packed: Vec<[u32; 6]> = Vec::new();
    packed.try_reserve_exact(m.vertices.len()).ok()?;
    packed.extend(
        m.vertices
            .iter()
            .map(|v| bytemuck::cast::<FacadeVertex, [u32; 6]>(FacadeVertex::encode(v))),
    );
    let result = indices(m, &packed, &mode);
    #[cfg(all(test, target_os = "macos"))]
    trace(&mode, "facade", m, result.as_deref(), start);
    *out = Some(result?);
    Some(array(d, "Facade", &packed, w::BufferUsages::VERTEX))
}

// Mixed page 00, independent switch. Reuse only stationary city facade
// vertices. Never redirect water, vessels or vertex IDs shared with them.
fn mixed_indices(m: &Mesh, packed: &[[u32; 7]], mode: &str) -> Option<Vec<u32>> {
    let region = m.casters.start as usize..m.casters.end as usize;
    if region.start % 3 != 0 || region.end % 3 != 0 {
        return None;
    }
    let src = m.indices.get(region.clone())?;
    let first = region.start;
    let mut permitted = Vec::new();
    permitted.try_reserve_exact(m.vertices.len()).ok()?;
    permitted.extend(m.vertices.iter().map(|v| v.part == 3.5));
    for &i in m.indices[..first].iter().chain(&m.indices[region.end..]) {
        *permitted.get_mut(i as usize)? = false;
    }
    let candidate = remap261::masked(packed, src, mode, Some(&permitted))?;
    let mut out = Vec::new();
    out.try_reserve_exact(m.indices.len()).ok()?;
    out.extend_from_slice(&m.indices);
    for (dst, new) in out[region].iter_mut().zip(candidate) {
        if new != *dst && (!permitted[*dst as usize] || !permitted[new as usize]) {
            return None;
        }
        *dst = new;
    }
    validate(packed, &m.indices, &out).then_some(out)
}

pub(super) fn survey(d: &w::Device, m: &Mesh, out: &mut Option<Vec<u32>>) -> Option<w::Buffer> {
    if m.atlas.is_none() || m.scenery.is_empty() || !m.tiles.is_empty() || m.casters.is_empty() {
        return None;
    }
    let mode = option("SKY261_C_SURVEY")?;
    #[cfg(all(test, target_os = "macos"))]
    let start = std::time::Instant::now();
    let mut packed: Vec<[u32; 7]> = Vec::new();
    packed.try_reserve_exact(m.vertices.len()).ok()?;
    packed.extend(
        m.vertices
            .iter()
            .map(|v| bytemuck::cast::<SurveyVertex, [u32; 7]>(SurveyVertex::quantize(v))),
    );
    let result = mixed_indices(m, &packed, &mode);
    #[cfg(all(test, target_os = "macos"))]
    trace(&mode, "survey", m, result.as_deref(), start);
    *out = Some(result?);
    Some(array(d, "World survey", &packed, w::BufferUsages::VERTEX))
}
