//! Optional sibling module of the independent V1 mirror_parent.rs only.
//! The two lists must come from actual A and Observe submissions.
use super::super::mirror_parent::{Covered, Draw, Upload, View};
use super::audit::{Check, Parent, Proof, Run, Snapshot};
use crate::world::Tile;
use std::collections::BTreeMap;
pub struct Record {
    pub(super) proof: Proof,
    pub(super) uploads: BTreeMap<usize, Upload>,
}

pub fn snapshot(c: Covered<'_>) -> Check<(Snapshot, View)> {
    let e = c.epoch;
    let stamp = Snapshot {
        serial: e.serial,
        content: e.scene,
        material: e.material,
        lighting: e.light,
        cover_generation: e.terrain,
        water: e.water,
        cutoff: c.cutoff.to_bits(),
        eye: c.local_eye.to_array().map(f32::to_bits),
        size: c.size,
        reflected_vp: c.rev.map(f32::to_bits),
        origin: c.origin.map(f32::to_bits),
        rects: c.encoded.iter().map(|r| r.map(f32::to_bits)).collect(),
        mask_active: c.mask_enabled && c.all_groups,
    };
    let view = View::new(c).ok_or("invalid or incomplete reflected view")?;
    Ok((stamp, view))
}

#[derive(Default)]
pub struct Ledger {
    parents: Vec<Parent>,
    proposed: Vec<Parent>,
    calls: Vec<Run>,
    uploads: BTreeMap<usize, Upload>,
    rejected: bool,
}
impl Ledger {
    // Feed the Observe visitor (full original emission) in page order.
    pub fn observe(&mut self, u: Upload, tiles: &[Tile], dry: &[bool], d: Draw) -> Check<()> {
        if self.rejected {
            return Err("mirror ledger already failed");
        }
        self.rejected = true;
        if !(1..=22).contains(&u.page)
            || u.vertices == 0
            || u.indices == 0
            || u.generation == 0
            || self.uploads.insert(u.page, u).is_some_and(|old| old != u)
            || (u.page == 3 && d.proposal)
            || (!d.proposal && d.covered != 0)
            || !d.submit
            || d.parents.is_empty()
            || d.parents.end > tiles.len()
            || tiles.len() != dry.len()
            || d.covered > d.parents.len()
        {
            return Err("missing mirror parent or observe draw");
        }
        let draw = Run {
            page: u.page,
            upload: u.generation,
            dry: d.dry,
            ix: d.ix,
        };
        let mut cursor = draw.ix.start;
        for tile in d.parents {
            let ix = tiles[tile].far.clone();
            if ix.is_empty() || ix.start != cursor || ix.end > draw.ix.end || dry[tile] != draw.dry
            {
                return Err("unmatched parent or clip switch");
            }
            cursor = ix.end;
            let p = Parent {
                tile,
                draw: Run { ix, ..draw.clone() },
            };
            if d.proposal {
                self.proposed.push(p.clone())
            }
            self.parents.push(p);
        }
        if cursor != draw.ix.end {
            return Err("truncated mirror run");
        }
        self.calls.push(draw);
        self.rejected = false;
        Ok(())
    }
    pub fn join(
        self,
        a: &[Run],
        observed: &[Run],
        stamp: Snapshot,
        other: &Snapshot,
    ) -> Check<Record> {
        if self.rejected || self.calls != a || &stamp != other {
            return Err("different reference calls or view");
        }
        Ok(Record {
            proof: Proof::new(stamp, self.parents, a, &self.proposed, observed)?,
            uploads: self.uploads,
        })
    }
}
