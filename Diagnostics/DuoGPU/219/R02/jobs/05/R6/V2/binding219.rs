//! Offline CPU contract. No encoder, submission, visibility result or skip API.
//! Plan is independently supplied from the original selection and page snapshot.
//! Capture is synthetic in R6. A legacy CSV lacks the binding trace and cannot
//! be turned into one by inferring offsets from the planned slot sequence.
use crate::{
    hiz_math::{self as hiz, Layout, Query, Row},
    indirect::{self, Args, STRIDE},
    v3_core::{self as core, Page, Slot, GROUP},
};
use std::ops::Range;

pub struct Plan<'a> {
    pub stamp: [u32; 4],
    pub command: u64,
    pub full_id: u64,
    pub proposed_id: u64,
    pub pages: &'a [Page],
    pub parents: &'a [(usize, usize, Range<u32>)],
    pub slots: &'a [Slot],
    pub queries: &'a [Query],
    pub size: [u32; 2],
    pub vp: [f32; 16],
    pub origin: [f32; 4],
}

#[derive(Clone, Copy)]
pub struct Bound {
    pub stamp: [u32; 4],
    pub command: u64,
    pub page: usize,
    pub generation: u64,
    pub width: u32,
    pub index_offset: u64,
    pub first: u32,
    pub count: u32,
    pub buffer_id: u64,
    pub bound_slot: u32,
    pub byte_offset: u64,
    pub full: Args,
    pub proposal_executed: bool,
}

#[derive(Clone, Copy)]
pub struct Capture<'a> {
    // IDs observed with the mapped readbacks, independent of the plan and draw tap.
    pub full_id: u64,
    pub proposed_id: u64,
    pub reduction_control: [u32; 4],
    pub completed_command: Option<u64>,
    pub full: Option<&'a [u8]>,
    pub proposed: Option<&'a [u8]>,
    pub trace: &'a [Bound],
    pub rows: &'a [Row],
    // Each group includes lead, indexed and tail controls.
    pub clear: &'a [Vec<u64>],
    pub direct: &'a [Vec<u64>],
    pub indirect: &'a [Vec<u64>],
}

#[derive(PartialEq, Eq, Debug)]
pub struct ReadbackOnly {
    pub slots: usize,
    pub zero_proposals: usize,
}

fn args(bytes: &[u8], at: u64) -> Result<Args, String> {
    let start = usize::try_from(at).map_err(|_| "offset")?;
    let end = start.checked_add(STRIDE as usize).ok_or("end")?;
    let part = bytes.get(start..end).ok_or("truncated indirect command")?;
    Ok(std::array::from_fn(|i| {
        u32::from_le_bytes(part[4 * i..4 * i + 4].try_into().unwrap())
    }))
}

pub fn audit(p: &Plan<'_>, c: Capture<'_>) -> Result<ReadbackOnly, String> {
    let n = p.slots.len();
    // Empty selection requires a separate VA closure. Never issue a VB certificate.
    if n == 0
        || n > hiz::MAX_QUERIES
        || p.queries.len() != n
        || c.trace.len() != n
        || c.rows.len() != n
        || p.stamp.contains(&0)
        || p.stamp[1] > core::FRAMES
        || c.reduction_control != p.stamp
        || p.stamp[0] >= p.stamp[2]
        || !p.vp.iter().chain(&p.origin).all(|x| x.is_finite())
        || p.origin[3] != 0.
        || [p.vp[2], p.vp[6], p.vp[10]] != [0.; 3]
        || !(0.01..=16.).contains(&p.vp[14])
        || p.stamp[2] >= p.stamp[3]
        || p.command == 0
        || c.completed_command != Some(p.command)
        || p.full_id == 0
        || p.proposed_id == 0
        || p.full_id == p.proposed_id
        || (c.full_id, c.proposed_id) != (p.full_id, p.proposed_id)
        || [c.clear, c.direct, c.indirect]
            .iter()
            .any(|v| v.len() != n.div_ceil(GROUP))
    {
        return Err("incomplete or stale VB capture".into());
    }
    core::coverage(p.pages, p.parents, p.slots)?;
    indirect::protected_slots(p.slots.iter().zip(p.queries).map(|(s, q)| {
        let page = p.pages[s.page - 1];
        (s.page, page.main_width, page.width, q.opaque_static)
    }))?;
    let layout = Layout::new(p.size).ok_or("invalid size")?;
    let full = c.full.ok_or("full null")?;
    let proposed = c.proposed.ok_or("proposal null")?;
    let len = n.checked_mul(STRIDE as usize).ok_or("size overflow")?;
    if full.len() != len
        || proposed.len() != len
        || (full.as_ptr() as usize).abs_diff(proposed.as_ptr() as usize) < len
    {
        return Err("length or alias".into());
    }
    let mut zero_proposals = 0;
    for (g, chunk) in p.slots.chunks(GROUP).enumerate() {
        let a = core::controls(&c.clear[g], chunk.len())?;
        let d = core::controls(&c.direct[g], chunk.len())?;
        let b = core::controls(&c.indirect[g], chunk.len())?;
        for (j, s) in chunk.iter().enumerate() {
            let i = g * GROUP + j;
            let bound = c.trace[i];
            let page = p.pages[s.page - 1];
            let query = p.queries[i];
            let row = c.rows[i];
            let expected = indirect::full(s.first, s.count);
            if bound.stamp != p.stamp
                || bound.command != p.command
                || bound.page != s.page
                || bound.generation != page.generation
                || query.generation != page.generation
                || query.bounds.map(f32::to_bits) != s.bounds.map(f32::to_bits)
                || bound.width != page.width
                || bound.index_offset != 0
                || bound.first != s.first
                || bound.count != s.count
                || bound.buffer_id != p.full_id
                || bound.bound_slot as usize != i
                || bound.byte_offset != i as u64 * STRIDE
                || bound.proposal_executed
                || bound.full != expected
                || d[j] > a[j]
            {
                return Err(format!("slot {i} binding or sample mismatch"));
            }
            let submitted = args(full, bound.byte_offset)?;
            let proposal = args(proposed, i as u64 * STRIDE)?;
            let input = layout.project(&p.vp, &p.origin, query);
            if !hiz::validate(&row, &input, p.stamp, i as u32) {
                return Err(format!("slot {i} projection, depth or stamp"));
            }
            indirect::verify_short(
                s.page,
                query.opaque_static,
                row.meta,
                row.z,
                expected,
                proposal,
            )?;
            indirect::verify(
                p.stamp,
                row.stamp,
                i as u32,
                row.meta,
                row.z,
                query.opaque_static,
                expected,
                submitted,
                proposal,
                d[j],
                b[j],
            )?;
            zero_proposals += usize::from(proposal[0] == 0);
        }
    }
    Ok(ReadbackOnly {
        slots: n,
        zero_proposals,
    })
}
