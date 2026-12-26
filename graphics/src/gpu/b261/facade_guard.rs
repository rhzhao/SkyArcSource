//! Projected facade constraints for the pinned Arc07 GUARD + MEND hierarchy.
//! Every occurrence of a group gets the same error. The additional lower
//! bounds propagate through its hierarchy AND shared-corner dependencies.
//! Geometry, draw order, light state and original-pass sources are untouched.
use super::Cluster;
use std::io::Read;
include!("facade.rs");
const TABLE: &[u8] = include_bytes!("facade.z");
pub(super) struct Profile {
    words: Box<[u32]>,
    tau: f32,
    mode: usize,
}
fn checksum(data: &[u8]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(data);
    c.sum()
}
const BOUND_GENERATION: [u8;32] = [234, 170, 251, 224, 31, 189, 90, 60, 199, 200, 212, 247, 216, 56, 54, 224, 12, 185, 175, 47, 84, 193, 191, 109, 209, 106, 124, 236, 129, 190, 125, 6];
const BOUND_TABLE: (usize,u32) = (214405,0x594191b);
const BOUND_ROWS: [(u32,u32,u32);23] = [
    (55255, 2350, 0x6cad8a16),
    (3011, 187, 0xe3c34432),
    (7625, 471, 0x6159d6b5),
    (176, 5, 0x42830f22),
    (1792, 102, 0x1d7bc4be),
    (7795, 489, 0x413edf2),
    (7928, 484, 0xb807eeca),
    (7806, 490, 0x96a6a63c),
    (7784, 486, 0x33ef728e),
    (7753, 484, 0xe94eb6cb),
    (1827, 88, 0x87a7f119),
    (2216, 128, 0xe5e69579),
    (7717, 481, 0x9e531dd8),
    (7693, 474, 0xa54c7edc),
    (7691, 473, 0x432b746e),
    (7688, 473, 0xd7e78a5e),
    (7754, 483, 0xcc54c566),
    (7747, 482, 0xcd05c561),
    (7077, 417, 0x720615bc),
    (7689, 472, 0x1cc6a787),
    (7626, 469, 0x8a4ad8a9),
    (2077, 127, 0xa1c67c34),
    (1888, 109, 0xb1b01079),
];
fn choice() -> Result<Option<usize>, String> {
    match std::env::var("SKY261_B_FACADE").as_deref() {
        Ok("" | "0") | Err(&std::env::VarError::NotPresent) => Ok(None),
        Ok("1") => Ok(Some(0)),
        Ok("tight") => Ok(Some(1)),
        Ok("lean") => Ok(Some(2)),
        _ => Err("unknown SKY261_B_FACADE".into()),
    }
}
impl Profile {
    // Validate the complete generation, including pages that the selected
    // mode only verifies and never uploads (e.g. mixed page with BASE off).
    pub(super) fn verify_all(&self, rows: &[super::loader::Row]) -> Result<(), String> {
        if rows.len() != 24 || rows[23].id != 99
            || super::loader::MANIFEST != BOUND_GENERATION
            || (NWORDS, TABLE_REV) != BOUND_TABLE
        {
            return Err("facade constraints and Arc07 resource generation disagree".into());
        }
        for (id, &(count, groups, signature)) in BOUND_ROWS.iter().enumerate() {
            let start = self.words[2 + id] as usize;
            let end = self.words[3 + id] as usize;
            let row = self.words.get(start..end).ok_or("invalid facade row directory")?;
            if rows[id].id != id as u32 || rows[id].nc != count
                || row.len() != 4 + count as usize + groups as usize * 3
                || row[..4] != [id as u32, count, groups, signature]
            {
                return Err(format!("invalid binding of facade page {id:02}"));
            }
        }
        Ok(())
    }

    pub(super) fn read(tau: f32, mend: Option<bool>) -> Result<Option<Self>, String> {
        let Some(mode) = choice()? else {
            return Ok(None);
        };
        if mend != Some(false) || !(0.0..=20.).contains(&tau) || mode > 2 {
            return Err("facade constraints require MEND=1 and tolerance 0..20".into());
        }
        let mut words = vec![0u32; NWORDS].into_boxed_slice();
        let mut z = flate2::read::ZlibDecoder::new(TABLE);
        z.read_exact(bytemuck::cast_slice_mut(&mut words))
            .map_err(|e| e.to_string())?;
        if z.read(&mut [0]).map_err(|e| e.to_string())? != 0
            || z.total_in() != TABLE.len() as u64
            || checksum(bytemuck::cast_slice(&words)) != TABLE_REV
            || bytemuck::cast_slice::<_, u8>(&words[..2]) != b"ARC07FA1"
            || words[2] != 26
            || words[25] as usize != words.len()
        {
            return Err("incorrect facade constraint revision".into());
        }
        Ok(Some(Self { words, tau, mode }))
    }
    pub(super) fn adjust(&self, id: usize, clusters: &mut [Cluster]) -> Result<(), String> {
        if id >= 23 {
            return Err("unknown facade page".into());
        }
        let start = self.words[2 + id] as usize;
        let end = self.words[3 + id] as usize;
        let row = self
            .words
            .get(start..end)
            .filter(|r| r.len() >= 4)
            .ok_or("truncated facade record")?;
        let groups = row[2] as usize;
        if row[0] as usize != id
            || row[1] as usize != clusters.len()
            || !(2..65536).contains(&groups)
            || row.len() != 4 + clusters.len() + groups * 3
            || checksum(bytemuck::cast_slice(clusters)) != row[3]
        {
            return Err(format!("stale facade assignments for page {id:02}"));
        }
        let (pairs, scores) = row[4..].split_at(clusters.len());
        let refine = |index: usize, error: &mut f32, absent: bool| -> Result<(), String> {
            if index >= groups || (index == 0) != absent {
                return Err("facade group membership".into());
            }
            if index != 0 {
                let weight = f32::from_bits(scores[3 * index + self.mode]);
                if !(0.0..=5.0e6).contains(&weight) || weight * 2.0 > *error {
                    return Err("invalid facade projection bound".into());
                }
                // The renderer uses focal_length / tau. A floor tau * weight
                // caps the projected change for this group at any tolerance.
                *error = error.max(self.tau * weight);
            }
            Ok(())
        };
        for (cluster, &pair) in clusters.iter_mut().zip(pairs) {
            let leaf = cluster.error == 0.;
            let root = cluster.parent_error == f32::INFINITY;
            refine((pair & 65535) as usize, &mut cluster.error, leaf)?;
            refine((pair >> 16) as usize, &mut cluster.parent_error, root)?;
        }
        Ok(())
    }
}
