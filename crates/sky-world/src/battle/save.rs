//! One Arc 07 damage snapshot. All words are little-endian. After the magic and
//! version come the two counts, 16-byte Ward records, 16-byte scorch records
//! (x, z, age in simulation seconds, charred), then an FNV-1a checksum.
//! Only cells with actual scorch marks persist. Fire is out on load, even if
//! it was spreading at save time. Restore both lists in the same snapshot.
use super::{buildings, fuel::fuel, BurnCell, Ward};
use std::{
    collections::BTreeSet,
    fs::{self, File},
    io::{self, ErrorKind, Read, Write},
    path::Path,
};

const MAGIC: &[u8; 8] = b"SKYDMG\0\x01";
const HEADER: usize = MAGIC.len() + 8;
const RECORD: usize = 16;
const EDGE: i32 = crate::HALF_EXTENT as i32 / 8;
const MAX_CELLS: usize = 262_144; // v1 allows up to 4 MiB of 8 m scorch records.

fn invalid(reason: &'static str) -> io::Error {
    io::Error::new(ErrorKind::InvalidData, reason)
}

fn check(wards: &[Ward], burn: &[BurnCell], now: f32) -> io::Result<()> {
    if !now.is_finite() || now < 0. {
        return Err(invalid("invalid battle clock"));
    }
    let city = buildings();
    if wards.len() > city.len() || burn.len() > MAX_CELLS {
        return Err(invalid("too many damage records"));
    }
    let unit = 0.0..=1.0;
    let mut ids = BTreeSet::new();
    for w in wards {
        // The registry is ordered but has gaps for retired inventory rows.
        if city.binary_search_by_key(&w.id, |b| b.id).is_err()
            || (w.id > 1571 && w.collapse != 0.)
            || !ids.insert(w.id)
            || !unit.contains(&w.damage)
            || !unit.contains(&w.collapse)
        {
            return Err(invalid("invalid, retired or duplicate building"));
        }
    }
    let mut cells = BTreeSet::new();
    for c in burn {
        // A previous session's start time can be negative on this clock.
        if !(-EDGE..EDGE).contains(&c.x)
            || !(-EDGE..EDGE).contains(&c.z)
            || !cells.insert((c.x, c.z))
            || !unit.contains(&c.charred)
            || !unit.contains(&c.flame)
            || !(now - c.start).is_finite()
            || c.start > now
        {
            return Err(invalid("invalid or duplicate burn cell"));
        }
    }
    Ok(())
}

fn checksum(bytes: &[u8]) -> u32 {
    bytes.iter().fold(0x811c9dc5, |hash, &b| {
        (hash ^ b as u32).wrapping_mul(0x01000193)
    })
}

fn encode(wards: &[Ward], burn: &[BurnCell], now: f32) -> io::Result<Vec<u8>> {
    check(wards, burn, now)?;
    let scars = burn.iter().filter(|c| c.charred > 0.);
    let mut bytes = MAGIC.to_vec();
    bytes.extend((wards.len() as u32).to_le_bytes());
    bytes.extend((scars.clone().count() as u32).to_le_bytes());
    for w in wards {
        bytes.extend(w.id.to_le_bytes());
        bytes.extend(w.damage.to_le_bytes());
        bytes.extend(w.collapse.to_le_bytes());
        bytes.extend(w.seed.to_le_bytes());
    }
    for c in scars {
        // Match wildfire's final char for burning cells on this footprint.
        // Never grow the fire offline or darken an already cold partial mark.
        let mut charred = c.charred;
        if c.flame > 0. {
            let density = fuel(c.x, c.z);
            if density.is_finite() && density > 0. {
                charred = charred.max(0.5 + 0.5 * density.min(1.));
            }
        }
        bytes.extend(c.x.to_le_bytes());
        bytes.extend(c.z.to_le_bytes());
        bytes.extend((now - c.start).to_le_bytes());
        bytes.extend(charred.to_le_bytes());
    }
    bytes.extend(checksum(&bytes).to_le_bytes());
    Ok(bytes)
}

fn decode(bytes: &[u8], now: f32) -> io::Result<(Vec<Ward>, Vec<BurnCell>)> {
    if bytes.len() < HEADER + 4 || !bytes.starts_with(MAGIC) {
        return Err(invalid("unknown or truncated damage save"));
    }
    let (body, trailer) = bytes.split_at(bytes.len() - 4);
    if checksum(body).to_le_bytes() != trailer {
        return Err(invalid("damage checksum mismatch"));
    }
    // Both the header and each record have exactly four words. Check counts
    // and total length before allocating or indexing any records.
    let word =
        |record: &[u8], offset| u32::from_le_bytes(record[offset..offset + 4].try_into().unwrap());
    let nw = word(body, 8) as usize;
    let nb = word(body, 12) as usize;
    if nw > buildings().len() || nb > MAX_CELLS || body.len() != HEADER + RECORD * (nw + nb) {
        return Err(invalid("invalid damage record counts"));
    }
    let mut records = body[HEADER..].chunks_exact(RECORD);
    let mut wards = Vec::with_capacity(nw);
    for r in records.by_ref().take(nw) {
        wards.push(Ward {
            id: word(r, 0),
            damage: f32::from_bits(word(r, 4)),
            collapse: f32::from_bits(word(r, 8)),
            seed: word(r, 12),
        });
    }
    let mut burn = Vec::with_capacity(nb);
    for r in records {
        let age = f32::from_bits(word(r, 8));
        let charred = f32::from_bits(word(r, 12));
        if age < 0. || !age.is_finite() || charred <= 0. {
            return Err(invalid("invalid scorch age or intensity"));
        }
        burn.push(BurnCell {
            x: word(r, 0) as i32,
            z: word(r, 4) as i32,
            start: now - age,
            charred,
            flame: 0.,
        });
    }
    check(&wards, &burn, now)?;
    Ok((wards, burn))
}

fn regular(path: &Path) -> io::Result<()> {
    if !fs::symlink_metadata(path)?.is_file() {
        return Err(io::Error::new(
            ErrorKind::InvalidInput,
            "expected a regular save file",
        ));
    }
    Ok(())
}

/// Replace a snapshot in one same-directory rename. Validate before touching
/// disk and never truncate an existing file (including a stale staging file).
pub fn store(path: &Path, wards: &[Ward], burn: &[BurnCell], now: f32) -> io::Result<()> {
    let name = path.file_name().ok_or(ErrorKind::InvalidInput)?;
    let bytes = encode(wards, burn, now)?;
    match regular(path) {
        Ok(()) => {}
        Err(e) if e.kind() == ErrorKind::NotFound => fs::create_dir_all(path.parent().unwrap())?,
        Err(e) => return Err(e),
    }
    for attempt in 0..32 {
        let mut temp = name.to_owned();
        temp.push(format!(".{}.{}.tmp", std::process::id(), attempt));
        let temp = path.with_file_name(temp);
        let mut file = match File::create_new(&temp) {
            Ok(f) => f,
            Err(e) if e.kind() == ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(e),
        };
        let result = file.write_all(&bytes).and_then(|_| file.sync_all());
        drop(file);
        let result = result.and_then(|_| fs::rename(&temp, path));
        if result.is_err() {
            let _ = fs::remove_file(&temp);
        }
        return result;
    }
    Err(ErrorKind::AlreadyExists.into())
}

/// Return cold scars with their start times rebased onto this session's clock.
/// The caller may start a new file on NotFound. For any other read error the
/// caller should disable saving for that session to protect the original file.
pub fn load(path: &Path, now: f32) -> io::Result<(Vec<Ward>, Vec<BurnCell>)> {
    regular(path)?;
    let max_bytes = HEADER + RECORD * (buildings().len() + MAX_CELLS) + 4;
    let mut bytes = Vec::new();
    File::open(path)?
        .take(max_bytes as u64 + 1)
        .read_to_end(&mut bytes)?;
    decode(&bytes, now)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::battle::{damage, rubble};

    const FACTORY: Ward = Ward {
        id: 29,
        damage: 1.,
        collapse: 1.,
        seed: 0xfedcba97,
    };
    const CELL: BurnCell = BurnCell {
        x: -14,
        z: 125,
        start: 33.,
        flame: 0.,
        charred: 0.65,
    };

    fn scratch(label: &str) -> std::path::PathBuf {
        let stamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir =
            std::env::temp_dir().join(format!("arc07-save-{label}-{}-{stamp}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        dir.join("player/damage.bin")
    }

    #[test]
    fn restart_restores_same_ruins_and_cold_scorch_on_a_new_clock() {
        let path = scratch("restart");
        assert_eq!(load(&path, 0.).unwrap_err().kind(), ErrorKind::NotFound);
        let mut live = Vec::new();
        for (id, energy) in [(29, 1.5), (74, 0.85), (1572, 1.5)] {
            let b = buildings().iter().find(|b| b.id == id).unwrap();
            damage::strike(&mut live, id, b.center, energy);
        }
        damage::advance(&mut live, 1.);
        assert!(live[0].collapse > 0. && live[0].collapse < 1.);
        let seed = live[0].seed;
        store(&path, &live, &[], 1.).unwrap();
        let (mut resumed, _) = load(&path, 0.).unwrap();
        assert_eq!(
            (resumed[0].seed, resumed[0].collapse),
            (seed, live[0].collapse)
        );
        damage::advance(&mut live, 8.);
        damage::advance(&mut resumed, 8.);
        assert_eq!((resumed[0].seed, resumed[0].collapse), (seed, 1.));
        assert_eq!((resumed[1].collapse, resumed[2].collapse), (0.30, 0.));
        let fresh = BurnCell {
            x: 2,
            flame: 0.02,
            charred: 0.,
            ..CELL
        };
        store(&path, &resumed, &[CELL, fresh], 108.).unwrap();
        let (wards, burn) = load(&path, 2.).unwrap();
        assert_eq!(wards.len(), 3);
        for (w, original) in wards.iter().zip(live) {
            assert_eq!(
                (w.id, w.seed, w.damage, w.collapse),
                (
                    original.id,
                    original.seed,
                    original.damage,
                    original.collapse
                )
            );
            let b = buildings().iter().find(|b| b.id == w.id).unwrap();
            let before = rubble::blocks(b, original.collapse, original.seed);
            let after = rubble::blocks(b, w.collapse, w.seed);
            assert_eq!(before.len(), after.len());
            assert_eq!(after.is_empty(), w.id == 1572);
            for (a, b) in before.iter().zip(&after) {
                assert_eq!(
                    (a.center, a.half, a.rotation, a.rgb),
                    (b.center, b.half, b.rotation, b.rgb)
                );
            }
            println!("building {} {} unchanged blocks", w.id, after.len());
        }
        assert_eq!(burn.len(), 1);
        let c = burn[0];
        assert_eq!(
            (c.x, c.z, c.flame, c.charred, c.start),
            (-14, 125, 0., 0.65, -73.)
        );
        store(&path, &wards, &burn, 7.).unwrap();
        assert_eq!(load(&path, 0.).unwrap().1[0].start, -80.);
        store(&path, &[], &[], 0.).unwrap();
        let (wards, burn) = load(&path, 0.).unwrap();
        assert!(wards.is_empty() && burn.is_empty());
    }

    #[test]
    fn finish_only_burning_scars_and_keep_grid_edges() {
        // Arc 07 woodland at (2100 m, 116 m), plus two cold marks at the
        // extremal legal grid coordinates and a newly lit, still clean cell.
        let fire = BurnCell {
            x: 262,
            z: 14,
            flame: 0.8,
            charred: 0.1,
            ..CELL
        };
        let cold = BurnCell {
            x: -EDGE,
            z: EDGE - 1,
            charred: 0.1,
            ..CELL
        };
        let dark = BurnCell {
            x: EDGE - 1,
            z: -EDGE,
            charred: 1.,
            ..CELL
        };
        let clean = BurnCell {
            x: 263,
            charred: 0.,
            ..fire
        };
        let source = [fire, cold, dark, clean];
        let density = fuel(fire.x, fire.z);
        assert!(density > 0. && density <= 1.);
        let bytes = encode(&[], &source, 43.).unwrap();
        let (_, burn) = decode(&bytes, 0.).unwrap();
        assert_eq!(burn.len(), 3);
        assert_eq!(burn[0].charred, 0.5 + 0.5 * density);
        assert_eq!(burn[1].charred, 0.1);
        assert_eq!(burn[2].charred, 1.);
        assert_eq!((source[0].charred, source[0].flame), (0.1, 0.8));
        for (loaded, old) in burn.iter().zip(source) {
            assert_eq!((loaded.x, loaded.z), (old.x, old.z));
            assert_eq!((loaded.flame, loaded.start), (0., -10.));
        }
        assert_eq!(bytes, encode(&[], &burn, 0.).unwrap());
    }

    #[test]
    fn a_real_wildfire_finishes_only_the_area_already_scorched() {
        use crate::battle::wildfire::Wildfire;
        use glam::Vec3;

        let path = scratch("forest");
        let mut fire = Wildfire::default();
        let mut live = Vec::new();
        fire.ignite(&mut live, Vec3::new(1596., 14.453, 236.), 0.);
        assert_eq!((live[0].x, live[0].z), (199, 29));
        fire.advance(&mut live, 20., Vec3::ZERO);
        let scorched: Vec<_> = live.iter().copied().filter(|c| c.charred > 0.).collect();
        assert!(scorched.len() > 1);
        assert!(scorched.iter().any(|c| c.flame > 0. && c.charred < 0.5));
        store(&path, &[], &live, 20.).unwrap();
        let (_, mut restored) = load(&path, 0.).unwrap();
        assert_eq!(restored.len(), scorched.len());
        // Let the original fire burn on. The recovered cells must match
        // their final colour, but no new cells should be lit on restart.
        fire.advance(&mut live, 80., Vec3::ZERO);
        let mut restart = Wildfire::default();
        restart.advance(&mut restored, 0., Vec3::ZERO);
        restart.advance(&mut restored, 60., Vec3::ZERO);
        assert_eq!(restored.len(), scorched.len());
        for (c, old) in restored.iter().zip(&scorched) {
            assert_eq!((c.x, c.z, c.flame), (old.x, old.z, 0.));
            let finished = live.iter().find(|v| (v.x, v.z) == (c.x, c.z)).unwrap();
            assert!((c.charred - finished.charred).abs() < 1e-6);
        }
        println!(
            "20 s: {} cold scars on restart, 80 s: {} cells in continuing fire",
            restored.len(),
            live.len()
        );
    }

    #[test]
    fn retired_ids_duplicates_and_invalid_numbers_cannot_replace_the_save() {
        let path = scratch("validation");
        store(&path, &[FACTORY], &[CELL], 42.).unwrap();
        let before = fs::read(&path).unwrap();
        for id in [
            0,
            58,
            89,
            127,
            137,
            138,
            157,
            158,
            1475,
            1572,
            1573,
            1574,
            1575,
            u32::MAX,
        ] {
            let w = Ward { id, ..FACTORY };
            assert!(store(&path, &[w], &[], 42.).is_err(), "{id}");
        }
        assert!(store(&path, &[FACTORY; 2], &[], 42.).is_err());
        assert!(store(&path, &[], &[CELL; 2], 42.).is_err());
        for v in [-0.1, 1.01, f32::NAN, f32::INFINITY] {
            for w in [
                Ward {
                    damage: v,
                    ..FACTORY
                },
                Ward {
                    collapse: v,
                    ..FACTORY
                },
            ] {
                assert!(store(&path, &[w], &[], 42.).is_err());
            }
            for c in [
                BurnCell { flame: v, ..CELL },
                BurnCell { charred: v, ..CELL },
            ] {
                assert!(store(&path, &[], &[c], 42.).is_err());
            }
        }
        for c in [
            BurnCell {
                x: -EDGE - 1,
                ..CELL
            },
            BurnCell { z: EDGE, ..CELL },
            BurnCell { x: EDGE, ..CELL },
            BurnCell {
                z: -EDGE - 1,
                ..CELL
            },
            BurnCell { start: 43., ..CELL },
            BurnCell {
                start: f32::NEG_INFINITY,
                ..CELL
            },
        ] {
            assert!(store(&path, &[], &[c], 42.).is_err());
        }
        assert!(store(&path, &[], &[], f32::NAN).is_err());
        assert!(store(
            &path,
            &[],
            &[BurnCell {
                start: -f32::MAX,
                ..CELL
            }],
            f32::MAX
        )
        .is_err());
        assert!(load(&path, f32::INFINITY).is_err());
        assert_eq!(fs::read(&path).unwrap(), before);
    }

    #[test]
    fn damaged_and_incompatible_records_are_rejected_as_one_snapshot() {
        let bytes = encode(&[FACTORY], &[CELL], 42.).unwrap();
        for cut in [0, HEADER, bytes.len() - 1] {
            assert!(decode(&bytes[..cut], 0.).is_err());
        }
        let mut changed = bytes.clone();
        changed[28] ^= 1; // A changed seed is still in range, but fails the checksum.
        assert!(decode(&changed, 0.).is_err());
        // Even a file with a valid checksum must pass version, size, ID,
        // coordinate, intensity and age checks before returning either list.
        for (offset, value) in [
            (4, 0),
            (8, u32::MAX),
            (12, 0),
            (12, MAX_CELLS as u32 + 1),
            (16, 58),
            (16, 1572),
            (20, f32::NAN.to_bits()),
            (32, EDGE as u32),
            (40, (-1f32).to_bits()),
            (44, f32::INFINITY.to_bits()),
        ] {
            let mut wrong = bytes[..bytes.len() - 4].to_vec();
            wrong[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
            wrong.extend(checksum(&wrong).to_le_bytes());
            assert_eq!(
                decode(&wrong, 0.).unwrap_err().kind(),
                ErrorKind::InvalidData,
                "{offset}"
            );
        }
    }

    #[test]
    fn staging_never_overwrites_a_sibling_or_a_directory() {
        let path = scratch("staging");
        let parent = path.parent().unwrap();
        fs::create_dir(parent).unwrap();
        let stale = parent.join(format!("damage.bin.{}.0.tmp", std::process::id()));
        fs::write(&stale, b"other data").unwrap();
        store(&path, &[FACTORY], &[], 0.).unwrap();
        assert_eq!(fs::read(&stale).unwrap(), b"other data");
        assert!(store(parent, &[], &[], 0.).is_err());
        assert!(load(parent, 0.).is_err());
        assert!(store(&path.join("child"), &[], &[], 0.).is_err());
        #[cfg(unix)]
        {
            let link = parent.join("link");
            std::os::unix::fs::symlink(&path, &link).unwrap();
            assert!(store(&link, &[], &[], 0.).is_err());
            assert!(load(&link, 0.).is_err());
        }
        assert_eq!(load(&path, 0.).unwrap().0[0].id, FACTORY.id);
    }
}
