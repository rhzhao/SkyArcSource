//! Immutable facade-page proof. No screen-space, visibility or lighting cache.
//! CPU-only. No accessible flags without world, page and command evidence.
#[cfg(not(test))]
compile_error!("R8 is an offline publication model only");
use crate::world::{Tile, Vertex};
use std::ops::Range;

use std::sync::atomic::{AtomicU64, Ordering};

// 0 is permanently invalid. Never wrap the counter or use buffer addresses.
static NEXT: AtomicU64 = AtomicU64::new(1);
pub(super) fn generation() -> u64 {
    NEXT.try_update(Ordering::Relaxed, Ordering::Relaxed, |v| v.checked_add(1))
        .unwrap_or(0)
}

pub(super) struct Page {
    generation: u64,
    // Ranges identify exactly what was proved, not merely how many tiles.
    ranges: Box<[Range<u32>]>,
    core: Box<[bool]>,
}

fn opaque(v: &Vertex) -> Option<u8> {
    // A strict subset of FacadeVertex::supports. Do not rely on lossy float
    // casts. In particular a fractional mixed-page tag must never pass.
    let k = v.paint[3] as u8;
    if v.part != 3.5
        || v.n != [0.6, -0.8, 0.]
        || v.paint[3].to_bits() != f32::from(k).to_bits()
        || !matches!(k, 0 | 33..=35 | 38..=48 | 53 | 61 | 64..=67)
        || !v.p.iter().chain(&v.paint).all(|x| x.is_finite())
    {
        return None;
    }
    Some(k)
}

impl Page {
    // Build once from the same Mesh that is about to be packed and uploaded.
    // A malformed range invalidates the table before any draws are encoded.
    pub(super) fn build(
        generation: u64,
        vertices: &[Vertex],
        indices: &[u32],
        tiles: &[Tile],
    ) -> Option<Self> {
        if generation == 0 || tiles.is_empty() || vertices.is_empty() || indices.is_empty() {
            return None;
        }
        let mut ranges = Vec::new();
        let mut core = Vec::new();
        ranges.try_reserve_exact(tiles.len()).ok()?;
        core.try_reserve_exact(tiles.len()).ok()?;
        let mut end = 0;
        for (id, tile) in tiles.iter().enumerate() {
            let ix = &tile.far;
            if tile.id != id || ix.start != end || ix.is_empty() || ix.len() % 3 != 0 {
                return None;
            }
            let data = indices.get(ix.start as usize..ix.end as usize)?;
            // Equal material at all three corners matters. E.g. interpolating
            // a triangle with tags 35 and 38 could select reflective 37.
            let mut safe = true;
            for tri in data.chunks_exact(3) {
                let a = vertices.get(tri[0] as usize)?;
                let b = vertices.get(tri[1] as usize)?;
                let c = vertices.get(tri[2] as usize)?;
                if safe {
                    safe = opaque(a).is_some_and(|k| opaque(b) == Some(k) && opaque(c) == Some(k));
                }
            }
            ranges.push(ix.clone());
            core.push(safe);
            end = ix.end;
        }
        if end as usize != indices.len() {
            return None;
        }
        // Only NEW PSO cuts need alignment. Merge consecutive tiles connected
        // by odd boundaries into one capability. Visibility gaps already
        // split A at exactly those offsets and do not change here.
        if vertices.len() <= 65536 {
            let mut first = 0;
            for next in 1..=ranges.len() {
                if next == ranges.len() || ranges[next].start % 2 == 0 {
                    let allowed = core[first..next].iter().all(|&ok| ok);
                    core[first..next].fill(allowed);
                    first = next;
                }
            }
            // A complete all-false proof is a valid ordinary page.
        }
        Some(Self {
            generation,
            ranges: ranges.into_boxed_slice(),
            core: core.into_boxed_slice(),
        })
    }

    pub(super) fn flags_cpu(&self, generation: u64, tiles: &[Tile], count: u32) -> Option<&[bool]> {
        (self.generation == generation
            && generation != 0
            && self.ranges.len() == tiles.len()
            && self.core.len() == tiles.len()
            && self.ranges.last()?.end == count
            && tiles
                .iter()
                .enumerate()
                .all(|(i, t)| t.id == i && t.far == self.ranges[i]))
        .then_some(&self.core)
    }
}

/// CPU submission receipt. Transfer exactly once to the corresponding command.
/// No claim about fragments surviving depth or actual GPU completion.
#[derive(Debug, Default)]
pub(crate) struct Frame {
    pub quality: u8,
    pub library: u8,
    pub companion_sha: &'static str,
    pub visible_tiles: u64,
    pub short_tiles: u64,
    pub visible_triangles: u64,
    pub short_triangles: u64,
    pub runs: u64,
    pub short_runs: u64,
    pub baseline_runs: u64,
    pub pages: u64,
    pub no_table: u64,
    pub hidden_pages: u64,
    pub zero_capability_pages: u64,
}

impl Frame {
    pub(crate) fn counts_valid(&self) -> bool {
        matches!((self.quality, self.library), (1, 2 | 3) | (2, 1..=3))
            && self.companion_sha.len() == 64
            && self.companion_sha.bytes().all(|v| v.is_ascii_hexdigit())
            && self.companion_sha.bytes().any(|v| v != b'0')
            && self.pages > 0
            && self.no_table == 0
            && self.short_tiles > 0
            && self.short_tiles <= self.visible_tiles
            && self.short_triangles > 0
            && self.short_triangles <= self.visible_triangles
            && self.short_runs > 0
            && self.short_runs <= self.runs
            && self.baseline_runs > 0
            && self.baseline_runs <= self.runs
    }

    pub(crate) fn encode(
        &mut self,
        tiles: &[Tile],
        flags: Option<&[bool]>,
        mut visible: impl FnMut(&Tile) -> bool,
        mut draw: impl FnMut(bool, Range<u32>),
    ) {
        let flags = flags.filter(|f| f.len() == tiles.len());
        self.pages += 1;
        let before = self.visible_tiles;
        self.zero_capability_pages += u64::from(flags.is_some_and(|f| !f.contains(&true)));
        let mut pending: Option<(bool, Range<u32>)> = None;
        let mut emit = |short: bool, ix: Range<u32>| {
            let triangles = ix.len() as u64 / 3;
            draw(short, ix);
            self.runs += 1;
            self.short_runs += u64::from(short);
            self.visible_triangles += triangles;
            self.short_triangles += if short { triangles } else { 0 };
        };
        for (i, tile) in tiles.iter().enumerate() {
            if tile.far.is_empty() || !visible(tile) {
                continue;
            }
            let short = flags.is_some_and(|f| f[i]);
            self.visible_tiles += 1;
            self.short_tiles += u64::from(short);
            if let Some((mode, range)) = &mut pending {
                if range.end == tile.far.start {
                    if *mode == short {
                        range.end = tile.far.end;
                        continue;
                    }
                } else {
                    self.baseline_runs += 1;
                }
            } else {
                self.baseline_runs += 1;
            }
            if let Some((mode, range)) = pending.replace((short, tile.far.clone())) {
                emit(mode, range);
            }
        }
        if let Some((mode, range)) = pending {
            emit(mode, range);
        }
        if self.visible_tiles == before {
            self.hidden_pages += 1;
        } else if flags.is_none() {
            self.no_table += 1;
        }
    }
}

use super::route::{bound, Binding, Decision, OrdinaryUse, Permit};
use std::collections::BTreeSet;
use std::sync::{atomic::AtomicBool, Arc};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub(super) struct PageKey {
    pub district: u8,
    pub slot: u32,
    pub upload: u64,
}

// Different authorities supply the immutable city index and the uploaded
// pages. Only a complete, one-to-one ordered join can start a short draw.
pub(super) struct Upload {
    pub world: u64,
    pub table_generation: u64,
    pub key: PageKey,
    pub table: Option<Page>,
    pub tiles: Vec<Tile>,
    pub count: u32,
}

impl Upload {
    // Synthetic frozen-tile replay only. No claim of recomputing geometry.
    #[cfg(test)]
    pub(super) fn fixture(
        world: u64,
        table_generation: u64,
        key: PageKey,
        tiles: Vec<Tile>,
        flags: Vec<bool>,
    ) -> Self {
        assert_eq!(tiles.len(), flags.len());
        let count = tiles.last().unwrap().far.end;
        let ranges = tiles.iter().map(|t| t.far.clone()).collect();
        let table = Some(Page {
            generation: key.upload,
            ranges,
            core: flags.into_boxed_slice(),
        });
        Self {
            world,
            table_generation,
            key,
            table,
            tiles,
            count,
        }
    }
}

pub(super) struct Publication {
    world: u64,
    table: u64,
    serial: u64,
    // Each dependency is explicitly confirmed for this publication.
    // Main, dry, wet, shadows, blocks, BLAS, TLAS, material, hit colors,
    // terrain, lights, leaves, vertex/index buffers, and page table.
    resources: [u64; 14],
    expected: Box<[PageKey]>,
    pages: Box<[Upload]>,
    revoked: AtomicBool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) struct Key {
    pub world: u64,
    pub table: u64,
    pub serial: u64,
    pub command: CommandId,
    pub quality: u8,
    pub binding: Binding,
}

// Command is single-use. Its immutable identity can also be held by the callback.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct CommandId(u64);
pub(super) struct Command(CommandId);
impl Command {
    pub(super) fn id(&self) -> CommandId {
        self.0
    }
    pub(super) fn register(callback_installed: bool) -> Option<Self> {
        if !callback_installed {
            return None;
        }
        let id = generation();
        (id != 0).then_some(Self(CommandId(id)))
    }
}

impl Publication {
    pub(super) fn publish(
        world: u64,
        table: u64,
        resources: [u64; 14],
        sealed: bool,
        expected: &[PageKey],
        pages: Vec<Upload>,
    ) -> Option<Arc<Self>> {
        if !sealed
            || world == 0
            || table == 0
            || expected.is_empty()
            || pages.len() != expected.len()
            || resources.iter().any(|&v| v != world)
        {
            return None;
        }
        let mut slots = BTreeSet::new();
        let mut uploads = BTreeSet::new();
        for (&id, p) in expected.iter().zip(&pages) {
            if p.world != world
                || p.table_generation != table
                || id != p.key
                || id.upload == 0
                || !slots.insert((id.district, id.slot))
                || !uploads.insert(id.upload)
            {
                return None;
            }
            // Never interpret an unknown page as an all-false proof. Validate
            // hidden pages too; do not discover missing data halfway through.
            let proof = p.table.as_ref()?;
            proof.flags_cpu(id.upload, &p.tiles, p.count)?;
        }
        let serial = generation();
        if serial == 0 {
            return None;
        }
        Some(Arc::new(Self {
            world,
            table,
            serial,
            resources,
            expected: expected.into(),
            pages: pages.into_boxed_slice(),
            revoked: AtomicBool::new(false),
        }))
    }

    pub(super) fn revoke(&self) {
        self.revoked.store(true, Ordering::Release);
    }

    // Only return a generation from a live, complete immutable publication.
    // A command serial is not a resource epoch. Equal counts are not proof.
    pub(super) fn epoch(&self) -> Option<(u64, u64)> {
        (self.world != 0
            && self.table != 0
            && self.serial != 0
            && self.pages.len() == self.expected.len()
            && !self.expected.is_empty()
            && self.resources.iter().all(|&v| v == self.world)
            && !self.revoked.load(Ordering::Acquire))
        .then_some((self.world, self.table))
    }

    fn current(&self, k: Key) -> bool {
        self.epoch() == Some(k.binding.resource)
            && self.world == k.world
            && self.table == k.table
            && self.serial == k.serial
            && self.resources.iter().all(|&v| v == self.world)
            && k.command.0 != 0
            && !self.revoked.load(Ordering::Acquire)
    }

    // Build an offline plan, not a partial stream of side effects. Failure
    // anywhere drops the lot and leaves the original full-A draw path.
    pub(super) fn stage(
        self: &Arc<Self>,
        permit: Permit,
        command: Command,
        mut visible: impl FnMut(PageKey, &Tile) -> bool,
    ) -> Option<Plan> {
        let key = Key {
            world: self.world,
            table: self.table,
            serial: self.serial,
            command: command.0,
            quality: permit.quality(),
            binding: permit.binding(),
        };
        if !self.current(key) || !bound(key.binding) {
            return None;
        }
        let mut counts = Frame {
            quality: key.quality,
            library: key.binding.library,
            companion_sha: key.binding.companion_sha,
            ..Frame::default()
        };
        let mut draws = Vec::new();
        for p in self.pages.iter() {
            let flags = p
                .table
                .as_ref()?
                .flags_cpu(p.key.upload, &p.tiles, p.count)?;
            counts.encode(
                &p.tiles,
                Some(flags),
                |t| visible(p.key, t),
                |short, range| draws.push((p.key, short, range)),
            );
        }
        if !self.current(key)
            || !bound(key.binding)
            || !counts.counts_valid()
            || counts.pages != self.expected.len() as u64
        {
            return None;
        }
        Some(Plan {
            key,
            owner: Arc::clone(self),
            counts,
            draws,
        })
    }
}

pub(super) struct Plan {
    key: Key,
    owner: Arc<Publication>,
    counts: Frame,
    draws: Vec<(PageKey, bool, Range<u32>)>,
}
impl Plan {
    pub(super) fn key(&self) -> Key {
        self.key
    }
    pub(super) fn draws(&self) -> &[(PageKey, bool, Range<u32>)] {
        &self.draws
    }
}

// A committed ordinary scene is required even if there is no sidecar.
// Both plans are provisional until submission on that exact publication.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct PlainKey {
    pub command: CommandId,
    serial: u64,
    ordinary: OrdinaryUse,
}
pub(super) struct PlainPlan {
    owner: Arc<Publication>,
    key: PlainKey,
}
impl Publication {
    pub(super) fn choose(
        self: &Arc<Self>,
        ordinary: OrdinaryUse,
        permit: Option<Permit>,
        command: Command,
        visible: impl FnMut(PageKey, &Tile) -> bool,
    ) -> Decision {
        if !ordinary.valid_for(self) {
            return Decision::Reject;
        }
        let key = PlainKey {
            command: command.0,
            serial: self.serial,
            ordinary,
        };
        if let Some(permit) = permit.filter(|p| ordinary.matches(p)) {
            if let Some(plan) = self.stage(permit, command, visible) {
                return Decision::Short(plan);
            }
        }
        // stage may have invoked arbitrary visibility callbacks.
        if !ordinary.valid_for(self) {
            return Decision::Reject;
        }
        Decision::A(PlainPlan {
            owner: Arc::clone(self),
            key,
        })
    }
}

impl PlainPlan {
    pub(super) fn key(&self) -> PlainKey {
        self.key
    }
    pub(super) fn submit(
        self,
        actual: PlainKey,
        current: &Publication,
    ) -> Option<Pending<PlainKey>> {
        if self.key != actual
            || !std::ptr::eq(&*self.owner, current)
            || actual.serial != current.serial
            || !actual.ordinary.valid_for(current)
        {
            return None;
        }
        Some(Pending {
            command: self.key.command,
            owner: self.owner,
            receipt: self.key,
        })
    }
}

pub(super) struct ShortReceipt {
    key: Key,
    counts: Frame,
}

// The command-specific completion owner must retain this slot until the
// matching terminal event. Readback, even a plausible key, is not an event.
#[must_use]
pub(super) struct Pending<T = ShortReceipt> {
    command: CommandId,
    owner: Arc<Publication>,
    receipt: T,
}

impl<T> Pending<T> {
    fn retire(slot: &mut Option<Self>, terminal: CommandId) -> Option<Self> {
        if slot.as_ref()?.command != terminal {
            return None;
        }
        slot.take()
    }
}

impl Pending<PlainKey> {
    pub(super) fn complete_plain(
        slot: &mut Option<Self>,
        terminal: CommandId,
        success: bool,
        readback: Option<(PlainKey, &Publication)>,
    ) -> bool {
        let Some(p) = Self::retire(slot, terminal) else {
            return false;
        };
        success
            && readback.is_some_and(|(actual, current)| {
                p.receipt == actual
                    && std::ptr::eq(&*p.owner, current)
                    && actual.serial == current.serial
                    && actual.ordinary.valid_for(current)
            })
    }
}

impl Pending {
    pub(super) fn submit(plan: Plan, actual: Key, current: &Publication) -> Option<Self> {
        if !std::ptr::eq(&*plan.owner, current)
            || !bound(actual.binding)
            || actual != plan.key
            || !current.current(actual)
            || !plan.owner.current(actual)
            || plan.owner.expected != current.expected
            || plan.counts.pages != current.expected.len() as u64
            || !plan.counts.counts_valid()
            || plan.counts.quality != actual.quality
            || plan.counts.library != actual.binding.library
            || plan.counts.companion_sha != actual.binding.companion_sha
        {
            return None;
        }
        Some(Self {
            command: plan.key.command,
            owner: plan.owner,
            receipt: ShortReceipt {
                key: actual,
                counts: plan.counts,
            },
        })
    }

    pub(super) fn complete(
        slot: &mut Option<Self>,
        terminal: CommandId,
        success: bool,
        readback: Option<(Key, &Publication)>,
    ) -> Option<Frame> {
        let p = Self::retire(slot, terminal)?;
        let (actual, current) = readback?;
        (success
            && p.receipt.key == actual
            && std::ptr::eq(&*p.owner, current)
            && p.owner.current(actual)
            && current.current(actual)
            && p.owner.expected == current.expected
            && bound(actual.binding))
        .then_some(p.receipt.counts)
    }
}
