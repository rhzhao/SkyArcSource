//! Projected facade constraints for the pinned Arc07 GUARD + MEND hierarchy.
//! Every occurrence of a group gets the same error. The additional lower
//! bounds propagate through its hierarchy AND shared-corner dependencies.
//! Geometry, draw order, light state and original-pass sources are untouched.
use super::Cluster;
use std::io::Read;
include!("facade.rs");
// B2Light/r2 fixes the r1 "both" schedule at install time, only for Mac Dev.
const LIGHTS: bool = cfg!(all(
    feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))
));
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
const BOUND_TABLE: (usize,u32) = (214405,0x85b8d47);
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
fn choice()->Result<Option<usize>,String>{Ok(super::daily::FACADE)}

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
        let policy = choice()?;
        if LIGHTS && (policy != Some(0) || tau != 10.0) {
            return Err("B2 light bounds require the standard g10 profile".into());
        }
        let Some(mode) = policy else {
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
        let target = LIGHTS && matches!(id, 3 | 19);
        let refine = |index: usize, error: &mut f32, absent: bool| -> Result<(), String> {
            if index >= groups || (index == 0) != absent {
                return Err("facade group membership".into());
            }
            if index != 0 {
                let weight = f32::from_bits(scores[3 * index + self.mode]);
                if !(0.0..=5.0e6).contains(&weight) || weight * 2.0 > *error {
                    return Err("invalid facade projection bound".into());
                }
                if target {
                    if let Some([old_e, old_w, _, _]) = light_record(id, index) {
                        if error.to_bits() != old_e || weight.to_bits() != old_w {
                            return Err("stale B2 light membership".into());
                        }
                    }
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
        if target {
            // Both revisions are over the complete cluster table. Bind the
            // normal profile first. Raise only errors on the same signed groups.
            let (before, after) = light_revision(id).ok_or("unknown B2 light page")?;
            if checksum(bytemuck::cast_slice(clusters)) != before {
                return Err("stale B2 light source cut".into());
            }
            let raise = |index: usize, error: &mut f32| -> Result<(), String> {
                let Some([old_e, old_w, e, w]) = light_record(id, index) else {
                    return Ok(());
                };
                let (e, w) = (f32::from_bits(e), f32::from_bits(w));
                if !(f32::from_bits(old_e)..=1.0e8).contains(&e)
                    || !(f32::from_bits(old_w)..=5.0e6).contains(&w)
                    || w * 2.0 > e
                {
                    return Err("invalid B2 light projection bound".into());
                }
                *error = error.max(e).max(self.tau * w);
                Ok(())
            };
            for (cluster, &pair) in clusters.iter_mut().zip(pairs) {
                raise((pair & 65535) as usize, &mut cluster.error)?;
                raise((pair >> 16) as usize, &mut cluster.parent_error)?;
            }
            if checksum(bytemuck::cast_slice(clusters)) != after {
                return Err("invalid B2 light target cut".into());
            }
        }
        #[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
        if id != 0 { steady33(id, groups, pairs, clusters)?; }
        Ok(())
    }
}

// Pinned r1 semantic floors. No camera, time or visibility data.
fn light_record(page:usize,index:usize)->Option<[u32;4]> {
    Some(match (page,index) {
        (3, 1) => [0x3ed13787,0x00000000,0x400c0000,0x3f8c0000],
        (3, 2) => [0x3ecd4131,0x00000000,0x400c0000,0x3f8c0000],
        (3, 3) => [0x3fc97c6e,0x00000000,0x400c23d7,0x3f8c23d7],
        (3, 4) => [0x4271356e,0x00000000,0x4271356e,0x3f8c47b7],
        (19, 199) => [0x3f75ec8d,0x3eb43933,0x3fe80000,0x3f680000],
        (19, 204) => [0x3f75edb3,0x3e8c87d4,0x3fe80000,0x3f680000],
        (19, 206) => [0x49742400,0x485dff79,0x49742400,0x48769b50],
        (19, 207) => [0x3fca831e,0x3e91d179,0x3fe80000,0x3f680000],
        (19, 209) => [0x3f75eda0,0x3e0df32d,0x3fe80000,0x3f680000],
        (19, 332) => [0x4000274e,0x3ecd0bb0,0x4000274e,0x3eed832c],
        (19, 333) => [0x4015cef5,0x3f2b35aa,0x4015cef5,0x3f683b64],
        (19, 339) => [0x49989680,0x4876da72,0x49989680,0x488d6619],
        (19, 340) => [0x3ffd23e6,0x3f10a6cd,0x3ffd23e6,0x3f683b64],
        (19, 341) => [0x49989680,0x4876da72,0x49989680,0x488d6619],
        (19, 405) => [0x49bebc20,0x487719a5,0x49bebc20,0x488d8a4c],
        (19, 406) => [0x49bebc20,0x487719a5,0x49bebc20,0x488d8a4c],
        (19, 416) => [0x4341cf8a,0x41c5beef,0x4341cf8a,0x41c5bef0],
        (19, 438) => [0x49ee6b28,0x487758e8,0x49ee6b28,0x488dae88],
        (19, 454) => [0x4a1502f9,0x4877983b,0x4a1502f9,0x488dd2cd],
        (19, 462) => [0x4a3a43b7,0x4877d79e,0x4a3a43b7,0x488df71c],
        _ => return None,
    })
}
fn light_revision(page:usize)->Option<(u32,u32)> {
    Some(match page {
        3 => (0x42830f22, 0x440f0164),
        19 => (0xb5229f67, 0x88018d10),
        _ => return None,
    })
}

// B1/r33. A single additional lower bound for each existing rule. The owner
// and every parent reference read the same slot. No per-frame data travels
// through this table. The regular loader still validates the final spheres,
// coverage, packed source and leaf capacity after this change.
#[cfg(all(test, target_os = "macos", feature = "dev", not(any(feature = "survey143", feature = "apple-native"))))]
#[inline(never)]
fn steady33(id: usize, groups: usize, pairs: &[u32], clusters: &mut [Cluster]) -> Result<(), String> {
    const BYTES: &[u8; 32032] = include_bytes!("steady33.bin");
    static READY: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !(1..=22).contains(&id) || groups < 2 || pairs.len() != clusters.len()
        || !*READY.get_or_init(|| &BYTES[..8] == b"ARC07T33" && checksum(BYTES) == 0x26cb46db)
    {
        return Err("B33 invalid structure generation".into());
    }
    let word = |at: usize| u32::from_le_bytes(BYTES[at..at+4].try_into().unwrap());
    let row = 8 + (id - 1) * 24;
    let start = word(row + 12) as usize;
    let end = if id == 22 { BYTES.len() } else { word(row + 24 + 12) as usize };
    if word(row) as usize != id || word(row + 4) as usize != clusters.len()
        || word(row + 8) as usize != groups || start < 536 || start % 4 != 0
        || end > BYTES.len() || start.checked_add(groups * 4) != Some(end)
        || word(start) != 0 || checksum(bytemuck::cast_slice(clusters)) != word(row + 16)
    {
        return Err(format!("B33 stale structure source page {id:02}"));
    }
    let raise = |slot: usize, value: &mut f32| -> Result<(), String> {
        if slot == 0 { return Ok(()); }
        if slot >= groups { return Err("B33 invalid structure slot".into()); }
        let floor = f32::from_bits(word(start + 4 * slot));
        if !(*value > 0. && *value <= floor && floor <= 1.0e8) {
            return Err("B33 invalid structure threshold".into());
        }
        *value = floor;
        Ok(())
    };
    for (c, &pair) in clusters.iter_mut().zip(pairs) {
        raise((pair & 65535) as usize, &mut c.error)?;
        raise((pair >> 16) as usize, &mut c.parent_error)?;
    }
    if checksum(bytemuck::cast_slice(clusters)) != word(row + 20) {
        return Err(format!("B33 structure result disagrees on page {id:02}"));
    }
    if id == 22 {
        eprintln!("[STEADY33] verified page={id} groups={groups} before={:08x} after={:08x}",
                  word(row + 16), word(row + 20));
    }
    Ok(())
}
