//! Optional R1 all-caster floor. No change to P1 v1, S1/S2 or the AS.
//! The owner must publish only a complete immutable result with its exact
//! DIR (same light, basis, grid, snapshot, epoch and final AS point stream).
use super::dirty::{Frame, Key, Plan, Projection, Route, Ticket, Tracker};
use super::layout::{View, PAGE_SIDE, V};
use super::light07::{conservative_down, DIR_UNIT_EPS, DOMAIN, PAD, Z_LIMIT};

pub struct NearFloor {
    ticket: Ticket,
    key: Key,
    words: Vec<u32>,
}

impl NearFloor {
    /// Only the frame owner may stage these bytes, before Tracker::publish.
    pub fn for_upload(&self, tracker: &Tracker, plan: &Plan) -> Option<&[u32]> {
        (tracker.current(&self.ticket) && tracker.current(plan.ticket()) && self.key == plan.key())
            .then_some(self.words.as_slice())
    }

    /// Retain this stamp with the uploaded resource. Publication consumes the
    /// pending ticket; only the coherent published frame key qualifies now.
    pub fn usable(&self, tracker: &Tracker, frame: &Frame) -> bool {
        self.key == frame.key && tracker.route(frame) == Route::UseTable
    }
}

/// Coarse row-major. Zero is invalid even in newly allocated memory.
/// A triangle contributes its lowest vertex to EVERY touched coarse cell.
/// False spatial overlaps and behind-origin surfaces can only cost a skip.
/// Returns None on any failure. Never publish partial or cancelled work.
pub fn coarse_floor(plan: &Plan, view: &View, points: &[V], source_key: Key) -> Option<NearFloor> {
    let key = plan.key();
    if key != source_key || Projection::of(view).ok()? != key.inputs.projection {
        return None;
    }
    let ticket = plan.ticket().clone();
    let cancelled = || ticket.cancelled();
    // Require the same FP32-representable SS07 basis as both grid builders.
    let exact = |x: f64| x.is_finite() && f64::from(x as f32) == x;
    let dot = |a: [f64; 3], b: [f64; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let eps = f64::from(DIR_UNIT_EPS);
    let axis = |a| {
        (dot(a, a) - 1.).abs() <= eps && dot(a, view.d).abs() <= eps && a.into_iter().all(exact)
    };
    let [w, h] = view.grid;
    if w == 0
        || h == 0
        || w % PAGE_SIDE != 0
        || h % PAGE_SIDE != 0
        || points.is_empty()
        || points.len() % 3 != 0
        || view.d != view.s.map(f64::from)
        || view.uf.map(f32::to_bits) != key.inputs.projection.axes[0]
        || view.vf.map(f32::to_bits) != key.inputs.projection.axes[1]
        || !axis(view.u)
        || !axis(view.v)
        || dot(view.u, view.v).abs() > eps
        || ![view.u0, view.v0]
            .into_iter()
            .all(|t| exact(t) && t.abs() <= f64::from(Z_LIMIT))
        || ![view.dx, view.dy]
            .into_iter()
            .all(|t| exact(t) && (0.5..=4.).contains(&t))
        || cancelled()
    {
        return None;
    }
    let cols = (w / PAGE_SIDE) as usize;
    let rows = (h / PAGE_SIDE) as usize;
    let count = cols.checked_mul(rows)?;
    // Limit optional memory independently. Larger profiles keep the original ray.
    if count > 1_048_576 {
        return None;
    }
    let mut words = Vec::<u32>::new();
    words.try_reserve_exact(count).ok()?;
    words.resize(count, f32::INFINITY.to_bits());

    // Same projected coordinates and page partition as P1. The extra
    // expansion covers equality at the lower edge of a closed footprint.
    let span = |p: &[[f64; 3]; 3], axis: usize, pitch: f64, size: usize| {
        let a = p[0][axis].min(p[1][axis]).min(p[2][axis]);
        let b = p[0][axis].max(p[1][axis]).max(p[2][axis]);
        let pad = (PAD + 1e-7) / pitch;
        let low = ((a - pad) / f64::from(PAGE_SIDE)).floor();
        let high = ((b + pad) / f64::from(PAGE_SIDE)).floor() + 1.;
        low.clamp(0., size as f64) as usize..high.clamp(0., size as f64) as usize
    };
    let mut budget = 350_000_000usize;
    for (i, tri) in points.chunks_exact(3).enumerate() {
        if (i % 1024 == 0 && cancelled()) || !tri.iter().flatten().all(|x| x.abs() <= DOMAIN) {
            return None;
        }
        let p = [tri[0], tri[1], tri[2]].map(|v| view.project(v));
        if !p.iter().flatten().all(|v| v.abs() <= 1_048_576.) {
            return None;
        }
        let x = span(&p, 0, view.dx, cols);
        let y = span(&p, 1, view.dy, rows);
        if x.is_empty() || y.is_empty() {
            continue;
        }
        budget = budget.checked_sub(x.len().checked_mul(y.len())?)?;
        let min = conservative_down(p[0][2].min(p[1][2]).min(p[2][2]) - PAD);
        if !(min.abs() < Z_LIMIT) {
            return None;
        }
        for row in y {
            for word in &mut words[row * cols + x.start..row * cols + x.end] {
                *word = min.min(f32::from_bits(*word)).to_bits();
            }
        }
    }
    // Flip the exponent bits so uninitialised zero decodes as infinity.
    // Untouched cells are invalid, never an empty-space certificate.
    for word in &mut words {
        *word ^= f32::INFINITY.to_bits();
    }
    if cancelled() {
        return None;
    }
    Some(NearFloor { ticket, key, words })
}
