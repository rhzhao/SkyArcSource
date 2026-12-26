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
        #[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
        {
        // D2/r9 both. Asset-level witnesses and tube topology, fixed at install.
        // Only c01/c11 can change. Keep the existing authenticated page, grouping,
        // nesting, and capacity checks. Leaves and terminal roots are never edited.
        let (expected, bounds): (usize, &[[u32; 2]]) = match id {
            11 => {
                const ROW: [[u32; 2]; 128] = [
                    [0x00000000, 0x00000000],
                    [0x3fe2e649, 0x3fe2e649],
                    [0x3f106347, 0x3f106347],
                    [0x3f99a0a4, 0x3f99a0a4],
                    [0x3fa301fa, 0x3fa301fa],
                    [0x3f98da00, 0x3f98da00],
                    [0x3f104b54, 0x3f104b54],
                    [0x3f8e27ae, 0x3f8e27ae],
                    [0x3f0f936a, 0x3f0f936a],
                    [0x3ef9440a, 0x3ef9440a],
                    [0x3ef9821c, 0x3ef9821c],
                    [0x3e909df3, 0x3e909df3],
                    [0x3ee3be92, 0x3ee3be92],
                    [0x3f1001c5, 0x3f1001c5],
                    [0x3f8e220c, 0x3f8e220c],
                    [0x3ec4401f, 0x3ec4401f],
                    [0x3f8ce6b3, 0x3f8ce6b3],
                    [0x3f100fdf, 0x3f100fdf],
                    [0x3e8b0df8, 0x3e8b0df8],
                    [0x3f75c200, 0x3f75c200],
                    [0x3f00832b, 0x3f00832b],
                    [0x3f75c200, 0x3f75c200],
                    [0x3f0ebca6, 0x3f0ebca6],
                    [0x3f93ef14, 0x3f93ef14],
                    [0x3f75c200, 0x3f75c200],
                    [0x3ea9016f, 0x3ea9016f],
                    [0x3e1a7df4, 0x3e1a7df4],
                    [0x3e809c11, 0x3e809c11],
                    [0x3e194676, 0x3e194676],
                    [0x3e1ad1d8, 0x3e1ad1d8],
                    [0x3f437998, 0x3f437998],
                    [0x3f5223e6, 0x3f5223e6],
                    [0x3f5f3a16, 0x3f5f3a16],
                    [0x3ee55e93, 0x3ee55e93],
                    [0x3f12d951, 0x3f12d951],
                    [0x3f1b6098, 0x3f1b6098],
                    [0x3ecc01c4, 0x3ecc01c4],
                    [0x3f896dad, 0x3f896dad],
                    [0x3f09ae19, 0x3f09ae19],
                    [0x40239a24, 0x40239a24],
                    [0x3facf8bc, 0x3facf8bc],
                    [0x3ec4d8ac, 0x3ec4d8ac],
                    [0x3e90f7b8, 0x3e90f7b8],
                    [0x3e942ede, 0x3e942ede],
                    [0x40239a26, 0x40239a26],
                    [0x3e975986, 0x3e975986],
                    [0x3f72679c, 0x3f72679c],
                    [0x3fe9e700, 0x3fe9e700],
                    [0x3fba9514, 0x3fba9514],
                    [0x3f8d9134, 0x3f8d9134],
                    [0x3f557847, 0x3f557847],
                    [0x405de2db, 0x405de2db],
                    [0x40239a21, 0x40239a21],
                    [0x3f082978, 0x3f082978],
                    [0x3ec78880, 0x3ec78880],
                    [0x3f01ec8d, 0x3f01ec8d],
                    [0x3ec6faa4, 0x3ec6faa4],
                    [0x40239a26, 0x40239a26],
                    [0x3f1a2d0c, 0x3f1a2d0c],
                    [0x3f1843c5, 0x3f1843c5],
                    [0x40955006, 0x40955006],
                    [0x3fd65aff, 0x3fd65aff],
                    [0x404d7376, 0x404d7376],
                    [0x40adc119, 0x40adc119],
                    [0x3ef61c9a, 0x3ef61c9a],
                    [0x3ea6fb78, 0x3ea6fb78],
                    [0x3e13d4b8, 0x3e13d4b8],
                    [0x4026f81c, 0x4026f81c],
                    [0x3fac14b6, 0x3fac14b6],
                    [0x3fb18824, 0x3fb18824],
                    [0x403001ca, 0x41400000],
                    [0x40219fe7, 0x41400000],
                    [0x4026f830, 0x41400000],
                    [0x4016902c, 0x41400000],
                    [0x40292550, 0x41400000],
                    [0x3fea1000, 0x41400000],
                    [0x4023c408, 0x41400000],
                    [0x3f97763f, 0x41400000],
                    [0x3fea1b00, 0x41400000],
                    [0x3fb958ae, 0x41400000],
                    [0x4038f962, 0x41400000],
                    [0x4025c2d2, 0x4025c2d2],
                    [0x4026f9f2, 0x4026f9f2],
                    [0x3ff08c94, 0x41400000],
                    [0x40229042, 0x41400000],
                    [0x40249f9d, 0x41400000],
                    [0x400fe793, 0x41400000],
                    [0x4037fe62, 0x41400000],
                    [0x404429a7, 0x41400000],
                    [0x4086aab9, 0x41400000],
                    [0x40a7b44d, 0x40a7b44d],
                    [0x4090ba1d, 0x4090ba1d],
                    [0x408eaf97, 0x408eaf97],
                    [0x40818d3f, 0x40818d3f],
                    [0x40083220, 0x41400000],
                    [0x3fe04018, 0x3fe04018],
                    [0x40bdf001, 0x40bdf001],
                    [0x4177afa8, 0x4177afa8],
                    [0x41356116, 0x41356116],
                    [0x400fae00, 0x400fae00],
                    [0x408b7c0e, 0x41700000],
                    [0x408136c8, 0x41700000],
                    [0x4081909e, 0x41700000],
                    [0x406c2a70, 0x41700000],
                    [0x4062dbac, 0x41700000],
                    [0x409c4794, 0x41700000],
                    [0x40d9121d, 0x41700000],
                    [0x40402e2b, 0x41700000],
                    [0x409d1fd3, 0x41960000],
                    [0x40ae3908, 0x41700000],
                    [0x412693dd, 0x41700000],
                    [0x40f98372, 0x41700000],
                    [0x40942a6c, 0x41700000],
                    [0x40bea036, 0x41700000],
                    [0x41c3a92f, 0x41c3a92f],
                    [0x428a3f7a, 0x428a3f7a],
                    [0x4074d6cc, 0x4074d6cc],
                    [0x41d999ab, 0x41d999ab],
                    [0x4126d3a2, 0x41bb8000],
                    [0x4126be82, 0x41960000],
                    [0x40f9c352, 0x41960000],
                    [0x410313e2, 0x41960000],
                    [0x41133116, 0x41960000],
                    [0x42c92ae0, 0x42c92ae0],
                    [0x42be1d7f, 0x42be1d7f],
                    [0x427f2d2c, 0x427f2d2c],
                    [0x430891dd, 0x430891dd],
                    [0x428be3c6, 0x428be3c6],
                ];
                (2216, &ROW)
            }
            1 => {
                const ROW: [[u32; 2]; 187] = [
                    [0x00000000, 0x00000000],
                    [0x4129c7b4, 0x41400000],
                    [0x413fb3f9, 0x41700000],
                    [0x40aad1a1, 0x40aad1a1],
                    [0x413f91f5, 0x41400000],
                    [0x41284741, 0x41400000],
                    [0x40a43b71, 0x40a43b71],
                    [0x40f7a67a, 0x41700000],
                    [0x413fae12, 0x41400000],
                    [0x40ca50a6, 0x40ca50a6],
                    [0x40d3816e, 0x40d3816e],
                    [0x40c176f0, 0x41700000],
                    [0x40c0258c, 0x41400000],
                    [0x408680af, 0x41400000],
                    [0x413fabf6, 0x41400000],
                    [0x40b121ac, 0x40b121ac],
                    [0x40b2f39e, 0x40b2f39e],
                    [0x41284e41, 0x41700000],
                    [0x413f961d, 0x41400000],
                    [0x40dae6c9, 0x41400000],
                    [0x40bbc591, 0x41400000],
                    [0x408680af, 0x41400000],
                    [0x4121b79c, 0x4121b79c],
                    [0x40e978f7, 0x40e978f7],
                    [0x406adcf7, 0x406adcf7],
                    [0x40275c02, 0x40275c02],
                    [0x40703ed4, 0x40703ed4],
                    [0x40301319, 0x40301319],
                    [0x4070d795, 0x4070d795],
                    [0x4070d795, 0x4070d795],
                    [0x409d7b51, 0x409d7b51],
                    [0x40a06394, 0x40a06394],
                    [0x40badcac, 0x40badcac],
                    [0x4070d795, 0x4070d795],
                    [0x406f8eeb, 0x406f8eeb],
                    [0x3f1bcc73, 0x3f1bcc73],
                    [0x3f24c070, 0x3f24c070],
                    [0x3f1d8fd1, 0x3f1d8fd1],
                    [0x3e9e7f67, 0x3e9e7f67],
                    [0x3cb2d63f, 0x3cb2d63f],
                    [0x3df6bd46, 0x3df6bd46],
                    [0x3c88d4aa, 0x3c88d4aa],
                    [0x3c843fec, 0x3c843fec],
                    [0x3c958528, 0x3c958528],
                    [0x3c3d7856, 0x3c3d7856],
                    [0x3d6df45c, 0x3d6df45c],
                    [0x3df7aee9, 0x3df7aee9],
                    [0x3df7b5db, 0x3df7b5db],
                    [0x3df6858a, 0x3df6858a],
                    [0x3dfa7b82, 0x3dfa7b82],
                    [0x3df7a013, 0x3df7a013],
                    [0x3c556705, 0x3c556705],
                    [0x3e01419a, 0x3e01419a],
                    [0x3c7d24ac, 0x3c7d24ac],
                    [0x3cf6bb9f, 0x3cf6bb9f],
                    [0x3ec6c53d, 0x3ec6c53d],
                    [0x3f9e523d, 0x3f9e523d],
                    [0x3c4aa203, 0x3c4aa203],
                    [0x3c1d817f, 0x3c1d817f],
                    [0x3c818544, 0x3c818544],
                    [0x3c16ed82, 0x3c16ed82],
                    [0x3bf8b623, 0x3bf8b623],
                    [0x3c1b35dc, 0x3c1b35dc],
                    [0x3c39e997, 0x3c39e997],
                    [0x3ce4de52, 0x3ce4de52],
                    [0x3cb04f03, 0x3cb04f03],
                    [0x3c6813cd, 0x3c6813cd],
                    [0x3dcf9e74, 0x3dcf9e74],
                    [0x3c96a3ad, 0x3c96a3ad],
                    [0x3d849caf, 0x3d849caf],
                    [0x3f1f1c0e, 0x3f1f1c0e],
                    [0x3c35f2c1, 0x3c35f2c1],
                    [0x401a3f55, 0x401a3f55],
                    [0x3fe68fcb, 0x3fe68fcb],
                    [0x41283140, 0x41400000],
                    [0x40dae6d4, 0x41400000],
                    [0x402522ca, 0x402522ca],
                    [0x3fd50ca5, 0x3fd50ca5],
                    [0x3fc3958a, 0x3fc3958a],
                    [0x3fc24759, 0x3fc24759],
                    [0x40c0258c, 0x41400000],
                    [0x409935a8, 0x41400000],
                    [0x4086976f, 0x41700000],
                    [0x3fffd9fa, 0x3fffd9fa],
                    [0x4039999a, 0x4039999a],
                    [0x4086976f, 0x41400000],
                    [0x4003fbcc, 0x4003fbcc],
                    [0x4039999a, 0x4039999a],
                    [0x406ca148, 0x406ca148],
                    [0x4039999a, 0x4039999a],
                    [0x4015f8fe, 0x4015f8fe],
                    [0x406698bc, 0x406698bc],
                    [0x40878583, 0x40878583],
                    [0x40c86bed, 0x40c86bed],
                    [0x41920000, 0x41960000],
                    [0x4189b6dc, 0x41960000],
                    [0x418b0c31, 0x418b0c31],
                    [0x4129a9ee, 0x41960000],
                    [0x418b0c31, 0x418b0c31],
                    [0x409b2703, 0x409b2703],
                    [0x41285c50, 0x41960000],
                    [0x4145ceb7, 0x41960000],
                    [0x40be6e47, 0x41960000],
                    [0x418b0c31, 0x41bb8000],
                    [0x41c6ce83, 0x41c6ce83],
                    [0x41c57f75, 0x41c57f75],
                    [0x418273a1, 0x41bb8000],
                    [0x411d62ee, 0x41960000],
                    [0x4106a186, 0x41960000],
                    [0x40af8a58, 0x41960000],
                    [0x41799143, 0x41799143],
                    [0x418b0c31, 0x41960000],
                    [0x4200f29c, 0x4200f29c],
                    [0x4189b6dc, 0x4189b6dc],
                    [0x40e8e1a4, 0x40e8e1a4],
                    [0x40b3f718, 0x40b3f718],
                    [0x411f55ee, 0x41700000],
                    [0x41188ecc, 0x41400000],
                    [0x411d526d, 0x411d526d],
                    [0x414e51ec, 0x414e51ec],
                    [0x40e8e1a4, 0x40e8e1a4],
                    [0x3e846f6c, 0x3e846f6c],
                    [0x3ebd4b96, 0x3ebd4b96],
                    [0x3f2e1600, 0x3f2e1600],
                    [0x3f2e1400, 0x3f2e1400],
                    [0x3f454800, 0x3f454800],
                    [0x3f456c00, 0x3f456c00],
                    [0x3f44ce00, 0x3f44ce00],
                    [0x3e3e8467, 0x3e3e8467],
                    [0x3ecd00b2, 0x3ecd00b2],
                    [0x3eae6b81, 0x3eae6b81],
                    [0x3e0eeb5c, 0x3e0eeb5c],
                    [0x40708ade, 0x40708ade],
                    [0x3f2e1600, 0x3f2e1600],
                    [0x3f2e1600, 0x3f2e1600],
                    [0x3f457200, 0x3f457200],
                    [0x3f2e1600, 0x3f2e1600],
                    [0x3f2e1600, 0x3f2e1600],
                    [0x3f2e1600, 0x3f2e1600],
                    [0x41be51a5, 0x41be51a5],
                    [0x40777e37, 0x40777e37],
                    [0x41922561, 0x41bb8000],
                    [0x41c5b205, 0x41ea6000],
                    [0x41c70169, 0x41ea6000],
                    [0x41c5b205, 0x41ea6000],
                    [0x41c70169, 0x41c70169],
                    [0x4201139f, 0x4201139f],
                    [0x4201139f, 0x4201139f],
                    [0x4189da1d, 0x4189da1d],
                    [0x414e86be, 0x41960000],
                    [0x414e86be, 0x414e86be],
                    [0x3f20d200, 0x3f20d200],
                    [0x4070c873, 0x4070c873],
                    [0x414523b4, 0x41bb8000],
                    [0x41ad7d8f, 0x41ea6000],
                    [0x4182a954, 0x41ea6000],
                    [0x4164efb0, 0x41bb8000],
                    [0x3f0b0589, 0x3f0b0589],
                    [0x402e5736, 0x402e5736],
                    [0x3f459e8b, 0x3f459e8b],
                    [0x3f450063, 0x3f450063],
                    [0x3f45a48c, 0x3f45a48c],
                    [0x3f2e4292, 0x3f2e4292],
                    [0x42c02926, 0x42c02926],
                    [0x4239387f, 0x4239387f],
                    [0x4145562c, 0x41ea6000],
                    [0x41c293b5, 0x42127c00],
                    [0x41c5e4a1, 0x42127c00],
                    [0x42015b73, 0x42127c00],
                    [0x420134aa, 0x42127c00],
                    [0x420134aa, 0x42127c00],
                    [0x420134aa, 0x420134aa],
                    [0x420134aa, 0x42127c00],
                    [0x409314bb, 0x409314bb],
                    [0x40439974, 0x40439974],
                    [0x42f2a090, 0x42f2a090],
                    [0x41f338a7, 0x42371b00],
                    [0x4229839d, 0x42371b00],
                    [0x429d715f, 0x429d715f],
                    [0x42055bf4, 0x42371b00],
                    [0x43162026, 0x43162026],
                    [0x4359a614, 0x4359a614],
                    [0x42fa69b1, 0x42fa69b1],
                    [0x429d99ae, 0x429d99ae],
                    [0x429d99ae, 0x429d99ae],
                    [0x438807cc, 0x438807cc],
                    [0x43aa09bf, 0x43aa09bf],
                ];
                (3011, &ROW)
            }
            _ => return Ok(()),
        };
        if !LIGHTS {
            return Ok(());
        }
        if self.mode != 0 || self.tau != 10.0 || expected != clusters.len()
            || bounds.len() != groups || pairs.len() != expected
        {
            return Err("D2/r9 requires Arc07 Mac Dev g10".into());
        }
        let tighten = |g: usize, value: &mut f32| -> Result<(), String> {
            if g != 0 {
                let &[old, new] = bounds.get(g).ok_or("D2/r9 group out of range")?;
                let next = f32::from_bits(new);
                if value.to_bits() != old || !(*value..=1.0e8).contains(&next) {
                    return Err("stale D2/r9 threshold".into());
                }
                *value = next;
            }
            Ok(())
        };
        for (cluster, &pair) in clusters.iter_mut().zip(pairs) {
            tighten((pair & 65535) as usize, &mut cluster.error)?;
            tighten((pair >> 16) as usize, &mut cluster.parent_error)?;
        }
            eprintln!("[D2R9] applied mode=both page={id} groups={groups}");
        }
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
