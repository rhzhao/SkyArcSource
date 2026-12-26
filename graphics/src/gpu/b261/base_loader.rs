//! Optional Arc07 Dev base-page extension. Only the verified contiguous
//! static facade run is substituted. CPU and GPU consume identical bytes.
//! The scene must also pass loader::terrain_valid before publication.
use super::{Cluster, Data, Mesh};
use bytemuck::Zeroable;
use flate2::CrcReader;
use std::{
    fs::File,
    io::Read,
    path::{Path, PathBuf},
};

const ROOT: &str = "/Volumes/SkyArcStorage/Diagnostics/Arc07-261/jobs/B2/r2/longest";
const FIRST: usize = 224;
const END: usize = 539;
const LEAVES: u32 = 3_322_078;
const STRIDE: usize = 28;

// Pin both sides of the offline derivation. Bytewise source matching below
// remains mandatory. CRC checks geometry files for accidental corruption.
const RAW: Pin = Pin(270475028, 0xa8ac3c72);
// Strict boundary fans and unchanged glass, emissive and structural faces.
// The source binding and replacement span are identical to the R2 bake.
const GUARD: Pin = Pin(213333120, 0x679c65e8);
const GUARD_ROOT: &str = "/Volumes/SkyArcStorage/Diagnostics/Arc07-261/jobs/B2/r3/guard/adaptive";
const PACKED: Pin = Pin(223388768, 0xbb556fce);

#[derive(Copy, Clone)]
struct Pin(usize, u32);

type Check<T> = Result<T, String>;
struct Reader {
    file: CrcReader<File>,
    pin: Pin,
}
impl Reader {
    fn open(path: &Path, pin: Pin) -> Check<Self> {
        let f = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
        let meta = f.metadata().map_err(|e| e.to_string())?;
        if !meta.is_file() || meta.len() != pin.0 as u64 {
            return Err("base asset length or type mismatch".into());
        }
        Ok(Self {
            file: CrcReader::new(f),
            pin,
        })
    }
    fn read(&mut self, out: &mut [u8]) -> Check<()> {
        self.file.read_exact(out).map_err(|e| e.to_string())
    }
    fn equal(&mut self, live: &[u8], scratch: &mut [u8]) -> Check<()> {
        for chunk in live.chunks(scratch.len()) {
            let stored = &mut scratch[..chunk.len()];
            self.read(stored)?;
            if chunk != stored {
                return Err("Dev base mesh revision changed".into());
            }
        }
        Ok(())
    }
    fn done(mut self) -> Check<()> {
        if self.file.crc().sum() != self.pin.1
            || self.file.crc().amount() as usize != self.pin.0
            || self.file.read(&mut [0]).map_err(|e| e.to_string())? != 0
        {
            return Err("unexpected base asset revision".into());
        }
        Ok(())
    }
}

fn source(path: &Path, mesh: &Mesh) -> Check<Box<[bool]>> {
    let mut f = Reader::open(path, RAW)?;
    let mut h = [0u32; 7];
    f.read(bytemuck::cast_slice_mut(&mut h))?;
    if bytemuck::cast_slice::<_, u8>(&h[..2]) != b"SKYBASE1"
        || h[2] as usize != mesh.vertices.len()
        || h[3] as usize != mesh.indices.len()
        || h[4] as usize != mesh.scenery.len()
        || mesh.scenery.len() < END
        || h[5] != mesh.casters.start
        || h[6] != mesh.casters.end
        || !mesh.tiles.is_empty()
    {
        return Err("different mixed-page layout".into());
    }
    let mut scratch = vec![0u8; 256 * 1024];
    f.equal(bytemuck::cast_slice(&mesh.vertices), &mut scratch)?;
    f.equal(bytemuck::cast_slice(&mesh.indices), &mut scratch)?;
    let mut mask = Vec::with_capacity(mesh.scenery.len());
    let (mut end, mut taken) = (0u32, 0u32);
    for (k, t) in mesh.scenery.iter().enumerate() {
        let mut rec = [0u32; 8];
        f.read(bytemuck::cast_slice_mut(&mut rec))?;
        let [x, y, z] = t.center.to_array().map(f32::to_bits);
        let yes = (FIRST..END).contains(&k);
        if rec
            != [
                x,
                y,
                z,
                t.radius.to_bits(),
                t.reach.to_bits(),
                t.far.start,
                t.far.end,
                u32::from(yes),
            ]
            || t.far.start != end
            || t.far.end < end
            || t.far.end > h[3]
            || t.far.end % 3 != 0
        {
            return Err("mixed-page bounds, reach, order or ownership changed".into());
        }
        if yes {
            if t.far.start < h[5]
                || t.far.end > h[6]
                || t.far.is_empty()
                || !mesh.indices[end as usize..t.far.end as usize]
                    .iter()
                    .all(|&i| mesh.vertices.get(i as usize).is_some_and(|v| v.part == 3.5))
            {
                return Err("non-static content inside base run".into());
            }
            taken += t.far.end - end;
        }
        end = t.far.end;
        mask.push(yes);
    }
    if end != h[3] || taken != LEAVES * 3 {
        return Err("base run extent".into());
    }
    f.done()?;
    Ok(mask.into_boxed_slice())
}

fn packed(path: &Path, pin: Pin) -> Check<Data> {
    let mut f = Reader::open(path, pin)?;
    let mut h = [0u32; 7];
    f.read(bytemuck::cast_slice_mut(&mut h))?;
    let (nv, ni, nc) = (h[2] as usize, h[3] as usize, h[4] as usize);
    if bytemuck::cast_slice::<_, u8>(&h[..2]) != b"SKYB2PK1"
        || h[5] != LEAVES
        || h[6] != RAW.1
        || !(1..=(256 << 20) / STRIDE).contains(&nv)
        || !(LEAVES as usize * 3..=(128 << 20) / 4).contains(&ni)
        || ni % 3 != 0
        || !(1..=65_535).contains(&nc)
        || 28 + nv * STRIDE + ni * 4 + nc * std::mem::size_of::<Cluster>() != pin.0
    {
        return Err("unrecognized base asset or over budget".into());
    }
    let mut vertices = vec![0u8; nv * STRIDE];
    let mut indices = vec![0u32; ni];
    let mut clusters = vec![Cluster::zeroed(); nc];
    f.read(&mut vertices)?;
    f.read(bytemuck::cast_slice_mut(&mut indices))?;
    f.read(bytemuck::cast_slice_mut(&mut clusters))?;
    f.done()?;
    // B1 additionally checks index ranges, spheres, thresholds and actual
    // device limits before creating buffers. Coverage is base-specific.
    let mut fine = 0u32;
    let mut next = 0u32;
    for c in &clusters {
        if c.first != next || !(1..=128).contains(&c.count) || !(c.parent_error > c.error) {
            return Err("invalid base cluster range or threshold".into());
        }
        if c.error == 0. {
            fine += c.count;
        }
        next += c.count;
    }
    if fine != LEAVES || next as usize * 3 != ni {
        return Err("incomplete base run".into());
    }
    Ok(Data {
        vertices,
        indices,
        clusters,
    })
}

pub(super) fn load_base(mesh: &Mesh) -> Check<(Data, Box<[bool]>)> {
    if !cfg!(target_endian = "little") {
        return Err("base requires little endian".into());
    }
    let dir =
        std::env::var_os("SKY261_B_BASE_DATA").map_or_else(|| PathBuf::from(ROOT), PathBuf::from);
    let mask = source(&dir.join("base.raw"), mesh)?;
    match std::env::var("SKY261_B_GUARD").as_deref() {
        Ok("1") => {
            if matches!(
                std::env::var("SKY261_B6").as_deref(),
                Ok("hold" | "1" | "snap2")
            ) {
                return Err("guard does not share B6 page 00 topology".into());
            }
            let location = std::env::var_os("SKY261_B_GUARD_DATA")
                .map_or_else(|| PathBuf::from(GUARD_ROOT), PathBuf::from);
            let data = packed(&location.join("base.packed"), GUARD)?;
            super::loader::strict_spheres(&data.clusters)?;
            // The MEND table identifies the old page-00 groups. It still
            // applies to districts, never to these newly rebuilt groups.
            eprintln!(
                "[B261] page 00 protected static facades: {} clusters",
                data.clusters.len()
            );
            return Ok((data, mask));
        }
        Ok("0" | "") | Err(std::env::VarError::NotPresent) => {}
        _ => return Err("unknown SKY261_B_GUARD mode".into()),
    }
    let mut data = packed(&dir.join("base.packed"), PACKED)?;
    super::loader::apply_mend(0, &mut data.clusters)?;
    Ok((data, mask))
}
