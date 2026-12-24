//! Independent J05-R3-01 mirror witness. All ranges are element offsets.
//! Original parents come from the mirror selector BEFORE planning. A and the
//! Observe supply actual complete submissions in call order. Neither skips.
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
    pub(super) proposals: Vec<bool>,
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
            || parents.len() > 8188
            || proposed.is_empty()
        {
            return Err("missing current mirror selection, mask or proposal");
        }
        let mut original: Vec<Run> = Vec::new();
        let mut proposals = Vec::new();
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
                    if proposals.last() != Some(&omit) {
                        return Err("partial original run");
                    }
                    last.ix.end = r.ix.end;
                    proposals.push(omit);
                    continue;
                }
            }
            original.push(r.clone());
            proposals.push(omit);
        }
        if original != a || a != submitted || left.next().is_some() {
            return Err("Observe changed original mirror submission");
        }
        Ok(Self {
            stamp,
            parents,
            proposals,
        })
    }
    pub fn verify(self, now: &Snapshot, words: &[u64], a: &[u8], observed: &[u8]) -> Check<usize> {
        // Only proposed parents are counted. Kept parents (including odd u16
        // starts) remain accounted for in the A/Observe submission lists.
        let n = self.proposals.iter().filter(|&&skip| skip).count();
        if now != &self.stamp
            || words.len() != n + 4
            || words[0] != 1
            || words[n + 1..] != [1, 1, 2]
        {
            return Err("stale mirror, missing indexed dry/wet controls or incomplete batch");
        }
        let pixels = now.size[0] as usize * now.size[1] as usize;
        if a.len() != pixels * 4 || observed.len() != a.len() || a != observed {
            return Err("different offscreen BGRA, including alpha");
        }
        if words[1..=n].iter().any(|&hits| hits != 0) {
            return Err("mirror winner");
        }
        Ok(n)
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
        assert!(make(&p[..1], &r).is_err());
        assert!(make(&p[..2], &r[1..]).is_err());
        assert!(make(&[p[1].clone(), p[0].clone()], &r).is_err());
        let pass = make(&p[..2], &r).unwrap();
        assert_eq!(
            pass.verify(&s, &[1, 0, 0, 1, 1, 2], &[0; 8], &[0; 8]),
            Ok(2)
        );
    }
    #[test]
    fn retained_short_never_needs_a_widened_buffer() {
        for start in [44313, 48639] {
            let (s, mut p, mut r) = example();
            r[1].page = 3;
            r[1].upload = 9;
            r[1].ix = start..start + 3;
            p[2].draw = r[1].clone();
            let proof = Proof::new(s.clone(), p.clone(), &r, &p[..2], &r).unwrap();
            assert_eq!(
                proof.verify(&s, &[1, 0, 0, 1, 1, 2], &[0; 8], &[0; 8]),
                Ok(2)
            );
            assert!(Proof::new(s, p.clone(), &r, &p[2..], &r).is_err());
        }
    }
    #[test]
    fn clear_atmosphere() {
        let (mut s, p, r) = example();
        for cutoff in [f32::NAN, f32::NEG_INFINITY, 0., -1., f32::INFINITY, 500.] {
            s.cutoff = cutoff.to_bits();
            assert_eq!(
                Proof::new(s.clone(), p.clone(), &r, &p[..2], &r).is_ok(),
                cutoff > 0.
            );
        }
    }
    #[test]
    fn stale_and_hole() {
        let (s, p, r) = example();
        let make = || Proof::new(s.clone(), p.clone(), &r, &p[..2], &r).unwrap();
        for m in [
            vec![1, 0, 0, 0, 1, 2],
            vec![1, 0, 0, 1, 0, 2],
            vec![1, 1, 0, 1, 1, 2],
            vec![1, 0, 0, 1, 1, 1],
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
            .verify(&other, &[1, 0, 0, 1, 1, 2], &[0; 8], &[0; 8])
            .is_err());
        let mut bytes = [0; 8];
        bytes[7] = 1;
        assert!(make()
            .verify(&s, &[1, 0, 0, 1, 1, 2], &[0; 8], &bytes)
            .is_err());
        assert!(make()
            .verify(&s, &[1, 0, 0, 1, 1, 2], &[0; 4], &[0; 4])
            .is_err());
    }
}
