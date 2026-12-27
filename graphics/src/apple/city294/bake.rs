//! Host-only conversion of the frozen R57 geometry. The two Pack owners,
//! the original draw streams, A3T and Rim share one source manifest. Never
//! reuse a previous owner, or bake view-dependent visibility or lighting.
use super::super::{glass294, rim294};
use super::{capacity, k14_algorithm, loader, pack, r57, rescue, Cluster, Data, Writer};
use crate::world::{
    self,
    lighting::Bake,
    survey::{FacadeVertex, FACADE_STRIDE},
    Mesh,
};
use std::path::{Path, PathBuf};

const PAGES: usize = 22;
const BATCH: usize = 11;
const STRIDE: usize = FACADE_STRIDE as usize;
type Row = [u8; STRIDE];
// R57 vertex, packed-word and all-leaf output byte counts. Verify both
// batches independently so a shift across the boundary cannot go unnoticed.
const EXPECTED: [usize; 3] = [229_285_344, 112_184_424, 100_394_880];

pub(super) fn run(dst: &Path) -> Result<(), String> {
    let archive = loader::Archive::at(
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("Arc07Clusters"),
        &loader::MANIFEST,
        Some(false),
    )?
    .with_facade(10.)?;
    let mut writer = Writer::new(dst)?;
    {
        let (terrain, _) = world::terrain_for(Bake::Survey);
        archive.verify(99, &terrain)?;
        writer.source(99, &terrain)?;
    }
    let mut city = world::map_settlements(true, Bake::Survey, Some(127));
    let mut glass = glass294::Bake::default();
    let mut batch = empty();
    let mut totals = [0; 3];
    let mut pages = 0;
    let mut result = Ok(());
    world::kovik::districts(&mut city, |mesh| {
        if result.is_err() {
            return;
        }
        pages += 1;
        result = (|| -> Result<(), String> {
            if pages > PAGES {
                return Err("unexpected district".into());
            }
            let owner = 1 + (pages - 1) / BATCH * BATCH;
            let original = append(&archive, &mut glass, &mut batch, pages, owner, &mesh)?;
            writer.source(pages, &mesh)?;
            writer.put(&format!("i{pages}"), bytemuck::cast_slice(&original))?;
            if pages % BATCH == 0 {
                let data = std::mem::replace(&mut batch, empty());
                let sizes = encode(&mut writer, owner, data)?;
                for (total, size) in totals.iter_mut().zip(sizes) {
                    *total += size;
                }
            }
            Ok(())
        })()
        .map_err(|e| format!("district {pages:02}: {e}"));
    });
    result?;
    if pages != PAGES || totals != EXPECTED {
        return Err(format!(
            "incomplete R57 generation: {pages} districts, {totals:?} bytes"
        ));
    }
    writer.put("glass", &glass.finish()?)?;

    // Dev extracts beacons before B261::finish. Vessels and the district
    // trees still belong to the mixed page at that boundary.
    city.lights.clear();
    verify_base(&archive, &city)?;
    writer.source(0, &city)?;
    writer.put("rim", &rim294::bake(&city)?)?;
    writer.finish()
}

fn empty() -> Data {
    Data {
        vertices: Vec::new(),
        indices: Vec::new(),
        clusters: Vec::new(),
    }
}

// Validate every occurrence, including simplified triangles. A non-leading
// ordinary corner may borrow only the XYZ of a coincident non-glass row.
// Roads need interpolated UVs and glass ownership uses every corner.
fn corners<T>(
    source: &[T],
    ids: &[u32],
    row: impl Fn(&T) -> Row,
    packed: &[Row],
    remap: &[u32],
) -> Result<(), String> {
    if ids.is_empty() || ids.len() % 3 != 0 || ids.len() != remap.len() {
        return Err("K14 corner stream extent changed".into());
    }
    for (i, (&old, &new)) in ids.iter().zip(remap).enumerate() {
        let a = row(source.get(old as usize).ok_or("missing source corner")?);
        let b = packed.get(new as usize).ok_or("missing packed corner")?;
        let fixed = i % 3 == 0 || matches!(a[15], 24..=27 | 37);
        let n = if fixed { STRIDE } else { 12 };
        if a[..n] != b[..n] || (a[15] == 37) != (b[15] == 37) {
            return Err(format!(
                "K14 changed geometry or protected attributes at corner {i}"
            ));
        }
    }
    Ok(())
}

fn append(
    archive: &loader::Archive,
    glass: &mut glass294::Bake,
    group: &mut Data,
    id: usize,
    owner: usize,
    mesh: &Mesh,
) -> Result<Vec<u32>, String> {
    if !FacadeVertex::supports(mesh)
        || mesh
            .vertices
            .iter()
            .any(|v| !v.p.iter().all(|p| p.is_finite()))
    {
        return Err("invalid facade mesh".into());
    }
    let (mut data, original) = archive.load(id, mesh, true, 256 << 20)?;
    let mut original = original.ok_or("missing original draw stream")?;
    // Dev Data::validate_stride converts root infinity after the archive's
    // MEND and facade checksums and before A3T sees the hierarchy.
    for c in &mut data.clusters {
        if c.parent_error == f32::INFINITY {
            c.parent_error = super::SENTINEL;
        }
    }
    r57::validate(&data, &original)?;
    {
        let prior = data.vertices.clone();
        let dag = data.indices.clone();
        k14_algorithm::rewrite(
            &mut data.vertices,
            &mut data.indices,
            &mut original,
            data.clusters.iter().map(|q| (q.first, q.count)),
            k14_algorithm::Mode::Pack,
            prior.len() / STRIDE,
        )?;
        let packed: &[Row] = bytemuck::cast_slice(&data.vertices);
        corners::<Row>(
            bytemuck::cast_slice(&prior),
            &dag,
            |v| *v,
            packed,
            &data.indices,
        )
        .map_err(|e| format!("DAG: {e}"))?;
        corners(
            &mesh.vertices,
            &mesh.indices,
            |v| bytemuck::cast(FacadeVertex::encode(v)),
            packed,
            &original,
        )
        .map_err(|e| format!("original: {e}"))?;
        // K19: B2 private normals must never enter the original stream,
        // even if the selected representative has the same position.
        if original.iter().any(|&i| {
            let row = &packed[i as usize]; // checked by corners above
            row[12] == 0x80 || row[14] == 0x80
        }) {
            return Err("K19 private normal in original stream".into());
        }
    }

    // A3T must observe the final ordered DAG and its post-split rules.
    // An error aborts this entire generation before Writer::finish.
    r57::apply(id, &mut data, &original)?;
    let base = group.vertices.len() / STRIDE;
    glass.page(
        id,
        owner,
        base,
        mesh,
        &data.vertices,
        &data.indices,
        &original,
        data.clusters
            .iter()
            .map(|q: &Cluster| (q.first, q.count, q.own, q.error, q.parent, q.parent_error)),
    )?;
    let base = u32::try_from(base).map_err(|_| "vertex base overflow")?;
    let first = u32::try_from(group.indices.len() / 3).map_err(|_| "triangle base overflow")?;
    for i in data.indices.iter_mut().chain(&mut original) {
        *i = i.checked_add(base).ok_or("batched vertex overflow")?;
    }
    for c in &mut data.clusters {
        c.first = c
            .first
            .checked_add(first)
            .ok_or("batched triangle overflow")?;
    }
    if group.clusters.is_empty() {
        *group = data;
    } else {
        group.vertices.append(&mut data.vertices);
        group.indices.append(&mut data.indices);
        group.clusters.append(&mut data.clusters);
    }
    Ok(original)
}

fn encode(writer: &mut Writer, owner: usize, data: Data) -> Result<[usize; 3], String> {
    loader::strict_spheres(&data.clusters)?;
    let leaf = capacity::capacity(&data.clusters)?;
    let vertices =
        u32::try_from(data.vertices.len() / STRIDE).map_err(|_| "vertex count overflow")?;
    let source = pack::encode(&data)?;
    pack::check(&data, &source);
    let plan = rescue::Plan::build(&source.clusters, source.words.len(), true, vertices);
    if !plan.certified || plan.receipts.last().map(|r| r.leaf) != Some(leaf) {
        return Err("uncertified packed source or leaf capacity mismatch".into());
    }
    let sizes = [
        data.vertices.len(),
        source.words.len() * 4,
        leaf as usize * 4,
    ];
    let expected = match owner {
        1 => ([102_148_512, 48_395_592, 43_556_436], 77_889, 3_397),
        12 => ([127_136_832, 63_788_832, 56_838_444], 73_513, 4_450),
        _ => return Err("R57 unexpected owner".into()),
    };
    let actual = (sizes, plan.records.len(), plan.rules.len());
    if actual != expected || plan.receipts.len() != plan.records.len() + 1 {
        return Err(format!(
            "R57 owner {owner} changed bytes, clusters or rules: {actual:?}"
        ));
    }
    for (key, bytes) in [
        ("v", data.vertices.as_slice()),
        ("words", bytemuck::cast_slice(&source.words)),
        ("records", bytemuck::cast_slice(&plan.records)),
        ("receipts", bytemuck::cast_slice(&plan.receipts)),
        ("rules", bytemuck::cast_slice(&plan.rules)),
    ] {
        writer.put(&format!("{key}{owner}"), bytes)?;
    }
    eprintln!(
        "[A1 R57] owner {owner} vertices/words/leaf bytes {sizes:?} clusters={} rules={}",
        plan.records.len(),
        plan.rules.len()
    );
    Ok(sizes)
}

// Apple Survey subdivides just the mountain lake preceding the caster range
// (world::map_sites). Check the frozen Dev base independently and permit only
// that substitution. Always bind Rim to the actual Apple mesh, never the probe.
fn verify_base(archive: &loader::Archive, city: &Mesh) -> Result<(), String> {
    if archive.verify(0, city).is_ok() {
        return archive.verify_only(0, city);
    }
    let mut dev = world::map_settlements(true, Bake::Sun(true), Some(127));
    // districts() adds instances, lights and reflection metadata to this
    // mesh. The manifest canonicalizes tree lighting and excludes beacons.
    dev.street_trees.clone_from(&city.street_trees);
    dev.lights.clear();
    archive.verify_only(0, &dev)?;

    const DEV_V: usize = 128 * 4;
    const DEV_I: usize = 128 * 6;
    const A1_V: usize = 1 + 80 * 256;
    const A1_I: usize = (2 * 80 - 1) * 256 * 3;
    let start = dev.casters.start as usize;
    let lake = start.checked_sub(DEV_I).ok_or("missing Dev lake")?;
    let first = *dev.indices.get(lake).ok_or("missing lake center")? as usize;
    let end = lake + A1_I;
    if city.casters.start as usize != end
        || city.casters.end as usize != dev.casters.end as usize + A1_I - DEV_I
        || city.vertices.len() != dev.vertices.len() + A1_V - DEV_V
        || city.indices.len() != dev.indices.len() + A1_I - DEV_I
        || first + DEV_V > dev.vertices.len()
        || city.indices[..lake] != dev.indices[..lake]
        || city.indices[lake..end]
            .iter()
            .any(|&i| !(first..first + A1_V).contains(&(i as usize)))
        || city.vertices[first..first + A1_V]
            .iter()
            .any(|v| v.part != 7. || !v.p.iter().all(|x| x.is_finite()))
        || !dev.indices[start..]
            .iter()
            .zip(&city.indices[end..])
            .all(|(&d, &a)| d as usize + A1_V - DEV_V == a as usize)
        || bytemuck::cast_slice::<_, u8>(&dev.vertices[..first])
            != bytemuck::cast_slice::<_, u8>(&city.vertices[..first])
        || bytemuck::cast_slice::<_, u8>(&dev.vertices[first + DEV_V..])
            != bytemuck::cast_slice::<_, u8>(&city.vertices[first + A1_V..])
    {
        return Err("mixed page differs from Dev R57 outside the Apple Survey lake".into());
    }
    // Every receiver and vessel beyond the lake follows its original range
    // with the same index translation. Earlier water ranges do not move.
    let rebase = |i: u32| i as usize + if i as usize >= start { A1_I - DEV_I } else { 0 };
    let same_range = |d: &std::ops::Range<u32>, a: &std::ops::Range<u32>| {
        rebase(d.start) == a.start as usize && rebase(d.end) == a.end as usize
    };
    if city.scenery.len() != dev.scenery.len()
        || city.vessels.len() != dev.vessels.len()
        || dev.scenery.iter().zip(&city.scenery).any(|(d, a)| {
            d.id != a.id
                || d.reach != a.reach
                || !same_range(&d.far, &a.far)
                || (d.far.start as usize != lake && (d.center != a.center || d.radius != a.radius))
        })
        || dev
            .vessels
            .iter()
            .zip(&city.vessels)
            .any(|(d, a)| !same_range(&d.indices, &a.indices))
    {
        return Err("mixed page scenery or vessel ranges changed".into());
    }
    eprintln!(
        "[A1 R57] verified Dev mixed page and Apple Survey lake: +{} vertices, +{} indices",
        A1_V - DEV_V,
        A1_I - DEV_I
    );
    Ok(())
}
