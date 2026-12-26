//! Window profiles authored in Blender. The source shells are already in
//! district.bin or the main airport generator, so only veneers are added.
use super::{
    district::{infill, studio06},
    Mesh, Vertex,
};
use flate2::read::ZlibDecoder;
use std::io::{BufReader, Read};

const PACK: &[u8] = include_bytes!("../../assets/facades-runtime.bin");

pub(super) fn capacity() -> (usize, usize, usize) {
    assert_eq!(&PACK[..8], b"SKAHD001");
    let value =
        |offset: usize| u32::from_le_bytes(PACK[offset..offset + 4].try_into().unwrap()) as usize;
    (value(8), value(12), value(16))
}

impl Mesh {
    pub(super) fn facades(&mut self) {
        let (nv, ni, blocks) = capacity();
        let (v0, i0) = (self.vertices.len(), self.indices.len());
        let mut r = BufReader::with_capacity(65536, ZlibDecoder::new(&PACK[20..]));
        let rgb: [f32; 256] = std::array::from_fn(|i| (i as f32 / 255.).powf(2.2));
        let mut buffer = Vec::<[u8; 16]>::new();
        let mut ids = Vec::<u32>::new();
        let mut skipped = (0usize, 0usize);
        #[cfg(test)]
        let mut panels = [0u32; 3];
        #[cfg(test)]
        let mut razed_panels = 0u32;
        for block in 0..blocks as u32 {
            let mut header = [0u32; 5];
            r.read_exact(bytemuck::cast_slice_mut(&mut header))
                .expect("profile header");
            let [count, num, hero, _, _] = header;
            // Studio 06 razed sites: consume the profile like a retired tower.
            let razed = studio06::FACADES.binary_search(&block).is_ok();
            let garden = infill::PARKS.binary_search(&block).is_ok()
                || infill::SHOP_FRONTS.binary_search(&block).is_ok();
            let matte = infill::MATTE.binary_search(&block).is_ok();
            let ordinary = infill::ORDINARY.binary_search(&block).is_ok();
            assert!(hero == 0 || !(garden || matte || ordinary));
            #[cfg(test)]
            {
                razed_panels += if razed { header[4] } else { 0 };
                panels[if garden {
                    0
                } else if matte {
                    1
                } else {
                    2
                }] += header[4];
            }
            if garden || razed {
                // Still consume the compressed profile but avoid allocating
                // the transformed vertices, indices and GPU ray receivers.
                skipped.0 += count as usize;
                skipped.1 += num as usize;
                let bytes = 16 * count as u64 + 4 * num as u64;
                let read = std::io::copy(&mut r.by_ref().take(bytes), &mut std::io::sink())
                    .expect("skip retired facade");
                assert_eq!(read, bytes);
                continue;
            }
            let start = self.vertices.len() as u32;
            buffer.resize(count as usize, [0; 16]);
            r.read_exact(bytemuck::cast_slice_mut(&mut buffer))
                .expect("profile vertices");
            ids.resize(num as usize, 0);
            r.read_exact(bytemuck::cast_slice_mut(&mut ids))
                .expect("profile indices");
            // Older SKAHD001 archives include independent window and trim
            // profiles for the removed southern settlement. Select by survey
            // coordinates so a future repack can omit them or reorder blocks.
            if let Some(vertex) = buffer.first() {
                let [x, _, z]: [f32; 3] = bytemuck::pod_read_unaligned(&vertex[..12]);
                if (2700. ..4600.).contains(&x) && (19000. ..21920.).contains(&z) {
                    skipped.0 += count as usize;
                    skipped.1 += num as usize;
                    continue;
                }
            }
            self.vertices.extend(buffer.iter().map(|p| Vertex {
                p: bytemuck::pod_read_unaligned(&p[..12]),
                n: [0.6, -0.8, 0.],
                paint: [
                    rgb[p[12] as usize],
                    rgb[p[13] as usize],
                    rgb[p[14] as usize],
                    // The aluminium grid is geometry on these panes.
                    if matte && p[15] == 32 {
                        49.
                    } else if ordinary && p[15] == 32 {
                        32. + super::district::ORDINARY
                    } else if hero == 1 && p[15] == 32 {
                        37.
                    } else {
                        p[15] as f32
                    },
                ],
                part: if hero == 1 { 3.52 } else { 3.51 },
            }));
            self.indices.extend(ids.iter().map(|&i| {
                assert!(i < count);
                start + i
            }));
        }
        #[cfg(test)]
        {
            eprintln!("Downtown: {} retired towers, {} low-reflection blocks, {} panes retired, {} matte, {} other panes, {} facade triangles saved",infill::PARKS.len(),infill::MATTE.len(),panels[0],panels[1],panels[2],skipped.1/3);
            assert_eq!([panels[0], panels[1]], [47949, 8508]);
            eprintln!(
                "Studio 06: {} razed facade blocks, {razed_panels} panes",
                studio06::FACADES.len()
            );
            assert!(razed_panels > 0);
            assert!(skipped.1 > 0);
        }
        assert_eq!(r.read(&mut [0]).expect("profile checksum"), 0);
        assert_eq!(
            (self.vertices.len() - v0, self.indices.len() - i0),
            (nv - skipped.0, ni - skipped.1)
        );
    }
}
