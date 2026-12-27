//! R57 archive transformations, evaluated on private K19 Pack districts.
//! The four routines below come from the frozen r57coast batches.rs.
//! Only the bake host includes this module. No runtime mode selection.
use super::{capacity, loader, Data};

// Record and index bounds are rechecked after the mutations and before
// glass ownership is derived. The original stream remains independently
// addressable for shadows, mirrors and the non-clustered draw.
pub(super) fn validate(data: &Data, original: &[u32]) -> Result<(), String> {
    let nv = data.vertices.len() / 24;
    if nv == 0
        || data.vertices.len() % 24 != 0
        || data.indices.is_empty()
        || data.indices.len() % 3 != 0
        || original.is_empty()
        || original.len() % 3 != 0
        || data.indices.iter().chain(original).any(|&i| i as usize >= nv)
    {
        return Err("R57 invalid shared geometry extents".into());
    }
    loader::strict_spheres(&data.clusters)?;
    if capacity::capacity(&data.clusters)? as usize != original.len() {
        return Err("R57 changed original leaf capacity".into());
    }
    let mut count = 0usize;
    for c in &data.clusters {
        if [c.bounds, c.own, c.parent].iter().flatten().any(|x| x.abs() > 1.0e8) {
            return Err("R57 invalid sphere extent".into());
        }
        count += c.count as usize;
    }
    if count * 3 != data.indices.len() {
        return Err("R57 invalid cluster coverage".into());
    }
    Ok(())
}

pub(super) fn apply(id: usize, data: &mut Data, original: &[u32]) -> Result<(), String> {
    if !(1..=22).contains(&id) {
        return Err("R57 unexpected district".into());
    }
    if id == 18 {
        weld16(data, original)?;
    }
    if matches!(id, 1 | 11) {
        d2r10_split(id, data, original)?;
    }
    if matches!(id, 6 | 7 | 8 | 9 | 22) {
        a1r18_split(id, data, original)?;
    }
    // The shore input for 06 is the *output* of the tower split.
    if matches!(id, 5 | 6) {
        a3r17_raise(id, data)?;
    }
    validate(data, original)
}

// D2/r10. Keep just the validated connected islands at their last sound
// replacement. Reuse the existing unmodified K17 vertex and original streams.
// This private, unpublished candidate is discarded in full on any failure.
fn d2r10_split(id: usize, data: &mut Data, original: &[u32]) -> Result<(), String> {
    const BANK: &[u8; 28858] = include_bytes!("d2r10.bin");
    fn crc(bytes: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytes);
        c.sum()
    }
    static VALID: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*VALID.get_or_init(|| &BANK[..8] == b"D2ARY010" && crc(BANK) == 0x10c8f2cd) {
        return Err("D2/r10 unknown ownership table".into());
    }
    let word = |at: usize| u32::from_le_bytes(BANK[at..at + 4].try_into().unwrap()) as usize;
    let mut start = 12usize;
    let mut found = None;
    for _ in 0..word(8) {
        if start + 64 > BANK.len() {
            return Err("D2/r10 truncated ownership header".into());
        }
        let row: [usize; 16] = std::array::from_fn(|i| word(start + 4 * i));
        let next = start + 64 + row[15];
        if next > BANK.len() || row[15] % 2 != 0 {
            return Err("D2/r10 invalid ownership range".into());
        }
        if id == row[0] {
            if found.is_some() {
                return Err("D2/r10 duplicate ownership".into());
            }
            found = Some((row, &BANK[start + 64..next]));
        }
        start = next;
    }
    let (r, program) = found.ok_or("D2/r10 unbound page")?;
    if start != BANK.len() || r[1] != data.clusters.len()
        || 3 * r[2] != data.indices.len() || 24 * r[3] != data.vertices.len()
        || 3 * r[4] != original.len() || !(1..=262140).contains(&r[5])
        || r[6] > r[2] || r[6] < r[4] || r[7] == 0
        || crc(bytemuck::cast_slice(&data.clusters)) as usize != r[8]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[10]
        || crc(bytemuck::cast_slice(original)) as usize != r[12]
    {
        return Err(format!("D2/r10 stale K17 input page {id:02}"));
    }
    let mut runs = program.chunks_exact(2);
    let mut result: Vec<super::Cluster> = Vec::new();
    result.try_reserve_exact(r[5]).map_err(|_| "D2/r10 cluster allocation")?;
    let (mut src, mut dst, mut pinned) = (0usize, 0usize, 0usize);
    for &c in &data.clusters {
        if c.first as usize != src || !(1..=128).contains(&c.count) {
            return Err("D2/r10 untrusted source cluster".into());
        }
        let end = src + c.count as usize;
        if end > r[2] {
            return Err("D2/r10 source cluster overrun".into());
        }
        let mut previous = u8::MAX;
        while src < end {
            let run = runs.next().ok_or("D2/r10 missing run")?;
            let (n, action) = (run[0] as usize, run[1]);
            if n == 0 || src + n > end || action > 2
                || (action == 2 && c.error == 0.0)
                || (action == 1 && c.parent_error >= 1.0e29)
            {
                return Err("D2/r10 invalid run or leaf removal".into());
            }
            if action != 2 {
                if src != dst {
                    data.indices.copy_within(3 * src..3 * (src + n), 3 * dst);
                }
                if action != previous {
                    if result.len() >= r[5] {
                        return Err("D2/r10 unexpected cluster count".into());
                    }
                    let mut new = c;
                    new.first = dst as u32;
                    new.count = 0;
                    if action == 1 {
                        new.parent_error = 1.0e30;
                    }
                    result.push(new);
                    previous = action;
                }
                result.last_mut().ok_or("D2/r10 missing cluster")?.count += n as u32;
                if action == 1 {
                    pinned += n;
                }
                dst += n;
            }
            src += n;
        }
    }
    data.indices.truncate(3 * dst);
    if runs.next().is_some() || src != r[2] || dst != r[6]
        || pinned != r[7] || result.len() != r[5]
        || crc(bytemuck::cast_slice(&result)) as usize != r[9]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[11]
        || capacity::capacity(&result)? as usize != original.len()
    {
        return Err(format!("D2/r10 uncertified geometry page {id:02}"));
    }
    data.clusters = result;
    loader::strict_spheres(&data.clusters)?;
    Ok(())
}

// A3/R16: static welded subtree extraction. Offline bake only.
// The existing archive has verified the original vertices, indices, cluster
// records and world source before this point. The independent original
// remap remains unchanged for mirror, light and fallback views.
fn weld16(d: &mut Data, original: &[u32]) -> Result<(), String> {
    fn revision(bytes: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytes);
        c.sum()
    }
    if d.vertices.len() != 12754440 || original.len() != 476179 * 3
        || revision(bytemuck::cast_slice(original)) != 0xbb145b7c
    {
        return Err("weld16 requires the R51 Pack shared stream".into());
    }
    const BANK: &[u8; 36716] = include_bytes!("weld16.bin");
    const NC: usize = 7929;
    if revision(BANK) != 0xd1ce271d || d.indices.len() != 904711 * 3
        || revision(bytemuck::cast_slice(&d.indices)) != 0xebc0ae2e
        || revision(bytemuck::cast_slice(&d.clusters)) != 0x5d0ccb56
    {
        return Err("weld16 unverified geometry or input rules".into());
    }
    let word = |i: usize| u32::from_le_bytes(BANK[4*i..4*i+4].try_into().unwrap());
    let mut clusters = Vec::with_capacity(NC);
    let mut next = 0u32;
    for i in 0..NC {
        let instruction = word(i);
        let source = (instruction & 0xffff) as usize;
        let count = (instruction >> 16) & 255;
        let mut c = *d.clusters.get(source).ok_or("weld16 unknown source cluster")?;
        if count == 0 || count > c.count || instruction & 0x7f000000 != 0 {
            return Err("weld16 bad segment".into());
        }
        if instruction & 0x80000000 != 0 {
            if c.error != 0. { return Err("weld16 fixed non-leaf".into()); }
            c.parent = [0.; 4];
            c.parent_error = super::SENTINEL;
        }
        c.first = next;
        c.count = count;
        next = next.checked_add(count).ok_or("weld16 output extent")?;
        clusters.push(c);
    }
    if revision(bytemuck::cast_slice(&clusters)) != 0xf0079464 || next != 894350 {
        return Err("weld16 reconstructed cluster mismatch".into());
    }
    loader::strict_spheres(&clusters)?;
    if super::capacity::capacity(&clusters)? != super::capacity::capacity(&d.clusters)? {
        return Err("weld16 changed all-leaf capacity".into());
    }
    // This is a stable compaction of the validated main-view stream. In
    // particular, fully refined cameras see the original source order.
    let mut filled = 0;
    let mut previous = 0;
    for j in 0..625 {
        let start = word(NC+2*j) as usize * 3;
        let end = word(NC+2*j+1) as usize * 3;
        if !(filled <= previous && previous <= start && start < end && end <= d.indices.len()) {
            return Err("weld16 invalid retained interval".into());
        }
        if start > filled { d.indices.copy_within(start..end, filled); }
        filled += end-start;
        previous = end;
    }
    d.indices.truncate(filled);
    if filled != next as usize * 3 || revision(bytemuck::cast_slice(&d.indices)) != 0x1854f599 {
        return Err("weld16 reordered triangle".into());
    }
    d.clusters = clusters;
    Ok(())
}

// A1/r18. Reuses D2/r10 ordered private-stream split with separate source proof.
// Keep just the validated connected islands at their last sound
// replacement. Reuse the existing unmodified K17 vertex and original streams.
// This private, unpublished candidate is discarded in full on any failure.
fn a1r18_split(id: usize, data: &mut Data, original: &[u32]) -> Result<(), String> {
    const BANK: &[u8; 138470] = include_bytes!("a1r18.bin");
    fn crc(bytes: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(bytes);
        c.sum()
    }
    static VALID: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*VALID.get_or_init(|| &BANK[..8] == b"A1ROOT18" && crc(BANK) == 0xdd5c2dca) {
        return Err("A1/r18 unknown ownership table".into());
    }
    let word = |at: usize| u32::from_le_bytes(BANK[at..at + 4].try_into().unwrap()) as usize;
    if word(8) != 5 || !matches!(id, 6 | 7 | 8 | 9 | 22) {
        return Err("A1/r18 invalid ownership pages".into());
    }
    let mut start = 12usize;
    let mut found = None;
    for _ in 0..word(8) {
        if start + 64 > BANK.len() {
            return Err("A1/r18 truncated ownership header".into());
        }
        let row: [usize; 16] = std::array::from_fn(|i| word(start + 4 * i));
        let next = start + 64 + row[15];
        if next > BANK.len() || row[15] % 2 != 0 {
            return Err("A1/r18 invalid ownership range".into());
        }
        if id == row[0] {
            if found.is_some() {
                return Err("A1/r18 duplicate ownership".into());
            }
            found = Some((row, &BANK[start + 64..next]));
        }
        start = next;
    }
    let (r, program) = found.ok_or("A1/r18 unbound page")?;
    if start != BANK.len() || r[1] != data.clusters.len()
        || 3 * r[2] != data.indices.len() || 24 * r[3] != data.vertices.len()
        || 3 * r[4] != original.len() || !(1..=262140).contains(&r[5])
        || r[6] > r[2] || r[6] < r[4] || r[7] == 0
        || crc(bytemuck::cast_slice(&data.clusters)) as usize != r[8]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[10]
        || crc(bytemuck::cast_slice(original)) as usize != r[12]
    {
        return Err(format!("A1/r18 stale K17 input page {id:02}"));
    }
    let mut runs = program.chunks_exact(2);
    let mut result: Vec<super::Cluster> = Vec::new();
    result.try_reserve_exact(r[5]).map_err(|_| "A1/r18 cluster allocation")?;
    let (mut src, mut dst, mut pinned) = (0usize, 0usize, 0usize);
    for &c in &data.clusters {
        if c.first as usize != src || !(1..=128).contains(&c.count) {
            return Err("A1/r18 untrusted source cluster".into());
        }
        let end = src + c.count as usize;
        if end > r[2] {
            return Err("A1/r18 source cluster overrun".into());
        }
        let mut previous = u8::MAX;
        while src < end {
            let run = runs.next().ok_or("A1/r18 missing run")?;
            let (n, action) = (run[0] as usize, run[1]);
            if n == 0 || src + n > end || action > 2
                || (action == 2 && c.error == 0.0)
                || (action == 1 && c.parent_error >= 1.0e29)
            {
                return Err("A1/r18 invalid run or leaf removal".into());
            }
            // K17 preserves the first corner of each flat triangle.
            // A different lighting owner must cause an ordinary rollback.
            if action != 0 {
                for tri in data.indices[3 * src..3 * (src+n)].chunks_exact(3) {
                    let pos=24 * tri[0] as usize;
                    let v=data.vertices.get(pos..pos+24).ok_or("A1/r18 missing head")?;
                    let u=f32::from_le_bytes(v[16..20].try_into().unwrap());
                    if !matches!(v[15], 0 | 32 | 33 | 37 | 48) || !u.is_finite()
                        || (v[15]==37 && u>0.103)
                    {
                        return Err("A1/r18 changed material or warm pane".into());
                    }
                }
            }
            if action != 2 {
                if src != dst {
                    data.indices.copy_within(3 * src..3 * (src + n), 3 * dst);
                }
                if action != previous {
                    if result.len() >= r[5] {
                        return Err("A1/r18 unexpected cluster count".into());
                    }
                    let mut new = c;
                    new.first = dst as u32;
                    new.count = 0;
                    if action == 1 {
                        new.parent_error = 1.0e30;
                    }
                    result.push(new);
                    previous = action;
                }
                result.last_mut().ok_or("A1/r18 missing cluster")?.count += n as u32;
                if action == 1 {
                    pinned += n;
                }
                dst += n;
            }
            src += n;
        }
    }
    data.indices.truncate(3 * dst);
    if runs.next().is_some() || src != r[2] || dst != r[6]
        || pinned != r[7] || result.len() != r[5]
        || crc(bytemuck::cast_slice(&result)) as usize != r[9]
        || crc(bytemuck::cast_slice(&data.indices)) as usize != r[11]
        || capacity::capacity(&result)? as usize != original.len()
    {
        return Err(format!("A1/r18 uncertified geometry page {id:02}"));
    }
    data.clusters = result;
    loader::strict_spheres(&data.clusters)?;
    Ok(())
}

// A3/R17. Only on validated and still private R55 Pack pages. The A1
// complete action has already split p06. No cluster, corner or key merge.
fn a3r17_raise(id: usize, d: &mut Data) -> Result<(), String> {
    const BANK: &[u8; 23736] = include_bytes!("left17.bin");
    fn revision(data: &[u8]) -> u32 {
        let mut c = flate2::Crc::new();
        c.update(data);
        c.sum()
    }
    if !(5..=6).contains(&id) || &BANK[..8] != b"ARCLFT17" || revision(BANK) != 0xc8e974d2 {
        return Err("A3/r17 unknown policy".into());
    }
    let word = |at: usize| u32::from_le_bytes(BANK[at..at+4].try_into().unwrap());
    let row = 8 + (id-5)*32;
    let count = word(row+4) as usize;
    let keys = word(row+8) as usize;
    let slots = word(row+12) as usize;
    let before = word(row+16);
    let after = word(row+20);
    let offset = word(row+28) as usize;
    let end = if id == 6 { BANK.len() } else { word(row+60) as usize };
    if word(row) as usize != id || count != d.clusters.len() || !(1..256).contains(&keys)
        || word(row+24) < keys as u32 || offset < 72 || offset % 4 != 0
        || end > BANK.len() || offset+24*keys+4*slots != end || slots < keys
        || revision(bytemuck::cast_slice(&d.clusters)) != before
    {
        return Err("A3/r17 wrong post-assembly stream".into());
    }
    let mut covered = [false; 256];
    let mut last = None;
    for i in 0..slots {
        let code = word(offset+24*keys+4*i);
        let address = (code & 65535) as usize;
        let ordinal = (code >> 16) as usize;
        if ordinal >= keys || address/2 >= count || last.is_some_and(|v| address <= v) {
            return Err("A3/r17 invalid or repeated slot".into());
        }
        last = Some(address);
        covered[ordinal] = true;
        let c = &mut d.clusters[address/2];
        let (sphere, value) = if address & 1 == 0 {
            (c.own, &mut c.error)
        } else {
            (c.parent, &mut c.parent_error)
        };
        let start = offset + 24*ordinal;
        let next = f32::from_bits(word(start+20));
        if sphere.iter().enumerate().any(|(j,f)| f.to_bits() != word(start+4*j))
            || (*value).to_bits() != word(start+16) || !(*value > 0. && next > *value && next <= 1.0e8)
        {
            return Err("A3/r17 unexpected shared key".into());
        }
        *value = next;
    }
    if !covered[..keys].iter().all(|&yes| yes) || revision(bytemuck::cast_slice(&d.clusters)) != after {
        return Err("A3/r17 invalid completed page".into());
    }
    // The existing strict sphere, capacity and publication checks follow.
    Ok(())
}
