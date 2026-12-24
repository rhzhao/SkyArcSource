//! Isolated, opt-in runtime & CPU-unit diagnostic layer for `mixsets` (`places[0]`).
//!
//! - Enabled at runtime ONLY when `SKYARC_MIXSETS_DIAG=<csv_path>` is set and non-empty.
//! - When unset: zero file I/O, zero per-draw allocations, zero perturbation to standard
//!   `comparedev.py` / `real239.rs` performance runs.
//! - Preserves production `world::survey::MirrorFlags` verbatim (read-only).
//! - Explicitly distinguishes PSOs by `(role, vs, fs, module, samples, wgpu handle hash)`
//!   and direct `wgpu::RenderPipeline` `==`/`!=` assertions, because `gpu.rs` assigns the
//!   same `label: Some("settlement_vs")` to both generic `city[0]` and specialized `city_pure35`.
//! - Asserts full-original baseline equivalence against untouched `gpu::runs` (main) and
//!   `world::survey::mirror_runs` (mirror) on every page and every frame.

use super::{
    pages, runs as baseline_runs, CityPipelines, Geometry, MixedPure35Pipelines, TimeOfDay,
};
use crate::world::{survey, Tile};
use std::collections::hash_map::DefaultHasher;
use std::collections::BTreeMap;
use std::fs::File;
use std::hash::{Hash, Hasher};
use std::io::{BufWriter, Write};
use std::ops::Range;
use std::path::{Path, PathBuf};
use wgpu as w;

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(super) enum PassKind {
    Mirror,
    Main,
}
impl PassKind {
    fn as_str(self) -> &'static str {
        match self {
            Self::Mirror => "mirror",
            Self::Main => "main",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(super) enum ClipMode {
    Main,
    Dry,
    Clip,
}
impl ClipMode {
    fn as_str(self) -> &'static str {
        match self {
            Self::Main => "main",
            Self::Dry => "dry",
            Self::Clip => "clip",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(super) enum RouteKind {
    Specialized,
    GenericFallback,
    Generic,
    Facade,
}
impl RouteKind {
    fn as_str(self) -> &'static str {
        match self {
            Self::Specialized => "specialized",
            Self::GenericFallback => "generic_fallback",
            Self::Generic => "generic",
            Self::Facade => "facade",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(super) enum PsoRole {
    City0Main,
    City0MirrorOpaque,
    City0MirrorClipped,
    City1Main,
    City1MirrorOpaque,
    City1MirrorClipped,
    Pure35Main,
    Pure35MirrorOpaque,
    Pure35MirrorClipped,
}
impl PsoRole {
    fn as_str(self) -> &'static str {
        match self {
            Self::City0Main => "city0_main",
            Self::City0MirrorOpaque => "city0_mirror_opaque",
            Self::City0MirrorClipped => "city0_mirror_clipped",
            Self::City1Main => "city1_main",
            Self::City1MirrorOpaque => "city1_mirror_opaque",
            Self::City1MirrorClipped => "city1_mirror_clipped",
            Self::Pure35Main => "pure35_main",
            Self::Pure35MirrorOpaque => "pure35_mirror_opaque",
            Self::Pure35MirrorClipped => "pure35_mirror_clipped",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(super) struct PsoMeta {
    pub(super) role: PsoRole,
    pub(super) vs: &'static str,
    pub(super) fs: &'static str,
    pub(super) module: &'static str,
    pub(super) samples: u32,
    pub(super) label: &'static str,
    pub(super) handle: u64,
}

#[derive(Clone, Copy, Debug)]
pub(super) struct PsoTable {
    pub(super) samples: u32,
    pub(super) night_only: bool,
    pub(super) city0_main: PsoMeta,
    pub(super) city0_mirror_opaque: PsoMeta,
    pub(super) city0_mirror_clipped: PsoMeta,
    pub(super) city1_main: PsoMeta,
    pub(super) city1_mirror_opaque: PsoMeta,
    pub(super) city1_mirror_clipped: PsoMeta,
    pub(super) pure35_main: Option<PsoMeta>,
    pub(super) pure35_mirror_opaque: Option<PsoMeta>,
    pub(super) pure35_mirror_clipped: Option<PsoMeta>,
}

fn pso_handle(p: &w::RenderPipeline) -> u64 {
    let mut h = DefaultHasher::new();
    p.hash(&mut h);
    h.finish()
}

impl PsoTable {
    fn from_pipelines(
        samples: u32,
        night_only: bool,
        city: &[CityPipelines; 2],
        pure35: Option<&MixedPure35Pipelines>,
    ) -> Self {
        let [c1_plain, c1_clip] = if night_only {
            ["land_fs", "mirror_land_fs"]
        } else {
            pages::ENTRIES
        };
        let c1_mod = if night_only { "scene" } else { "city_pages" };

        // Direct wgpu::RenderPipeline identity assertions (independent of identical labels).
        assert_ne!(
            city[0].main, city[0].mirror.clipped,
            "city[0] main and clipped mirror PSOs must differ"
        );
        assert_ne!(
            city[1].main, city[1].mirror.clipped,
            "city[1] main and clipped mirror PSOs must differ"
        );
        assert_ne!(
            city[0].main, city[1].main,
            "city[0] and city[1] main PSOs must differ"
        );
        if samples == 1 {
            assert_eq!(
                city[0].mirror.opaque, city[0].main,
                "at 1x MSAA, city[0] opaque mirror should share city[0].main"
            );
            assert_eq!(
                city[1].mirror.opaque, city[1].main,
                "at 1x MSAA, city[1] opaque mirror should share city[1].main"
            );
        } else {
            assert_ne!(
                city[0].mirror.opaque, city[0].main,
                "at {samples}x MSAA, city[0] 1x opaque mirror must differ from {samples}x main"
            );
            assert_ne!(
                city[1].mirror.opaque, city[1].main,
                "at {samples}x MSAA, city[1] 1x opaque mirror must differ from {samples}x main"
            );
        }
        if night_only {
            assert!(
                pure35.is_none(),
                "night_only renderer must never construct city_pure35"
            );
        }

        let (pure35_main, pure35_mirror_opaque, pure35_mirror_clipped) =
            if let Some(p35) = pure35 {
                assert!(!night_only, "city_pure35 active while night_only is true");
                // Both city[0] and pure35 carry label "settlement_vs" — prove distinct PSO handles!
                assert_ne!(
                    p35.main, city[0].main,
                    "pure35.main must differ from city[0].main despite identical label"
                );
                assert_ne!(
                    p35.main, city[1].main,
                    "pure35.main (settlement_vs) must differ from city[1].main (facade_vs)"
                );
                assert_ne!(
                    p35.mirror.clipped, city[0].mirror.clipped,
                    "pure35.mirror.clipped must differ from city[0].mirror.clipped"
                );
                assert_ne!(
                    p35.mirror.clipped, city[1].mirror.clipped,
                    "pure35.mirror.clipped must differ from city[1].mirror.clipped"
                );
                assert_ne!(
                    p35.mirror.clipped, p35.main,
                    "pure35.mirror.clipped must differ from pure35.main"
                );
                if samples == 1 {
                    assert_eq!(
                        p35.mirror.opaque, p35.main,
                        "at 1x MSAA, pure35 opaque mirror should share pure35.main"
                    );
                } else {
                    assert_ne!(
                        p35.mirror.opaque, p35.main,
                        "at {samples}x MSAA, pure35 1x opaque mirror must differ from {samples}x main"
                    );
                    assert_ne!(
                        p35.mirror.opaque, city[0].mirror.opaque,
                        "at {samples}x MSAA, pure35 opaque mirror must differ from city[0] opaque mirror"
                    );
                    assert_ne!(
                        p35.mirror.opaque, city[1].mirror.opaque,
                        "at {samples}x MSAA, pure35 opaque mirror must differ from city[1] opaque mirror"
                    );
                }
                let [p_plain, p_clip] = pages::ENTRIES;
                (
                    Some(PsoMeta {
                        role: PsoRole::Pure35Main,
                        vs: "settlement_vs",
                        fs: p_plain,
                        module: "city_pages",
                        samples,
                        label: "settlement_vs",
                        handle: pso_handle(&p35.main),
                    }),
                    Some(PsoMeta {
                        role: PsoRole::Pure35MirrorOpaque,
                        vs: "settlement_vs",
                        fs: p_plain,
                        module: "city_pages",
                        samples: 1,
                        label: "settlement_vs",
                        handle: pso_handle(&p35.mirror.opaque),
                    }),
                    Some(PsoMeta {
                        role: PsoRole::Pure35MirrorClipped,
                        vs: "settlement_vs",
                        fs: p_clip,
                        module: "city_pages",
                        samples: 1,
                        label: "settlement_vs",
                        handle: pso_handle(&p35.mirror.clipped),
                    }),
                )
            } else {
                (None, None, None)
            };

        Self {
            samples,
            night_only,
            city0_main: PsoMeta {
                role: PsoRole::City0Main,
                vs: "settlement_vs",
                fs: "land_fs",
                module: "scene",
                samples,
                label: "settlement_vs",
                handle: pso_handle(&city[0].main),
            },
            city0_mirror_opaque: PsoMeta {
                role: PsoRole::City0MirrorOpaque,
                vs: "settlement_vs",
                fs: "land_fs",
                module: "scene",
                samples: 1,
                label: "settlement_vs",
                handle: pso_handle(&city[0].mirror.opaque),
            },
            city0_mirror_clipped: PsoMeta {
                role: PsoRole::City0MirrorClipped,
                vs: "settlement_vs",
                fs: "mirror_land_fs",
                module: "scene",
                samples: 1,
                label: "settlement_vs",
                handle: pso_handle(&city[0].mirror.clipped),
            },
            city1_main: PsoMeta {
                role: PsoRole::City1Main,
                vs: "facade_vs",
                fs: c1_plain,
                module: c1_mod,
                samples,
                label: "facade_vs",
                handle: pso_handle(&city[1].main),
            },
            city1_mirror_opaque: PsoMeta {
                role: PsoRole::City1MirrorOpaque,
                vs: "facade_vs",
                fs: c1_plain,
                module: c1_mod,
                samples: 1,
                label: "facade_vs",
                handle: pso_handle(&city[1].mirror.opaque),
            },
            city1_mirror_clipped: PsoMeta {
                role: PsoRole::City1MirrorClipped,
                vs: "facade_vs",
                fs: c1_clip,
                module: c1_mod,
                samples: 1,
                label: "facade_vs",
                handle: pso_handle(&city[1].mirror.clipped),
            },
            pure35_main,
            pure35_mirror_opaque,
            pure35_mirror_clipped,
        }
    }

    #[cfg(test)]
    fn planned(samples: u32, night_only: bool, has_mixed_pure35: bool) -> Self {
        let [c1_plain, c1_clip] = if night_only {
            ["land_fs", "mirror_land_fs"]
        } else {
            pages::ENTRIES
        };
        let c1_mod = if night_only { "scene" } else { "city_pages" };
        let c0_main_h = 101u64;
        let c0_op_h = if samples == 1 { c0_main_h } else { 102u64 };
        let c0_cl_h = 103u64;
        let c1_main_h = 201u64;
        let c1_op_h = if samples == 1 { c1_main_h } else { 202u64 };
        let c1_cl_h = 203u64;

        let (p35_main, p35_op, p35_cl) = if !night_only && has_mixed_pure35 {
            let [p_plain, p_clip] = pages::ENTRIES;
            let m_h = 301u64;
            let o_h = if samples == 1 { m_h } else { 302u64 };
            let c_h = 303u64;
            (
                Some(PsoMeta {
                    role: PsoRole::Pure35Main,
                    vs: "settlement_vs",
                    fs: p_plain,
                    module: "city_pages",
                    samples,
                    label: "settlement_vs",
                    handle: m_h,
                }),
                Some(PsoMeta {
                    role: PsoRole::Pure35MirrorOpaque,
                    vs: "settlement_vs",
                    fs: p_plain,
                    module: "city_pages",
                    samples: 1,
                    label: "settlement_vs",
                    handle: o_h,
                }),
                Some(PsoMeta {
                    role: PsoRole::Pure35MirrorClipped,
                    vs: "settlement_vs",
                    fs: p_clip,
                    module: "city_pages",
                    samples: 1,
                    label: "settlement_vs",
                    handle: c_h,
                }),
            )
        } else {
            (None, None, None)
        };

        Self {
            samples,
            night_only,
            city0_main: PsoMeta {
                role: PsoRole::City0Main,
                vs: "settlement_vs",
                fs: "land_fs",
                module: "scene",
                samples,
                label: "settlement_vs",
                handle: c0_main_h,
            },
            city0_mirror_opaque: PsoMeta {
                role: PsoRole::City0MirrorOpaque,
                vs: "settlement_vs",
                fs: "land_fs",
                module: "scene",
                samples: 1,
                label: "settlement_vs",
                handle: c0_op_h,
            },
            city0_mirror_clipped: PsoMeta {
                role: PsoRole::City0MirrorClipped,
                vs: "settlement_vs",
                fs: "mirror_land_fs",
                module: "scene",
                samples: 1,
                label: "settlement_vs",
                handle: c0_cl_h,
            },
            city1_main: PsoMeta {
                role: PsoRole::City1Main,
                vs: "facade_vs",
                fs: c1_plain,
                module: c1_mod,
                samples,
                label: "facade_vs",
                handle: c1_main_h,
            },
            city1_mirror_opaque: PsoMeta {
                role: PsoRole::City1MirrorOpaque,
                vs: "facade_vs",
                fs: c1_plain,
                module: c1_mod,
                samples: 1,
                label: "facade_vs",
                handle: c1_op_h,
            },
            city1_mirror_clipped: PsoMeta {
                role: PsoRole::City1MirrorClipped,
                vs: "facade_vs",
                fs: c1_clip,
                module: c1_mod,
                samples: 1,
                label: "facade_vs",
                handle: c1_cl_h,
            },
            pure35_main: p35_main,
            pure35_mirror_opaque: p35_op,
            pure35_mirror_clipped: p35_cl,
        }
    }

    fn expected_main(&self, facade: bool, specialized: bool) -> PsoMeta {
        if facade {
            assert!(!specialized, "facade page must never select pure35 route");
            self.city1_main
        } else if specialized {
            self.pure35_main
                .expect("specialized main draw without pure35_main PSO")
        } else {
            self.city0_main
        }
    }

    fn expected_mirror(&self, facade: bool, dry: bool, specialized: bool) -> PsoMeta {
        if facade {
            assert!(!specialized, "facade page must never select pure35 mirror route");
            if dry {
                self.city1_mirror_opaque
            } else {
                self.city1_mirror_clipped
            }
        } else if specialized {
            if dry {
                self.pure35_mirror_opaque
                    .expect("specialized dry mirror draw without pure35_mirror_opaque PSO")
            } else {
                self.pure35_mirror_clipped
                    .expect("specialized clipped mirror draw without pure35_mirror_clipped PSO")
            }
        } else if dry {
            self.city0_mirror_opaque
        } else {
            self.city0_mirror_clipped
        }
    }

    fn all_metas(&self) -> Vec<PsoMeta> {
        let mut out = vec![
            self.city0_main,
            self.city0_mirror_opaque,
            self.city0_mirror_clipped,
            self.city1_main,
            self.city1_mirror_opaque,
            self.city1_mirror_clipped,
        ];
        if let Some(m) = self.pure35_main {
            out.push(m);
        }
        if let Some(m) = self.pure35_mirror_opaque {
            out.push(m);
        }
        if let Some(m) = self.pure35_mirror_clipped {
            out.push(m);
        }
        out
    }
}

#[derive(Clone, Debug)]
struct DrawEvent {
    pass: PassKind,
    page: usize,
    facade: bool,
    clip_mode: ClipMode,
    route: RouteKind,
    pso: PsoMeta,
    pso_changed: bool,
    mid_page_switch: bool,
    draw_ord: usize,
    range: Range<u32>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
struct SummaryKey {
    pass: PassKind,
    page: usize,
    facade: bool,
    clip_mode: ClipMode,
    route: RouteKind,
    pso: PsoMeta,
}

#[derive(Clone, Copy, Debug, Default)]
struct SummaryAcc {
    draws: u64,
    pso_switches: u64,
    mid_page_switches: u64,
    indices: u64,
    min_start: u32,
    max_end: u32,
}

fn period_name(t: TimeOfDay) -> &'static str {
    match t {
        TimeOfDay::Day => "day",
        TimeOfDay::Dusk => "dusk",
        TimeOfDay::Sunset => "sunset",
        TimeOfDay::Night => "night",
    }
}

fn sibling_path(base: &Path, suffix: &str) -> PathBuf {
    let mut s = base.as_os_str().to_os_string();
    s.push(suffix);
    PathBuf::from(s)
}

fn classify_route(facade: bool, has_any_pure35: bool, specialized: bool) -> RouteKind {
    if facade {
        RouteKind::Facade
    } else if specialized {
        RouteKind::Specialized
    } else if has_any_pure35 {
        RouteKind::GenericFallback
    } else {
        RouteKind::Generic
    }
}

/// Pure comparison validator for main pass (used at runtime AND in CPU unit tests).
fn check_main_against_baseline(
    table: &PsoTable,
    page_facade: bool,
    tiles: &[Tile],
    pure35: &[bool],
    vis_mask: &[bool],
    actual: &[DrawEvent],
    baseline: &[Range<u32>],
) -> Result<(), String> {
    if actual.len() != baseline.len() {
        return Err(format!(
            "main draw count mismatch: actual={} baseline={}",
            actual.len(),
            baseline.len()
        ));
    }
    let mut actual_idx = 0u64;
    let mut base_idx = 0u64;
    for (k, (ev, base_r)) in actual.iter().zip(baseline.iter()).enumerate() {
        if ev.pass != PassKind::Main || ev.clip_mode != ClipMode::Main {
            return Err(format!("draw {k} has wrong pass/clip_mode: {:?}/{:?}", ev.pass, ev.clip_mode));
        }
        if ev.range != *base_r {
            return Err(format!(
                "main draw {k} range mismatch: actual={:?} baseline={:?}",
                ev.range, base_r
            ));
        }
        actual_idx += (ev.range.end - ev.range.start) as u64;
        base_idx += (base_r.end - base_r.start) as u64;
        let specialized = ev.route == RouteKind::Specialized;
        if table.night_only && specialized {
            return Err(format!("night_only renderer emitted specialized main draw {k}"));
        }
        if page_facade && specialized {
            return Err(format!("facade page emitted specialized pure35 draw {k}"));
        }
        let exp_pso = table.expected_main(page_facade, specialized);
        if ev.pso != exp_pso {
            return Err(format!(
                "main draw {k} PSO mismatch: got {:?} expected {:?}",
                ev.pso, exp_pso
            ));
        }
        if specialized {
            if ev.pso.handle == table.city0_main.handle {
                return Err(format!("specialized main draw {k} bound city0_main handle"));
            }
            if ev.pso.vs != "settlement_vs"
                || ev.pso.fs != "page_fs"
                || ev.pso.module != "city_pages"
                || ev.pso.samples != table.samples
            {
                return Err(format!("specialized main draw {k} unexpected shader metadata: {:?}", ev.pso));
            }
            let mut matched_tiles = 0usize;
            for (idx, t) in tiles.iter().enumerate() {
                if !vis_mask[idx] || t.far.is_empty() {
                    continue;
                }
                if t.far.start >= ev.range.start && t.far.end <= ev.range.end {
                    matched_tiles += 1;
                    if !pure35.get(idx).copied().unwrap_or(false) {
                        return Err(format!(
                            "specialized main draw {k} range {:?} includes non-pure35 tile {idx} ({:?})",
                            ev.range, t.far
                        ));
                    }
                }
            }
            if matched_tiles == 0 {
                return Err(format!("specialized main draw {k} matched 0 visible tiles"));
            }
        }
    }
    if actual_idx != base_idx {
        return Err(format!("main index total mismatch: actual={actual_idx} baseline={base_idx}"));
    }
    Ok(())
}

/// Pure comparison validator for mirror pass (used at runtime AND in CPU unit tests).
fn check_mirror_against_baseline(
    table: &PsoTable,
    page_facade: bool,
    tiles: &[Tile],
    dry_flags: &[bool],
    pure35: &[bool],
    vis_mask: &[bool],
    actual: &[DrawEvent],
    baseline: &[(bool, Range<u32>)],
) -> Result<(), String> {
    if actual.len() != baseline.len() {
        return Err(format!(
            "mirror draw count mismatch: actual={} baseline={}",
            actual.len(),
            baseline.len()
        ));
    }
    let mut actual_idx = 0u64;
    let mut base_idx = 0u64;
    for (k, (ev, (base_dry, base_r))) in actual.iter().zip(baseline.iter()).enumerate() {
        if ev.pass != PassKind::Mirror {
            return Err(format!("mirror draw {k} has wrong pass: {:?}", ev.pass));
        }
        let exp_clip = if *base_dry {
            ClipMode::Dry
        } else {
            ClipMode::Clip
        };
        if ev.clip_mode != exp_clip {
            return Err(format!(
                "mirror draw {k} dry/clip mismatch: actual={:?} baseline={:?}",
                ev.clip_mode, exp_clip
            ));
        }
        if ev.range != *base_r {
            return Err(format!(
                "mirror draw {k} range mismatch: actual={:?} baseline={:?}",
                ev.range, base_r
            ));
        }
        if ev.pso.samples != 1 {
            return Err(format!(
                "mirror draw {k} bound {}-sample PSO (must be 1)",
                ev.pso.samples
            ));
        }
        actual_idx += (ev.range.end - ev.range.start) as u64;
        base_idx += (base_r.end - base_r.start) as u64;
        let specialized = ev.route == RouteKind::Specialized;
        if table.night_only && specialized {
            return Err(format!("night_only renderer emitted specialized mirror draw {k}"));
        }
        if page_facade && specialized {
            return Err(format!("facade page emitted specialized pure35 mirror draw {k}"));
        }
        let exp_pso = table.expected_mirror(page_facade, *base_dry, specialized);
        if ev.pso != exp_pso {
            return Err(format!(
                "mirror draw {k} PSO mismatch: got {:?} expected {:?}",
                ev.pso, exp_pso
            ));
        }
        if specialized {
            let exp_fs = if *base_dry { "page_fs" } else { "mirror_page_fs" };
            if ev.pso.vs != "settlement_vs"
                || ev.pso.fs != exp_fs
                || ev.pso.module != "city_pages"
            {
                return Err(format!("specialized mirror draw {k} unexpected shader metadata: {:?}", ev.pso));
            }
            if *base_dry && ev.pso.handle == table.city0_mirror_opaque.handle {
                return Err(format!("specialized dry mirror draw {k} bound city0_mirror_opaque"));
            }
            if !*base_dry && ev.pso.handle == table.city0_mirror_clipped.handle {
                return Err(format!("specialized clip mirror draw {k} bound city0_mirror_clipped"));
            }
            let mut matched_tiles = 0usize;
            for (idx, t) in tiles.iter().enumerate() {
                if !vis_mask[idx] || t.far.is_empty() {
                    continue;
                }
                if t.far.start >= ev.range.start && t.far.end <= ev.range.end {
                    matched_tiles += 1;
                    if !pure35.get(idx).copied().unwrap_or(false) {
                        return Err(format!(
                            "specialized mirror draw {k} range {:?} includes non-pure35 tile {idx}",
                            ev.range
                        ));
                    }
                    if dry_flags[idx] != *base_dry {
                        return Err(format!(
                            "specialized mirror draw {k} tile {idx} dry_flag {} != run dry {}",
                            dry_flags[idx], base_dry
                        ));
                    }
                }
            }
            if matched_tiles == 0 {
                return Err(format!("specialized mirror draw {k} matched 0 visible tiles"));
            }
        }
    }
    if actual_idx != base_idx {
        return Err(format!("mirror index total mismatch: actual={actual_idx} baseline={base_idx}"));
    }
    Ok(())
}

pub(super) struct Diag {
    out_path: PathBuf,
    writer: BufWriter<File>,
    table: PsoTable,
    page_has_pure35: Vec<bool>,
    frame_seq: u64,
    period: &'static str,
    map: bool,
    preview: bool,
    detail_range: f32,
    economy: bool,
    rays: bool,
    cur_events: Vec<DrawEvent>,
    summary: BTreeMap<SummaryKey, SummaryAcc>,
    main_pages_checked: u64,
    mirror_pages_checked: u64,
    assertions_passed: u64,
}

impl Diag {
    pub(super) fn from_env(
        samples: u32,
        night_only: bool,
        city: &[CityPipelines; 2],
        pure35: Option<&MixedPure35Pipelines>,
        places: &[Geometry],
    ) -> Option<Self> {
        let raw = std::env::var_os("SKYARC_MIXSETS_DIAG")?;
        if raw.is_empty() {
            return None;
        }
        let out_path = PathBuf::from(raw);
        if let Some(parent) = out_path.parent() {
            if !parent.as_os_str().is_empty() {
                std::fs::create_dir_all(parent).expect("create SKYARC_MIXSETS_DIAG parent dir");
            }
        }
        let table = PsoTable::from_pipelines(samples, night_only, city, pure35);
        let page_has_pure35: Vec<bool> = places
            .iter()
            .map(|p| !p.facade && p.pure35.iter().any(|&v| v))
            .collect();

        // Emit PSO identity table proving distinct handles even when label == "settlement_vs".
        let pso_path = sibling_path(&out_path, ".pso_table.csv");
        let mut pf = BufWriter::new(File::create(&pso_path).expect("create pso_table.csv"));
        writeln!(
            pf,
            "role,vs,fs,module,samples,label,handle,eq_city0_main,eq_city0_mirror_opaque,eq_city0_mirror_clipped,eq_city1_main,eq_pure35_main"
        )
        .unwrap();
        let p35_h = table.pure35_main.map(|m| m.handle);
        for m in table.all_metas() {
            writeln!(
                pf,
                "{},{},{},{},{},{},{:#018x},{},{},{},{},{}",
                m.role.as_str(),
                m.vs,
                m.fs,
                m.module,
                m.samples,
                m.label,
                m.handle,
                u8::from(m.handle == table.city0_main.handle),
                u8::from(m.handle == table.city0_mirror_opaque.handle),
                u8::from(m.handle == table.city0_mirror_clipped.handle),
                u8::from(m.handle == table.city1_main.handle),
                u8::from(p35_h == Some(m.handle)),
            )
            .unwrap();
        }
        pf.flush().unwrap();

        let mut writer = BufWriter::new(File::create(&out_path).expect("create SKYARC_MIXSETS_DIAG"));
        writeln!(
            writer,
            "frame,period,night_only,samples,map,preview,detail_range,economy,rays,pass,page,facade,clip_mode,route,pso_role,pso_vs,pso_fs,pso_module,pso_samples,pso_label,pso_handle,pso_changed,mid_page_switch,draw_ord,range_start,range_end,indices,tris"
        )
        .unwrap();

        Some(Self {
            out_path,
            writer,
            table,
            page_has_pure35,
            frame_seq: 0,
            period: "day",
            map: false,
            preview: false,
            detail_range: 1.0,
            economy: false,
            rays: true,
            cur_events: Vec::with_capacity(64),
            summary: BTreeMap::new(),
            main_pages_checked: 0,
            mirror_pages_checked: 0,
            assertions_passed: 0,
        })
    }

    pub(super) fn begin_frame(
        &mut self,
        period: TimeOfDay,
        map: bool,
        preview: bool,
        detail_range: f32,
        economy: bool,
        rays: bool,
    ) {
        self.frame_seq += 1;
        self.period = period_name(period);
        self.map = map;
        self.preview = preview;
        self.detail_range = detail_range;
        self.economy = economy;
        self.rays = rays;
    }

    pub(super) fn begin_page(&mut self, _pass: PassKind, _page: usize, _facade: bool) {
        self.cur_events.clear();
    }

    pub(super) fn record_mirror_draw(
        &mut self,
        page: usize,
        facade: bool,
        dry: bool,
        used_pure35: bool,
        bound_pipe: &w::RenderPipeline,
        pso_changed: bool,
        range: Range<u32>,
    ) {
        let pso = self.table.expected_mirror(facade, dry, used_pure35);
        let actual_h = pso_handle(bound_pipe);
        assert_eq!(
            actual_h, pso.handle,
            "mirror draw bound unexpected RenderPipeline handle (got {actual_h:#x}, expected {:#x} for {:?})",
            pso.handle, pso.role
        );
        let has_p35 = self.page_has_pure35.get(page).copied().unwrap_or(false);
        let route = classify_route(facade, has_p35, used_pure35);
        let draw_ord = self.cur_events.len();
        let ev = DrawEvent {
            pass: PassKind::Mirror,
            page,
            facade,
            clip_mode: if dry { ClipMode::Dry } else { ClipMode::Clip },
            route,
            pso,
            pso_changed,
            mid_page_switch: draw_ord > 0 && pso_changed,
            draw_ord,
            range,
        };
        self.write_and_accumulate(&ev);
        self.cur_events.push(ev);
    }

    pub(super) fn record_main_draw(
        &mut self,
        page: usize,
        facade: bool,
        used_pure35: bool,
        bound_pipe: &w::RenderPipeline,
        pso_changed: bool,
        mid_page_switch: bool,
        range: Range<u32>,
    ) {
        let pso = self.table.expected_main(facade, used_pure35);
        let actual_h = pso_handle(bound_pipe);
        assert_eq!(
            actual_h, pso.handle,
            "main draw bound unexpected RenderPipeline handle (got {actual_h:#x}, expected {:#x} for {:?})",
            pso.handle, pso.role
        );
        let has_p35 = self.page_has_pure35.get(page).copied().unwrap_or(false);
        let route = classify_route(facade, has_p35, used_pure35);
        let draw_ord = self.cur_events.len();
        let ev = DrawEvent {
            pass: PassKind::Main,
            page,
            facade,
            clip_mode: ClipMode::Main,
            route,
            pso,
            pso_changed,
            mid_page_switch,
            draw_ord,
            range,
        };
        self.write_and_accumulate(&ev);
        self.cur_events.push(ev);
    }

    pub(super) fn verify_mirror_page(
        &mut self,
        page_idx: usize,
        page: &Geometry,
        visible: impl Fn(&Tile) -> bool,
    ) {
        let vis_mask: Vec<bool> = page
            .scenery
            .iter()
            .map(|t| !t.far.is_empty() && visible(t))
            .collect();
        let mut baseline = Vec::with_capacity(self.cur_events.len());
        survey::mirror_runs(
            &page.scenery,
            &page.above_water.scenery,
            &visible,
            |dry, ix| baseline.push((dry, ix)),
        );
        if let Err(err) = check_mirror_against_baseline(
            &self.table,
            page.facade,
            &page.scenery,
            &page.above_water.scenery,
            &page.pure35,
            &vis_mask,
            &self.cur_events,
            &baseline,
        ) {
            panic!(
                "mixsets_diag mirror baseline assertion failed (frame={} page={page_idx} facade={}): {err}",
                self.frame_seq, page.facade
            );
        }
        self.mirror_pages_checked += 1;
        self.assertions_passed += 1;
    }

    pub(super) fn verify_main_page(
        &mut self,
        page_idx: usize,
        page: &Geometry,
        visible: impl Fn(&Tile) -> bool,
    ) {
        let vis_mask: Vec<bool> = page.scenery.iter().map(&visible).collect();
        let mut baseline = Vec::with_capacity(self.cur_events.len());
        baseline_runs(&page.scenery, &visible, |ix| baseline.push(ix));
        if let Err(err) = check_main_against_baseline(
            &self.table,
            page.facade,
            &page.scenery,
            &page.pure35,
            &vis_mask,
            &self.cur_events,
            &baseline,
        ) {
            panic!(
                "mixsets_diag main baseline assertion failed (frame={} page={page_idx} facade={}): {err}",
                self.frame_seq, page.facade
            );
        }
        self.main_pages_checked += 1;
        self.assertions_passed += 1;
    }

    pub(super) fn end_frame(&mut self) {
        let _ = self.writer.flush();
        self.write_summary();
    }

    fn write_and_accumulate(&mut self, ev: &DrawEvent) {
        let indices = (ev.range.end - ev.range.start) as u64;
        writeln!(
            self.writer,
            "{},{},{},{},{},{},{:.4},{},{},{},{},{},{},{},{},{},{},{},{},{},{:#018x},{},{},{},{},{},{},{}",
            self.frame_seq,
            self.period,
            u8::from(self.table.night_only),
            self.table.samples,
            u8::from(self.map),
            u8::from(self.preview),
            self.detail_range,
            u8::from(self.economy),
            u8::from(self.rays),
            ev.pass.as_str(),
            ev.page,
            u8::from(ev.facade),
            ev.clip_mode.as_str(),
            ev.route.as_str(),
            ev.pso.role.as_str(),
            ev.pso.vs,
            ev.pso.fs,
            ev.pso.module,
            ev.pso.samples,
            ev.pso.label,
            ev.pso.handle,
            u8::from(ev.pso_changed),
            u8::from(ev.mid_page_switch),
            ev.draw_ord,
            ev.range.start,
            ev.range.end,
            indices,
            indices / 3,
        )
        .unwrap();

        let key = SummaryKey {
            pass: ev.pass,
            page: ev.page,
            facade: ev.facade,
            clip_mode: ev.clip_mode,
            route: ev.route,
            pso: ev.pso,
        };
        let acc = self.summary.entry(key).or_insert_with(|| SummaryAcc {
            min_start: u32::MAX,
            ..Default::default()
        });
        acc.draws += 1;
        acc.pso_switches += u64::from(ev.pso_changed);
        acc.mid_page_switches += u64::from(ev.mid_page_switch);
        acc.indices += indices;
        acc.min_start = acc.min_start.min(ev.range.start);
        acc.max_end = acc.max_end.max(ev.range.end);
    }

    fn write_summary(&self) {
        let sum_path = sibling_path(&self.out_path, ".summary.csv");
        if let Ok(file) = File::create(&sum_path) {
            let mut w = BufWriter::new(file);
            let _ = writeln!(
                w,
                "pass,page,facade,clip_mode,route,pso_role,pso_vs,pso_fs,pso_module,pso_samples,pso_label,pso_handle,draws,pso_switches,mid_page_switches,indices,tris,min_start,max_end"
            );
            for (k, v) in &self.summary {
                let _ = writeln!(
                    w,
                    "{},{},{},{},{},{},{},{},{},{},{},{:#018x},{},{},{},{},{},{},{}",
                    k.pass.as_str(),
                    k.page,
                    u8::from(k.facade),
                    k.clip_mode.as_str(),
                    k.route.as_str(),
                    k.pso.role.as_str(),
                    k.pso.vs,
                    k.pso.fs,
                    k.pso.module,
                    k.pso.samples,
                    k.pso.label,
                    k.pso.handle,
                    v.draws,
                    v.pso_switches,
                    v.mid_page_switches,
                    v.indices,
                    v.indices / 3,
                    v.min_start,
                    v.max_end,
                );
            }
            let _ = w.flush();
        }
        let chk_path = sibling_path(&self.out_path, ".checks.csv");
        if let Ok(file) = File::create(&chk_path) {
            let mut w = BufWriter::new(file);
            let _ = writeln!(
                w,
                "frames,night_only,samples,has_mixed_pure35,main_pages_checked,mirror_pages_checked,assertions_passed"
            );
            let _ = writeln!(
                w,
                "{},{},{},{},{},{},{}",
                self.frame_seq,
                u8::from(self.table.night_only),
                self.table.samples,
                u8::from(self.table.pure35_main.is_some()),
                self.main_pages_checked,
                self.mirror_pages_checked,
                self.assertions_passed,
            );
            let _ = w.flush();
        }
    }
}

impl Drop for Diag {
    fn drop(&mut self) {
        let _ = self.writer.flush();
        self.write_summary();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::super::mixsets;
    use crate::world::{lighting::Bake, survey::MirrorFlags, Mesh, Vertex};
    use glam::{Mat4, Quat, Vec3, Vec4};

    fn sim_main_events(
        table: &PsoTable,
        page_idx: usize,
        facade: bool,
        tiles: &[Tile],
        pure35: &[bool],
        vis_mask: &[bool],
    ) -> Vec<DrawEvent> {
        let has_p35 = !facade && pure35.iter().any(|&v| v);
        let mut out = Vec::new();
        if !facade && table.pure35_main.is_some() {
            let mut bound_pure = false;
            let mut first = true;
            mixsets::runs(
                tiles,
                pure35,
                |t| vis_mask[t.id],
                |is_pure, ix| {
                    let switched = is_pure != bound_pure;
                    if switched {
                        bound_pure = is_pure;
                    }
                    let pso = table.expected_main(false, is_pure);
                    out.push(DrawEvent {
                        pass: PassKind::Main,
                        page: page_idx,
                        facade: false,
                        clip_mode: ClipMode::Main,
                        route: classify_route(false, has_p35, is_pure),
                        pso,
                        pso_changed: switched || first,
                        mid_page_switch: switched,
                        draw_ord: out.len(),
                        range: ix,
                    });
                    first = false;
                },
            );
        } else {
            let mut first = true;
            baseline_runs(
                tiles,
                |t| vis_mask[t.id],
                |ix| {
                    let pso = table.expected_main(facade, false);
                    out.push(DrawEvent {
                        pass: PassKind::Main,
                        page: page_idx,
                        facade,
                        clip_mode: ClipMode::Main,
                        route: classify_route(facade, has_p35, false),
                        pso,
                        pso_changed: first,
                        mid_page_switch: false,
                        draw_ord: out.len(),
                        range: ix,
                    });
                    first = false;
                },
            );
        }
        out
    }

    fn sim_mirror_events(
        table: &PsoTable,
        page_idx: usize,
        facade: bool,
        tiles: &[Tile],
        flags: &[bool],
        pure35: &[bool],
        vis_mask: &[bool],
    ) -> Vec<DrawEvent> {
        let has_p35 = !facade && pure35.iter().any(|&v| v);
        let use_pure_pipe = !facade && table.pure35_mirror_opaque.is_some();
        let mut out = Vec::new();
        let mut mode: Option<(bool, bool)> = None;
        mixsets::mirror_runs(
            tiles,
            flags,
            if facade { &[] } else { pure35 },
            |t| vis_mask[t.id],
            |dry, pure, ix| {
                let key = (dry, pure && use_pure_pipe);
                let changed = mode != Some(key);
                if changed {
                    mode = Some(key);
                }
                let pso = table.expected_mirror(facade, dry, key.1);
                let ord = out.len();
                out.push(DrawEvent {
                    pass: PassKind::Mirror,
                    page: page_idx,
                    facade,
                    clip_mode: if dry { ClipMode::Dry } else { ClipMode::Clip },
                    route: classify_route(facade, has_p35, key.1),
                    pso,
                    pso_changed: changed,
                    mid_page_switch: ord > 0 && changed,
                    draw_ord: ord,
                    range: ix,
                });
            },
        );
        out
    }

    fn baseline_main(tiles: &[Tile], vis_mask: &[bool]) -> Vec<Range<u32>> {
        let mut out = Vec::new();
        baseline_runs(tiles, |t| vis_mask[t.id], |ix| out.push(ix));
        out
    }

    fn baseline_mirror(tiles: &[Tile], flags: &[bool], vis_mask: &[bool]) -> Vec<(bool, Range<u32>)> {
        let mut out = Vec::new();
        survey::mirror_runs(
            tiles,
            flags,
            |t| vis_mask[t.id],
            |dry, ix| out.push((dry, ix)),
        );
        out
    }

    fn frustum_planes(m: Mat4) -> [Vec4; 4] {
        let r = m.transpose();
        [
            r.w_axis + r.x_axis,
            r.w_axis - r.x_axis,
            r.w_axis + r.y_axis,
            r.w_axis - r.y_axis,
        ]
        .map(|a| a / a.truncate().length().max(1e-5))
    }

    fn sample_mixed_mesh() -> Mesh {
        let mut m = Mesh::default();
        let v = |y: f32, part: f32, info: f32| Vertex {
            p: [100., y, -200.],
            n: [0., 1., 0.],
            paint: [0.5, 0.5, 0.5, info],
            part,
        };
        // Tile 0: reach=inf, y>1, mixed part (3.0 + 3.5) -> dry=true, pure35=false
        m.vertices.extend([v(12., 3.0, 0.), v(12., 3.5, 0.), v(12., 3.5, 0.)]);
        // Tile 1: reach=inf, y<=1, pure 3.5 -> dry=false (y<=1!), pure35=true
        m.vertices.extend([v(0.5, 3.5, 32.25), v(5., 3.5, 32.25), v(5., 3.5, 32.25)]);
        // Tile 2: reach=inf, y>1, pure 3.5 -> dry=true, pure35=true
        m.vertices.extend([v(15., 3.5, 37.25), v(15., 3.5, 37.25), v(15., 3.5, 37.25)]);
        // Tile 3: reach=2500, y>1, pure 3.5 -> dry=false (reach!=inf), pure35=true
        m.vertices.extend([v(20., 3.5, 0.), v(20., 3.5, 0.), v(20., 3.5, 0.)]);
        // Tile 4: reach=5000, y>1, pure 3.5 -> dry=false (reach!=inf), pure35=true
        m.vertices.extend([v(25., 3.5, 1.375), v(25., 3.5, 1.375), v(25., 3.5, 1.375)]);
        m.indices = (0..15).collect();
        let reaches = [f32::INFINITY, f32::INFINITY, f32::INFINITY, 2500., 5000.];
        let centers = [
            Vec3::new(100., 12., -200.),
            Vec3::new(100., 3., -200.),
            Vec3::new(100., 15., -200.),
            Vec3::new(1600., 20., -200.), // drops out under map preview detail_range=0.42 (2500*0.42=1050)
            Vec3::new(2600., 25., -200.), // drops out under detail_range=0.42 (5000*0.42=2100)
        ];
        m.scenery = (0..5)
            .map(|id| Tile {
                id,
                center: centers[id],
                radius: 10.,
                reach: reaches[id],
                far: (id * 3) as u32..((id + 1) * 3) as u32,
            })
            .collect();
        m
    }

    #[test]
    fn cpu_night_and_sunset_disable_pure35_and_match_baseline() {
        assert_eq!(TimeOfDay::Night.bake(), Bake::Night);
        assert_eq!(TimeOfDay::Sunset.bake(), Bake::Night);
        assert_eq!(TimeOfDay::Day.bake(), Bake::Sun(true));
        assert_eq!(TimeOfDay::Dusk.bake(), Bake::Sun(false));
        assert_ne!(TimeOfDay::Day.bake(), Bake::Night);
        assert_ne!(TimeOfDay::Dusk.bake(), Bake::Night);

        let m = sample_mixed_mesh();
        let pure = mixsets::classify_scenery(&m);
        let flags = MirrorFlags::new(&m, false);
        assert_eq!(&*pure, &[false, true, true, true, true]);
        // True MirrorFlags: tile 1 has y=0.5 <= 1.0 -> dry=false despite reach=inf!
        assert_eq!(&*flags.scenery, &[true, false, true, false, false]);

        let night_table = PsoTable::planned(1, true, true);
        assert!(night_table.pure35_main.is_none());
        assert!(night_table.pure35_mirror_opaque.is_none());
        assert!(night_table.pure35_mirror_clipped.is_none());

        for mask in 0u32..(1 << 5) {
            let vis: Vec<bool> = (0..5).map(|i| (mask & (1 << i)) != 0).collect();
            let main_ev = sim_main_events(&night_table, 0, false, &m.scenery, &pure, &vis);
            let main_base = baseline_main(&m.scenery, &vis);
            check_main_against_baseline(
                &night_table,
                false,
                &m.scenery,
                &pure,
                &vis,
                &main_ev,
                &main_base,
            )
            .unwrap();
            assert!(main_ev.iter().all(|e| e.route != RouteKind::Specialized));

            let mir_ev =
                sim_mirror_events(&night_table, 0, false, &m.scenery, &flags.scenery, &pure, &vis);
            let mir_base = baseline_mirror(&m.scenery, &flags.scenery, &vis);
            check_mirror_against_baseline(
                &night_table,
                false,
                &m.scenery,
                &flags.scenery,
                &pure,
                &vis,
                &mir_ev,
                &mir_base,
            )
            .unwrap();
            assert!(mir_ev.iter().all(|e| e.route != RouteKind::Specialized));
        }

        // Bake::Survey (Renderer::new) has night_only=false even if drawing a Night frame:
        // verify it still preserves exact baseline ranges and dry flags.
        let survey_table = PsoTable::planned(1, false, true);
        assert!(survey_table.pure35_main.is_some());
        let vis = vec![false, true, true, true, true];
        let main_ev = sim_main_events(&survey_table, 0, false, &m.scenery, &pure, &vis);
        let main_base = baseline_main(&m.scenery, &vis);
        check_main_against_baseline(
            &survey_table,
            false,
            &m.scenery,
            &pure,
            &vis,
            &main_ev,
            &main_base,
        )
        .unwrap();
        assert_eq!(main_ev.len(), 1);
        assert_eq!(main_ev[0].route, RouteKind::Specialized);
    }

    #[test]
    fn cpu_msaa_1x_vs_4x_pso_identities_and_switches() {
        let m = sample_mixed_mesh();
        let pure = mixsets::classify_scenery(&m);
        let flags = MirrorFlags::new(&m, false);

        let t1 = PsoTable::planned(1, false, true);
        let t4 = PsoTable::planned(4, false, true);

        // Identical labels on city0 and pure35, distinct handles!
        for t in [&t1, &t4] {
            let p_main = t.pure35_main.unwrap();
            let p_op = t.pure35_mirror_opaque.unwrap();
            let p_cl = t.pure35_mirror_clipped.unwrap();
            assert_eq!(t.city0_main.label, "settlement_vs");
            assert_eq!(p_main.label, "settlement_vs");
            assert_eq!(p_op.label, "settlement_vs");
            assert_eq!(p_cl.label, "settlement_vs");
            assert_ne!(p_main.handle, t.city0_main.handle);
            assert_ne!(p_cl.handle, t.city0_mirror_clipped.handle);
            assert_ne!(p_main.handle, t.city1_main.handle);
        }

        // 1x: opaque mirror shares main handle (2 new PSOs); 4x: distinct 1x opaque mirror (3 new PSOs).
        assert_eq!(
            t1.pure35_mirror_opaque.unwrap().handle,
            t1.pure35_main.unwrap().handle
        );
        assert_ne!(
            t1.pure35_mirror_clipped.unwrap().handle,
            t1.pure35_main.unwrap().handle
        );
        assert_ne!(
            t4.pure35_mirror_opaque.unwrap().handle,
            t4.pure35_main.unwrap().handle
        );
        assert_eq!(t4.pure35_main.unwrap().samples, 4);
        assert_eq!(t4.pure35_mirror_opaque.unwrap().samples, 1);
        assert_eq!(t4.pure35_mirror_clipped.unwrap().samples, 1);

        // Run both 1x and 4x across a visibility mask that triggers dry+clip+mixed+specialized:
        // tile 0 (mixed, dry), tile 1 (pure, clip y<=1), tile 2 (pure, dry), tile 3 (pure, clip reach!=inf)
        let vis = vec![true, true, true, true, false];
        for t in [&t1, &t4] {
            let main_ev = sim_main_events(t, 0, false, &m.scenery, &pure, &vis);
            let main_base = baseline_main(&m.scenery, &vis);
            check_main_against_baseline(t, false, &m.scenery, &pure, &vis, &main_ev, &main_base)
                .unwrap();
            // All 4 tiles contiguous -> 1 merged main run, tile 0 is mixed -> whole run falls back!
            assert_eq!(main_ev.len(), 1);
            assert_eq!(main_ev[0].route, RouteKind::GenericFallback);
            assert_eq!(main_ev[0].pso.samples, t.samples);

            let mir_ev = sim_mirror_events(t, 0, false, &m.scenery, &flags.scenery, &pure, &vis);
            let mir_base = baseline_mirror(&m.scenery, &flags.scenery, &vis);
            check_mirror_against_baseline(
                t,
                false,
                &m.scenery,
                &flags.scenery,
                &pure,
                &vis,
                &mir_ev,
                &mir_base,
            )
            .unwrap();
            // Mirror splits ONLY along existing dry/clip transitions (true, false, true, false):
            // draw 0: tile 0 (dry, mixed -> generic_fallback)
            // draw 1: tile 1 (clip y<=1, pure -> specialized mirror_page_fs)
            // draw 2: tile 2 (dry, pure -> specialized page_fs)
            // draw 3: tile 3 (clip reach!=inf, pure -> specialized mirror_page_fs)
            assert_eq!(mir_ev.len(), 4);
            assert_eq!(mir_ev[0].route, RouteKind::GenericFallback);
            assert_eq!(mir_ev[1].route, RouteKind::Specialized);
            assert_eq!(mir_ev[1].pso.fs, "mirror_page_fs");
            assert_eq!(mir_ev[2].route, RouteKind::Specialized);
            assert_eq!(mir_ev[2].pso.fs, "page_fs");
            assert_eq!(mir_ev[3].route, RouteKind::Specialized);
            assert_eq!(mir_ev[3].pso.fs, "mirror_page_fs");
            assert!(mir_ev.iter().all(|e| e.pso.samples == 1));
        }
    }

    #[test]
    fn cpu_map_preview_and_settled_detail_range_match_baseline() {
        let m = sample_mixed_mesh();
        let pure = mixsets::classify_scenery(&m);
        let flags = MirrorFlags::new(&m, false);
        let table = PsoTable::planned(1, false, true);
        let origin = Vec3::new(0., 200., -200.);

        // Test drag preview at 30°, 60°, 90° FOV and settled map (preview=false).
        for &(preview, fov_deg) in &[(true, 30.0f32), (true, 60.0), (true, 90.0), (false, 60.0)] {
            let map_fov = fov_deg.to_radians();
            let detail_range = if preview {
                (0.42 * (1.0472 / map_fov)).clamp(0.42, 1.0)
            } else {
                1.0
            };
            let quality = super::super::SceneQuality::resolve(false, preview, true);
            let mirror_mix = quality.mirror(TimeOfDay::Day, origin.y);
            if preview {
                assert_eq!(mirror_mix, 0.0, "map drag preview must disable mirror pass");
            } else {
                assert!(mirror_mix > 0.0, "settled low-altitude map keeps mirror pass");
            }

            let vis: Vec<bool> = m
                .scenery
                .iter()
                .map(|t| {
                    (t.center - origin).length_squared()
                        <= (t.reach * detail_range + t.radius).powi(2)
                })
                .collect();
            // At preview 60° (detail_range=0.42): tiles 3 (d=1600 > 1060) & 4 (d=2600 > 2110) cull out!
            if preview && (fov_deg - 60.0).abs() < 0.1 {
                assert_eq!(vis, vec![true, true, true, false, false]);
            }
            if !preview {
                assert_eq!(vis, vec![true, true, true, true, true]);
            }

            let main_ev = sim_main_events(&table, 0, false, &m.scenery, &pure, &vis);
            let main_base = baseline_main(&m.scenery, &vis);
            check_main_against_baseline(
                &table,
                false,
                &m.scenery,
                &pure,
                &vis,
                &main_ev,
                &main_base,
            )
            .unwrap();

            if mirror_mix > 0.0 {
                let mir_vis: Vec<bool> = m
                    .scenery
                    .iter()
                    .map(|t| {
                        (t.center - origin).length_squared()
                            <= (t.reach * 0.18 + t.radius).powi(2)
                    })
                    .collect();
                let mir_ev = sim_mirror_events(
                    &table,
                    0,
                    false,
                    &m.scenery,
                    &flags.scenery,
                    &pure,
                    &mir_vis,
                );
                let mir_base = baseline_mirror(&m.scenery, &flags.scenery, &mir_vis);
                check_mirror_against_baseline(
                    &table,
                    false,
                    &m.scenery,
                    &flags.scenery,
                    &pure,
                    &mir_vis,
                    &mir_ev,
                    &mir_base,
                )
                .unwrap();
            }
        }
    }

    #[test]
    fn cpu_negative_controls_catch_split_reorder_wrong_dry_and_wrong_pso() {
        let m = sample_mixed_mesh();
        let pure = mixsets::classify_scenery(&m);
        let flags = MirrorFlags::new(&m, false);
        let table = PsoTable::planned(1, false, true);

        let vis = vec![false, true, true, true, false];
        let main_ev = sim_main_events(&table, 0, false, &m.scenery, &pure, &vis);
        let main_base = baseline_main(&m.scenery, &vis);
        assert_eq!(main_ev.len(), 1);
        check_main_against_baseline(&table, false, &m.scenery, &pure, &vis, &main_ev, &main_base)
            .unwrap();

        // Fault 1: D3-style split of one contiguous run into two draws -> MUST fail!
        let mut split_ev = vec![main_ev[0].clone(), main_ev[0].clone()];
        split_ev[0].range = 3..6;
        split_ev[1].range = 6..12;
        assert!(check_main_against_baseline(
            &table,
            false,
            &m.scenery,
            &pure,
            &vis,
            &split_ev,
            &main_base
        )
        .is_err());

        // Fault 2: Reorder two runs -> MUST fail!
        let vis_gap = vec![true, false, true, false, false];
        let mut gap_ev = sim_main_events(&table, 0, false, &m.scenery, &pure, &vis_gap);
        let gap_base = baseline_main(&m.scenery, &vis_gap);
        assert_eq!(gap_ev.len(), 2);
        gap_ev.swap(0, 1);
        assert!(check_main_against_baseline(
            &table,
            false,
            &m.scenery,
            &pure,
            &vis_gap,
            &gap_ev,
            &gap_base
        )
        .is_err());

        // Fault 3: Claim specialized while binding city0_main handle (identical label!) -> MUST fail!
        let mut wrong_pso = main_ev.clone();
        wrong_pso[0].pso = table.city0_main;
        assert!(check_main_against_baseline(
            &table,
            false,
            &m.scenery,
            &pure,
            &vis,
            &wrong_pso,
            &main_base
        )
        .is_err());

        // Fault 4: Route a mixed tile (tile 0) to specialized -> MUST fail!
        let vis_mix = vec![true, true, false, false, false];
        let mut bad_route = sim_main_events(&table, 0, false, &m.scenery, &pure, &vis_mix);
        let mix_base = baseline_main(&m.scenery, &vis_mix);
        bad_route[0].route = RouteKind::Specialized;
        bad_route[0].pso = table.pure35_main.unwrap();
        assert!(check_main_against_baseline(
            &table,
            false,
            &m.scenery,
            &pure,
            &vis_mix,
            &bad_route,
            &mix_base
        )
        .is_err());

        // Fault 5: Flip dry/clip flag in mirror pass -> MUST fail!
        let mut mir_ev = sim_mirror_events(&table, 0, false, &m.scenery, &flags.scenery, &pure, &vis);
        let mir_base = baseline_mirror(&m.scenery, &flags.scenery, &vis);
        assert!(mir_ev.len() >= 2);
        mir_ev[0].clip_mode = ClipMode::Dry;
        assert!(check_mirror_against_baseline(
            &table,
            false,
            &m.scenery,
            &flags.scenery,
            &pure,
            &vis,
            &mir_ev,
            &mir_base
        )
        .is_err());
    }

    #[cfg(all(
        not(any(target_os = "ios", target_os = "visionos")),
        not(feature = "survey143")
    ))]
    #[test]
    fn cpu_real_settlement_true_mirror_flags_and_views_match_baseline() {
        let m = crate::world::map_settlements(true, Bake::Survey, Some(127));
        let pure = mixsets::classify_scenery(&m);
        let flags = MirrorFlags::new(&m, false);
        assert_eq!(pure.len(), m.scenery.len());
        assert_eq!(flags.scenery.len(), m.scenery.len());
        assert!(m.scenery.iter().enumerate().all(|(i, t)| t.id == i));

        // Verify true MirrorFlags invariant: finite-reach tiles on mixed page are ALWAYS clipped.
        for (t, &dry) in m.scenery.iter().zip(flags.scenery.iter()) {
            if t.reach != f32::INFINITY {
                assert!(!dry, "finite-reach mixed tile {} must stay clipped", t.id);
            }
        }

        let table1 = PsoTable::planned(1, false, true);
        let table4 = PsoTable::planned(4, false, true);
        let table_n = PsoTable::planned(1, true, true);
        let aspect = 1536.0f32 / 1081.0;

        // Exact views.csv poses (01..08)
        let views: [(&str, [f32; 3], f32, f32, f32, f32, f32); 8] = [
            ("01-forest", [-2700., 762., -7000.], 115., 20., 14., 24., 60.),
            ("02-rock", [-3400., 785., -8200.], 115., 20., 14., 24., 60.),
            ("03-city", [2100., 256., -4400.], 195., 0., 14., 24., 60.),
            ("04-harbor", [300., 40., -3000.], 90., 0., 6., 24., 60.),
            ("05-lake", [2050., 45., -3200.], 90., 0., 6., 24., 60.),
            ("06-turn", [600., 300., -6600.], 150., -26., 12., 24., 60.),
            ("07-bay", [1300., 60., -6600.], 165., 0., 6., 24., 60.),
            ("08-climb", [2440., 460., -3600.], 180., 0., 25., 24., 60.),
        ];

        for &(name, pos, heading_d, yaw_d, pitch_d, dist, fov_d) in &views {
            let p = Vec3::from_array(pos);
            let cam = Quat::from_rotation_y(-(heading_d + yaw_d).to_radians())
                * Quat::from_rotation_x(-pitch_d.to_radians());
            let eye = cam * Vec3::Z * dist;
            let vp = Mat4::perspective_infinite_reverse_rh(fov_d.to_radians(), aspect, 0.55)
                * Mat4::look_at_rh(eye, Vec3::ZERO, Vec3::Y);
            let main_planes = frustum_planes(vp);
            let reflect =
                Mat4::from_translation(Vec3::Y * (-2. * p.y)) * Mat4::from_scale(Vec3::new(1., -1., 1.));
            let refl_planes = frustum_planes(vp * reflect);

            let vis_main: Vec<bool> = m
                .scenery
                .iter()
                .map(|t| {
                    let c = (t.center - p).extend(1.);
                    main_planes.iter().all(|pl| pl.dot(c) >= -t.radius)
                        && (t.center - p - eye).length_squared() <= (t.reach + t.radius).powi(2)
                })
                .collect();
            let vis_mir: Vec<bool> = m
                .scenery
                .iter()
                .map(|t| {
                    let c = (t.center - p).extend(1.);
                    refl_planes.iter().all(|pl| pl.dot(c) >= -t.radius)
                        && (t.center - p - eye).length_squared()
                            <= (t.reach * 0.18 + t.radius).powi(2)
                })
                .collect();

            let main_base = baseline_main(&m.scenery, &vis_main);
            let mir_base = baseline_mirror(&m.scenery, &flags.scenery, &vis_mir);

            for t in [&table1, &table4, &table_n] {
                let main_ev = sim_main_events(t, 0, false, &m.scenery, &pure, &vis_main);
                check_main_against_baseline(t, false, &m.scenery, &pure, &vis_main, &main_ev, &main_base)
                    .unwrap_or_else(|e| panic!("{name} main failed: {e}"));

                let mir_ev = sim_mirror_events(
                    t,
                    0,
                    false,
                    &m.scenery,
                    &flags.scenery,
                    &pure,
                    &vis_mir,
                );
                check_mirror_against_baseline(
                    t,
                    false,
                    &m.scenery,
                    &flags.scenery,
                    &pure,
                    &vis_mir,
                    &mir_ev,
                    &mir_base,
                )
                .unwrap_or_else(|e| panic!("{name} mirror failed: {e}"));

                if t.night_only {
                    assert!(main_ev.iter().all(|e| e.route != RouteKind::Specialized));
                    assert!(mir_ev.iter().all(|e| e.route != RouteKind::Specialized));
                } else if t.samples == 1 && (name == "03-city" || name == "08-climb") {
                    let spec_main_draws = main_ev
                        .iter()
                        .filter(|e| e.route == RouteKind::Specialized)
                        .count();
                    let spec_main_tris: u64 = main_ev
                        .iter()
                        .filter(|e| e.route == RouteKind::Specialized)
                        .map(|e| (e.range.end - e.range.start) as u64 / 3)
                        .sum();
                    let spec_mir_dry = mir_ev
                        .iter()
                        .filter(|e| e.route == RouteKind::Specialized && e.clip_mode == ClipMode::Dry)
                        .count();
                    let spec_mir_clip = mir_ev
                        .iter()
                        .filter(|e| e.route == RouteKind::Specialized && e.clip_mode == ClipMode::Clip)
                        .count();
                    assert!(
                        spec_main_draws > 0 && spec_main_tris > 500_000,
                        "{name}: expected specialized main draws, got draws={spec_main_draws} tris={spec_main_tris}"
                    );
                    eprintln!(
                        "REAL {name}: main_draws={} (spec={}, spec_tris={}) | mirror_draws={} (spec_dry={}, spec_clip={})",
                        main_ev.len(),
                        spec_main_draws,
                        spec_main_tris,
                        mir_ev.len(),
                        spec_mir_dry,
                        spec_mir_clip
                    );
                }
            }

            // Also verify map drag preview (detail_range = 0.42) on 03-city
            if name == "03-city" {
                let vis_map: Vec<bool> = m
                    .scenery
                    .iter()
                    .map(|t| {
                        let c = (t.center - p).extend(1.);
                        main_planes.iter().all(|pl| pl.dot(c) >= -t.radius)
                            && (t.center - p - eye).length_squared()
                                <= (t.reach * 0.42 + t.radius).powi(2)
                    })
                    .collect();
                let map_base = baseline_main(&m.scenery, &vis_map);
                let map_ev = sim_main_events(&table1, 0, false, &m.scenery, &pure, &vis_map);
                check_main_against_baseline(
                    &table1,
                    false,
                    &m.scenery,
                    &pure,
                    &vis_map,
                    &map_ev,
                    &map_base,
                )
                .unwrap();
            }
        }
    }
}
