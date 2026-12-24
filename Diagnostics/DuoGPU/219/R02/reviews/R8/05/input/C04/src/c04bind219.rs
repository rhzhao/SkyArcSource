//! 219 · C04 R8 · J05-R7-01 independent CPU model, NOT wired anywhere.
//! Deferred per-page vertex-buffer binding: counts how many slot-0 binds a
//! recorded call sequence needs if a page binds once per local scope instead
//! of before every draw. Every draw is still issued with its own index
//! buffer, type, count and offset. The model never merges, reorders or
//! drops a draw; it only decides where a bind is required.
//!
//! Scope rules (conservative): a scope starts empty; the first non-empty
//! draw of a page binds; any `Other` call (pipeline switch not proven
//! layout-identical, cover rectangle, aircraft, foreign slot-0 write, offset
//! change, resource generation change, encoder or pass boundary) ends the
//! scope, so the next draw rebinds; an empty range never binds.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Call {
    /// Indexed draw of `page`; `empty` ranges are skipped like Geometry::draw.
    Draw { page: u32, empty: bool },
    /// Any audited-out call: ends the local scope.
    Other,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Count {
    /// Non-empty draws D (each binds in A).
    pub draws: u32,
    /// Binds needed under the scoped rule.
    pub binds: u32,
}

pub(crate) fn count(calls: &[Call]) -> Count {
    let mut c = Count::default();
    let mut bound: Option<u32> = None;
    for call in calls {
        match *call {
            Call::Other => bound = None,
            Call::Draw { empty: true, .. } => {}
            Call::Draw { page, empty: false } => {
                c.draws += 1;
                if bound != Some(page) {
                    c.binds += 1;
                    bound = Some(page);
                }
            }
        }
    }
    c
}

/// Mirror sequence of one page from `mirror_runs`: each dry/clipped switch is
/// a pipeline change. Unless the two pipelines are proven to share the slot-0
/// layout and state (`same_layout`), every switch is an `Other`.
pub(crate) fn mirror_calls(page: u32, dry: &[bool], same_layout: bool) -> Vec<Call> {
    let mut out = Vec::new();
    let mut mode: Option<bool> = None;
    for &d in dry {
        if mode != Some(d) {
            if mode.is_some() && !same_layout {
                out.push(Call::Other);
            }
            mode = Some(d);
        }
        out.push(Call::Draw { page, empty: false });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use Call::*;

    #[test]
    fn empty_pages_never_bind_and_pages_bind_once() {
        let s = [
            Draw {
                page: 1,
                empty: true,
            },
            Draw {
                page: 1,
                empty: true,
            },
        ];
        assert_eq!(count(&s), Count { draws: 0, binds: 0 });
        let s = [
            Draw {
                page: 1,
                empty: false,
            },
            Draw {
                page: 1,
                empty: false,
            },
            Draw {
                page: 2,
                empty: false,
            },
        ];
        assert_eq!(count(&s), Count { draws: 3, binds: 2 });
    }

    #[test]
    fn any_foreign_call_ends_the_scope() {
        // Cover rectangle / aircraft / foreign slot-0 write between draws.
        let s = [
            Draw {
                page: 1,
                empty: false,
            },
            Other,
            Draw {
                page: 1,
                empty: false,
            },
        ];
        assert_eq!(count(&s).binds, 2);
        // Returning to an earlier page after another page also rebinds.
        let s = [
            Draw {
                page: 1,
                empty: false,
            },
            Draw {
                page: 2,
                empty: false,
            },
            Draw {
                page: 1,
                empty: false,
            },
        ];
        assert_eq!(count(&s).binds, 3);
    }

    #[test]
    fn dry_wet_dry_keeps_three_draws_and_rebinds_unless_layout_proven() {
        let m = mirror_calls(3, &[true, false, true], false);
        assert_eq!(count(&m), Count { draws: 3, binds: 3 });
        let m = mirror_calls(3, &[true, false, true], true);
        assert_eq!(count(&m), Count { draws: 3, binds: 1 });
        let m = mirror_calls(3, &[true, true, true], false);
        assert_eq!(count(&m), Count { draws: 3, binds: 1 });
    }
}
