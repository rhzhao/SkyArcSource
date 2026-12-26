//! Opt-in, upload-only experiment. The source Mesh and vertex numbering
//! remain available to all other consumers, including A and B.
use super::{array, w, FacadeVertex, Mesh, SurveyVertex};

#[path = "city261_core.rs"]
mod remap261;

// Keep in sync between the upload and decoder modules. The installer
// verifies both definitions before wiring the optional decoder.
pub(super) fn requested(name: &str) -> bool {
    match std::env::var(name) {
        Ok(v) => !matches!(
            v.trim().to_ascii_lowercase().as_str(),
            "" | "0" | "off" | "base" | "false" | "none"
        ),
        Err(std::env::VarError::NotPresent) => false,
        Err(std::env::VarError::NotUnicode(_)) => true,
    }
}

// A6R, A6R2..9 and future numeric revisions own their own draw streams.
// Match selector names only. Trace, log and resource variables are metadata.
// Check the active process each time a C1 operation was requested, never
// before parsing the opt-in or via a stale cross-scene decision cache.
fn foreign_owner() -> bool {
    requested("SKY261_C6_B6")
        || requested("SKY261_B6")
        || std::env::vars_os().any(|(key, value)| {
            let Some(suffix) = key.to_str().and_then(|key| key.strip_prefix("SKY261_A6R")) else {
                return false;
            };
            suffix.bytes().all(|b| b.is_ascii_digit())
                && value.to_str().is_none_or(|v| !matches!(
                    v.trim().to_ascii_lowercase().as_str(),
                    "" | "0" | "off" | "base" | "false" | "none"
                ))
        })
}

fn external_ids() -> bool {
    let b = std::env::var("SKY261_B").is_ok_and(|value| {
        let n = match value.as_bytes().first() {
            Some(b'g' | b'c') => &value[1..],
            Some(b'1') if value == "1" => &value,
            _ => return false,
        };
        n.parse::<f32>()
            .is_ok_and(|t| t == 0. || (0.001..=10_000.).contains(&t))
    });
    foreign_owner()
        || (b && (std::env::var("SKY261_B_BASE").as_deref() != Ok("only")
            || !matches!(
                std::env::var("SKY261_B_BATCH").as_deref(),
                Ok("" | "0" | "1") | Err(std::env::VarError::NotPresent)
            )))
        || [
            "SKY261_C6_PAGE",
            "SKY261_C6_KEY",
            "SKY261_C6",
            "SKY261_C5",
            "SKY261_A1",
            "SKY261_A2",
            "SKY261_A5",
            "SKY261_A6",
            // Current HOUSE only reads page 00, but the selector alone
            // does not identify the uploader revision in mixed trees.
            "SKY261_HOUSE",
            "SKY261_D2",
            "SKY261_D2_PACK",
        ]
        .into_iter()
        .any(requested)
        || (requested("SKY261_A") && std::env::var("SKY261_A").as_deref() != Ok("full"))
}

// An index stream and the vertex table uploaded with it form a single result.
// This tag records what the uploader actually published, including a fallback
// from compact to d04. It never depends on a later environment read.
#[derive(Debug)]
pub(super) enum Draw {
    Source(Vec<u32>),
    Dense(Vec<u32>),
}
impl Draw {
    pub(super) fn into_indices(self) -> Vec<u32> {
        match self {
            Self::Source(v) | Self::Dense(v) => v,
        }
    }
}
impl std::ops::Deref for Draw {
    type Target = [u32];
    fn deref(&self) -> &Self::Target {
        match self {
            Self::Source(v) | Self::Dense(v) => v,
        }
    }
}
pub(super) trait DrawDomain {
    fn is_dense(&self) -> bool;
}
impl DrawDomain for Option<Draw> {
    fn is_dense(&self) -> bool {
        matches!(self, Some(Draw::Dense(_)))
    }
}

fn dense_mode() -> Option<String> {
    option("SKY261_C")
        .filter(|value| matches!(value.as_str(), "compact" | "compact_strict") && !external_ids())
}

// The original source may need wide indices even when the new dense
// stream no longer does. 0xffff must never be emitted as a Metal index.
pub(super) fn narrow(facade: bool, draw: Option<&[u32]>) -> bool {
    facade && draw.is_some_and(|ix| !ix.is_empty() && ix.iter().all(|&id| id < u16::MAX as u32))
}

fn option(name: &str) -> Option<String> {
    if !cfg!(all(
        target_os = "macos",
        feature = "dev",
        not(any(feature = "apple-native", feature = "survey143"))
    )) {
        return None;
    }
    let mode = std::env::var(name).ok()?;
    // Reject unsupported values before checking for a foreign page owner.
    // A single snapshot controls both the source and dense paths.
    match mode.as_str() {
        "d04" | "plane" | "near" | "plane_strict" => (),
        "compact" | "compact_strict" if name == "SKY261_C" => (),
        _ => return None,
    }
    if foreign_owner() {
        #[cfg(all(test, target_os = "macos"))]
        if std::env::var("SKY261_C_TRACE").as_deref() == Ok("1") {
            eprintln!("C1 {name}={mode} inactive: foreign page owner");
        }
        return None;
    }
    Some(mode)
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

pub(super) fn facade(d: &w::Device, m: &Mesh, out: &mut Option<Draw>) -> Option<w::Buffer> {
    *out = None;
    let mode = option("SKY261_C")?;
    let dense = matches!(mode.as_str(), "compact" | "compact_strict");
    // Preserve the complete source array for other draws with their own indices.
    let external_ids = dense && external_ids();
    let mode = match mode.as_str() {
        "compact" if external_ids => "d04",
        "compact_strict" if external_ids => "plane_strict",
        mode => mode,
    };
    if matches!(mode, "compact" | "compact_strict") {
        #[cfg(all(test, target_os = "macos"))]
        let start = std::time::Instant::now();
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
        *out = Some(Draw::Dense(result.index));
        return Some(super::packed_buffer(
            d,
            "Facade",
            w::BufferUsages::VERTEX,
            &result.source,
            |&i| FacadeVertex::encode(&m.vertices[i as usize]),
        ));
    }
    let plan = facade_source(m, mode, false)?;
    Some(plan.upload_shared(d, out))
}

// A SourcePlan owns one encoding of the original numbering domain. Only this
// module can create it. A Draw::Dense is deliberately not representable.
pub(super) struct SourcePlan {
    rows: Rows,
    indices: Vec<u32>,
}

enum Rows {
    Facade(Vec<[u32; 6]>),
    Survey(Vec<[u32; 7]>),
}

impl SourcePlan {
    #[inline]
    pub(super) fn indices(&self) -> &[u32] {
        &self.indices
    }

    // Only prepare_source_or_raw can return the empty marker. The accepted
    // input page and every successful remap are nonempty by construction.
    #[inline]
    pub(super) fn has_remap(&self) -> bool {
        !self.indices.is_empty()
    }

    // On a declined C5 plan, reuse this page's original rows and the matching
    // C1 stream. Do not read the switches, remap or encode a second time.
    pub(super) fn upload(self, d: &w::Device, out: &mut Option<Draw>) -> w::Buffer {
        if self.has_remap() {
            self.upload_shared(d, out)
        } else {
            *out = None;
            Self::upload_rows(d, self.rows)
        }
    }

    #[inline]
    fn upload_shared(self, d: &w::Device, out: &mut Option<Draw>) -> w::Buffer {
        let v = Self::upload_rows(d, self.rows);
        *out = Some(Draw::Source(self.indices));
        v
    }

    fn upload_rows(d: &w::Device, rows: Rows) -> w::Buffer {
        match rows {
            Rows::Facade(packed) => array(d, "Facade", &packed, w::BufferUsages::VERTEX),
            Rows::Survey(packed) => array(d, "World survey", &packed, w::BufferUsages::VERTEX),
        }
    }

    // A verified C5 plan addresses the original rows of this same page.
    pub(super) fn vertices(&self, d: &w::Device, source: &[u32]) -> w::Buffer {
        match &self.rows {
            Rows::Facade(packed) => super::packed_buffer(
                d,
                "Facade (C5)",
                w::BufferUsages::VERTEX,
                source,
                |&id| packed[id as usize],
            ),
            Rows::Survey(packed) => super::packed_buffer(
                d,
                "World survey (C5)",
                w::BufferUsages::VERTEX,
                source,
                |&id| packed[id as usize],
            ),
        }
    }
}

#[allow(dead_code)]
pub(super) fn prepare_source(m: &Mesh, facade: bool) -> Option<SourcePlan> {
    prepare_source_impl(m, facade, false)
}

// For C5 only. An unsuccessful remap after encoding may keep the original
// rows so the ordinary upload can use them directly and retain m.indices.
#[allow(dead_code)]
pub(super) fn prepare_source_or_raw(m: &Mesh, facade: bool) -> Option<SourcePlan> {
    prepare_source_impl(m, facade, true)
}

fn prepare_source_impl(m: &Mesh, facade: bool, keep_raw: bool) -> Option<SourcePlan> {
    if !facade {
        return survey_source(m, keep_raw);
    }
    let mode = option("SKY261_C")?;
    if !matches!(mode.as_str(), "d04" | "near" | "plane" | "plane_strict") {
        return None;
    }
    facade_source(m, &mode, keep_raw)
}

// In the normal case this is the same Option check as result?. Only an
// actual failure can visit the guarded slow path. No identity allocation.
#[inline]
fn source_or_marker(m: &Mesh, result: Option<Vec<u32>>, keep_raw: bool) -> Option<Vec<u32>> {
    match result {
        Some(indices) => Some(indices),
        None if keep_raw && m.indices.iter().all(|&i| (i as usize) < m.vertices.len()) => {
            Some(Vec::new())
        }
        None => None,
    }
}

fn facade_source(m: &Mesh, mode: &str, keep_raw: bool) -> Option<SourcePlan> {
    if m.vertices.is_empty() || m.indices.is_empty() || m.indices.len() % 3 != 0 {
        return None;
    }
    #[cfg(all(test, target_os = "macos"))]
    let start = std::time::Instant::now();
    let mut packed: Vec<[u32; 6]> = Vec::new();
    packed.try_reserve_exact(m.vertices.len()).ok()?;
    packed.extend(
        m.vertices
            .iter()
            .map(|v| bytemuck::cast::<FacadeVertex, [u32; 6]>(FacadeVertex::encode(v))),
    );
    let result = indices(m, &packed, mode);
    #[cfg(all(test, target_os = "macos"))]
    trace(mode, "facade", m, result.as_deref(), start);
    Some(SourcePlan {
        rows: Rows::Facade(packed),
        indices: source_or_marker(m, result, keep_raw)?,
    })
}

// Mixed page 00, independent switch. Reuse only stationary city facade
// vertices. Never redirect water, vessels or vertex IDs shared with them.
fn mixed_indices(m: &Mesh, packed: &[[u32; 7]], mode: &str) -> Option<Vec<u32>> {
    let region = m.casters.start as usize..m.casters.end as usize;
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

pub(super) fn survey(d: &w::Device, m: &Mesh, out: &mut Option<Draw>) -> Option<w::Buffer> {
    *out = None;
    Some(survey_source(m, false)?.upload_shared(d, out))
}

fn survey_source(m: &Mesh, keep_raw: bool) -> Option<SourcePlan> {
    // Reject malformed caster intervals before allocating or encoding a row.
    // Keep the existing exclusions for mixed, moving and non-city geometry.
    if m.atlas.is_none()
        || m.scenery.is_empty()
        || !m.tiles.is_empty()
        || m.vertices.is_empty()
        || m.casters.is_empty()
        || m.casters.start % 3 != 0
        || m.casters.end % 3 != 0
        || m.casters.end as usize > m.indices.len()
    {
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
    Some(SourcePlan {
        rows: Rows::Survey(packed),
        indices: source_or_marker(m, result, keep_raw)?,
    })
}

// C1_IO's optional bridge reuses the same packed equivalence classes but
// postpones dense renumbering to C4's per-segment table. The returned IDs
// still address the source and must only be used to encode draw vertices.
#[allow(dead_code)]
pub(super) fn pack_source(m: &Mesh) -> Option<Vec<u32>> {
    let mode = dense_mode()?;
    let rule = if mode == "compact_strict" {
        "plane_strict"
    } else {
        "d04"
    };
    let mut packed = Vec::new();
    packed.try_reserve_exact(m.vertices.len()).ok()?;
    packed.extend(
        m.vertices
            .iter()
            .map(|v| bytemuck::cast::<FacadeVertex, [u32; 6]>(FacadeVertex::encode(v))),
    );
    local_indices(&packed, &m.indices, rule).filter(|ix| validate(&packed, &m.indices, ix))
}
