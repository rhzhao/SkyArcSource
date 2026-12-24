//! Independent J05-R3-01 mirror witness. All ranges are element offsets.
//! Original parents come from the mirror selector BEFORE planning. A and the
//! proposal supply their actual submitted runs independently, in call order.
use std::ops::Range;
pub type Check<T> = Result<T, &'static str>;
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Snapshot {
    pub serial: u32,
    pub content: u64,
    pub lighting: u64,
    pub material: u64,
    pub cover_generation: u64,
    pub water: u64,
    pub eye: [u32; 3],
    pub cutoff: u32,
    pub size: [u32; 2],
    pub reflected_vp: [u32; 16],
    pub origin: [u32; 4],
    pub rects: Vec<[u32; 4]>,
    pub mask_active: bool,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Run {
    pub page: usize,
    pub upload: u64,
    pub dry: bool,
    pub ix: Range<u32>,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Parent {
    pub tile: usize,
    pub draw: Run,
}
#[derive(Clone, Debug)]
pub struct Proof {
    pub(super) stamp: Snapshot,
    pub(super) parents: Vec<Parent>,
    pub(super) skipped: Vec<bool>,
    pub(super) original: Vec<Run>,
    pub(super) kept: Vec<Run>,
}
impl Proof {
    pub fn new(
        stamp: Snapshot,
        parents: Vec<Parent>,
        a: &[Run],
        proposed: &[Parent],
        submitted: &[Run],
    ) -> Check<Self> {
        let [w, h] = stamp.size;
        if !stamp.mask_active
            || stamp.serial == 0
            || stamp.content == 0
            || stamp.material == 0
            || stamp.lighting == 0
            || stamp.cover_generation == 0
            || stamp.water == 0
            || stamp.rects.is_empty()
            // 221c scene.rs uses +infinity for a clear atmosphere.
            || !(f32::from_bits(stamp.cutoff)>0.)
            || stamp.eye.iter().any(|&v| !f32::from_bits(v).is_finite())
            || !(2..=1536).contains(&w)
            || !(1..=1536).contains(&h)
            || stamp
                .reflected_vp
                .iter()
                .chain(&stamp.origin)
                .any(|&x| !f32::from_bits(x).is_finite())
            || stamp.reflected_vp.iter().all(|&x| f32::from_bits(x) == 0.)
            || stamp.rects.iter().any(|r| {
                let x = r.map(f32::from_bits);
                !x.iter().all(|f| f.is_finite() && f.abs() <= 1.) || x[0] >= x[2] || x[1] >= x[3]
            })
            || parents.len() > 8189
            || proposed.is_empty()
        {
            return Err("missing current mirror selection, mask or proposal");
        }
        let mut original: Vec<Run> = Vec::new();
        let mut kept = Vec::new();
        let mut skipped = Vec::new();
        let mut left = proposed.iter().peekable();
        for (i, p) in parents.iter().enumerate() {
            let r = &p.draw;
            if r.page == 0
                || r.page > 22
                || r.upload == 0
                || r.ix.is_empty()
                || r.ix.start % 3 != 0
                || r.ix.end % 3 != 0
            {
                return Err("invalid compact parent");
            }
            if i > 0 {
                let prev = &parents[i - 1];
                if (prev.draw.page, prev.tile) >= (r.page, p.tile)
                    || (prev.draw.page == r.page
                        && (prev.draw.upload != r.upload || prev.draw.ix.end > r.ix.start))
                {
                    return Err("mixed uploads or parent order");
                }
            }
            let omit = left.peek() == Some(&p);
            if omit {
                if r.page == 3 {
                    return Err("short page remains intact");
                }
                left.next();
            }
            if let Some(last) = original.last_mut() {
                if last.page == r.page && last.dry == r.dry && last.ix.end == r.ix.start {
                    if skipped.last() != Some(&omit) {
                        return Err("partial original run");
                    }
                    last.ix.end = r.ix.end;
                    skipped.push(omit);
                    if !omit {
                        *kept.last_mut().ok_or("lost kept run")? = last.clone();
                    }
                    continue;
                }
            }
            original.push(r.clone());
            skipped.push(omit);
            if !omit {
                kept.push(r.clone())
            }
        }
        if original != a || kept != submitted || left.next().is_some() {
            return Err("mirror submission differs from whole-run proposal");
        }
        Ok(Self {
            stamp,
            parents,
            skipped,
            original,
            kept,
        })
    }
    pub fn verify(self, now: &Snapshot, words: &[u64], a: &[u8], candidate: &[u8]) -> Check<usize> {
        let n = self.parents.len();
        if now != &self.stamp || words.len() != n + 2 || words[0] != 1 || words[n + 1] != 2 {
            return Err("stale mirror or incomplete batch");
        }
        let pixels = now.size[0] as usize * now.size[1] as usize;
        if a.len() != pixels * 4 || candidate.len() != a.len() || a != candidate {
            return Err("different offscreen BGRA, including alpha");
        }
        let mut positives = 0;
        for ((p, &omit), &hits) in self.parents.iter().zip(&self.skipped).zip(&words[1..n + 1]) {
            if hits > pixels as u64 * (p.draw.ix.len() / 3) as u64 || (omit && hits != 0) {
                return Err("mirror winner or invalid sample count");
            }
            positives += usize::from(!omit && hits != 0);
        }
        if positives == 0 {
            return Err("no retained indexed mirror positive");
        }
        Ok(self.skipped.into_iter().filter(|x| *x).count())
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn example() -> (Snapshot, Vec<Parent>, Vec<Run>) {
        let a = Run {
            page: 1,
            upload: 8,
            dry: true,
            ix: 0..6,
        };
        let b = Run {
            dry: false,
            ix: 6..9,
            ..a.clone()
        };
        let parents = vec![
            Parent {
                tile: 2,
                draw: Run {
                    ix: 0..3,
                    ..a.clone()
                },
            },
            Parent {
                tile: 3,
                draw: Run {
                    ix: 3..6,
                    ..a.clone()
                },
            },
            Parent {
                tile: 4,
                draw: b.clone(),
            },
        ];
        (
            Snapshot {
                serial: 250,
                content: 3,
                lighting: 4,
                material: 5,
                cover_generation: 6,
                water: 7,
                eye: [0; 3],
                cutoff: 1000f32.to_bits(),
                size: [2, 1],
                reflected_vp: [1f32.to_bits(); 16],
                origin: [0; 4],
                rects: vec![[-1., -1., 0., 1.].map(f32::to_bits)],
                mask_active: true,
            },
            parents,
            vec![a, b],
        )
    }
    #[test]
    fn full_original_sequence() {
        let (s, p, r) = example();
        let make = |proposal: &[Parent], kept: &[Run]| {
            Proof::new(s.clone(), p.clone(), &r, proposal, kept)
        };
        assert!(make(&p[..1], &r[1..]).is_err());
        assert!(make(&p[..2], &r).is_err());
        assert!(make(&[p[1].clone(), p[0].clone()], &r[1..]).is_err());
        let pass = make(&p[..2], &r[1..]).unwrap();
        assert_eq!(pass.verify(&s, &[1, 0, 0, 1, 2], &[0; 8], &[0; 8]), Ok(2));
    }
    #[test]
    fn clear_atmosphere() {
        let (mut s, p, r) = example();
        for cutoff in [f32::NAN, f32::NEG_INFINITY, 0., -1., f32::INFINITY, 500.] {
            s.cutoff = cutoff.to_bits();
            assert_eq!(
                Proof::new(s.clone(), p.clone(), &r, &p[..2], &r[1..]).is_ok(),
                cutoff > 0.
            );
        }
    }
    #[test]
    fn stale_and_hole() {
        let (s, p, r) = example();
        let make = || Proof::new(s.clone(), p.clone(), &r, &p[..2], &r[1..]).unwrap();
        for m in [
            vec![1, 0, 0, 0, 2],
            vec![1, 0, 1, 1, 2],
            vec![1, 0, 0, 1],
            vec![0, 0, 0, 1, 2],
        ] {
            assert!(make().verify(&s, &m, &[0; 8], &[0; 8]).is_err());
        }
        let mut other = s.clone();
        other.rects.clear();
        assert!(make()
            .verify(&other, &[1, 0, 0, 1, 2], &[0; 8], &[0; 8])
            .is_err());
        let mut bytes = [0; 8];
        bytes[7] = 1;
        assert!(make()
            .verify(&s, &[1, 0, 0, 1, 2], &[0; 8], &bytes)
            .is_err());
        assert!(make()
            .verify(&s, &[1, 0, 0, 1, 2], &[0; 4], &[0; 4])
            .is_err());
    }
}
