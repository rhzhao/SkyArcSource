//! Local-space Blender geometry shared by the original survey, Studio and flight.
use super::{Mesh, Vertex};
use glam::Vec3;
use std::{io::Read, sync::OnceLock};
const DATA: &[u8] = include_bytes!("../../assets/studio-kit.bin");
pub(crate) struct Model {
    pub w: f32,
    pub d: f32,
    pub h: f32,
    vertices: Vec<Vertex>,
    indices: Vec<u32>,
}
#[cfg(any(target_os = "macos",target_os="ios"))]
impl Model {
    pub(crate) fn size(&self) -> usize {
        self.vertices.len()
    }
}
struct Site {
    xyz: Vec3,
    dims: [f32; 2],
    yaw: f32,
    model: usize,
    paint: [[f32; 4]; 2],
}
struct Library {
    models: Vec<Model>,
    sites: Vec<Site>,
}
fn library() -> &'static Library {
    static LIB: OnceLock<Library> = OnceLock::new();
    LIB.get_or_init(|| {
        assert_eq!(&DATA[..8], b"SKYKIT02");
        let mut pack = Vec::new();
        flate2::read::ZlibDecoder::new(&DATA[20..])
            .read_to_end(&mut pack)
            .unwrap();
        let mut src = pack.as_slice();
        fn take<const N: usize>(src: &mut &[u8]) -> [u8; N] {
            let (a, b) = src.split_at(N);
            *src = b;
            a.try_into().unwrap()
        }
        let f = |r: &mut &[u8]| f32::from_le_bytes(take(r));
        let rgb = |a: [u8; 4], power: f32| {
            let c = |n: usize| (a[n] as f32 / 255.).powf(power);
            [c(0), c(1), c(2), a[3] as f32]
        };
        let mut header = &DATA[8..20];
        let [homes, towers, count] = [0; 3].map(|_| u32::from_le_bytes(take(&mut header)));
        assert_eq!((homes, count), (40, 1830));
        let models = (0..homes + towers)
            .map(|_| {
                let nv = u32::from_le_bytes(take(&mut src));
                let ni = u32::from_le_bytes(take(&mut src));
                let (w, d, h) = (f(&mut src), f(&mut src), f(&mut src));
                let vertices = (0..nv)
                    .map(|_| {
                        let p = [0.; 3].map(|_| i16::from_le_bytes(take(&mut src)) as f32 / 100.);
                        let mut paint = rgb(take(&mut src), 2.2);
                        if paint[3] == 32. {
                            paint[3] = 37.;
                        }
                        Vertex {
                            p,
                            n: [0.6, -0.8, 0.],
                            paint,
                            part: 3.51,
                        }
                    })
                    .collect();
                let indices = (0..ni)
                    .map(|_| u16::from_le_bytes(take(&mut src)) as u32)
                    .collect();
                Model {
                    w,
                    d,
                    h,
                    vertices,
                    indices,
                }
            })
            .collect();
        let sites = (0..count)
            .map(|_| Site {
                xyz: Vec3::from_array([0.; 3].map(|_| f(&mut src))),
                dims: [f(&mut src), f(&mut src)],
                yaw: f(&mut src),
                model: u32::from_le_bytes(take(&mut src)) as usize,
                paint: [0; 2].map(|_| rgb(take(&mut src), 2.)),
            })
            .collect();
        assert!(src.is_empty());
        Library { models, sites }
    })
}
pub(crate) fn models() -> &'static [Model] {
    &library().models
}
pub(super) fn capacity() -> (usize, usize) {
    library().sites.iter().fold((0, 0), |(v, i), s| {
        let m = &models()[s.model];
        (v + m.vertices.len(), i + m.indices.len())
    })
}
impl Mesh {
    pub(super) fn homes(&mut self) {
        for s in &library().sites {
            let id=super::buildings::lookup("kit",s.xyz.x,s.xyz.z);
            if super::buildings::edit(id).is_some_and(|c|c.finish==5){continue}
            let start=self.vertices.len();let shells=self.shells.len();
            self.build_kit(s.xyz, s.yaw, s.model, s.dims, Some(s.paint));
            self.mark(start,id);self.adjust_shells(shells,id);self.adjust_entry(id);
        }
    }
    pub(crate) fn build_kit(
        &mut self,
        origin: Vec3,
        yaw: f32,
        id: usize,
        [w, d]: [f32; 2],
        paint: Option<[[f32; 4]; 2]>,
    ) {
        let first_index = self.indices.len();
        let m = &models()[id];
        let (s, c) = yaw.sin_cos();
        let x = Vec3::new(c, 0., s);
        let z = Vec3::new(-s, 0., c);
        let start = self.vertices.len() as u32;
        let mut tint = m.vertices[0].paint;
        for &raw in &m.vertices {
            let mut v = raw;
            let [u, y, t] = v.p;
            v.p = (origin + x * (u * w / m.w) + z * (t * d / m.d) + Vec3::Y * y).to_array();
            let k = v.paint[3] as u8;
            if k == 37 || (1..=5).contains(&k) {
                v.paint[3] += super::district::ORDINARY;
            }
            if matches!(k, 43 | 44) {
                if let Some(p) = paint {
                    v.paint = p[0]
                }
                tint = v.paint;
            }
            if k == 45 {
                if let Some(p) = paint {
                    v.paint = p[1]
                }
            }
            if matches!(k,1..=5|38|43..=45) || y > m.h - 0.4 {
                v.part = 3.52;
            }
            self.vertices.push(v);
        }
        self.indices.extend(m.indices.iter().map(|i| start + i));
        self.day_site(first_index, "kit", origin, id as u32);
        if id < 40 {
            self.entries.push(super::streets::Entry::new(origin,x,w,d,"kit"));
        }
        self.reflector(
            origin + Vec3::Y * m.h * 0.44,
            Vec3::new(w, m.h * 0.88, d),
            x,
            tint,
        );
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn normalized_housing() {
        let l = library();
        assert!(l.models.len() > 40);
        for m in &l.models {
            assert!(
                m.w > 1. && m.d > 1. && m.h > 4. && m.vertices.iter().any(|v| v.paint[3] == 37.)
            );
            assert!(m.indices.iter().all(|&i| (i as usize) < m.vertices.len()));
        }
        for s in &l.sites {
            assert!(s.model < 40 && s.xyz.is_finite() && s.paint[1][3] == 45.);
        }
    }
}
