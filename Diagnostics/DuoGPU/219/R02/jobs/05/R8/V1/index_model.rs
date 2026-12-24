// Streaming read-only KOVIK005 census. No geometry or renderer is constructed.
// Every face has its own vertices. Both triangles of a quad have the same first
// vertex and therefore the same Mesh::cluster key. Keep exactly one extent per
// bin instead of constructing millions of draws or an alternate index buffer.
use flate2::read::ZlibDecoder;
use std::collections::BTreeMap;
use std::io::{BufReader, Read};
use std::path::Path;

fn take<const N: usize>(src: &mut impl Read) -> [u8; N] {
    let mut bytes = [0; N];
    src.read_exact(&mut bytes).unwrap();
    bytes
}
#[derive(Default)]
struct Bin {
    first: u32,
    last: u32,
    nv: u32,
    ni: u32,
    hits: u32,
    ribbons: u32,
}
#[derive(Default)]
struct Page {
    bins: BTreeMap<(u8, i32, i32), Bin>,
    vertices: u32,
}
impl Page {
    fn face(&mut self, tag: u8, k: u8, p: [f32; 3], n: u32) {
        assert!(p.iter().all(|v| v.is_finite()) && tag <= 3 && (3..=4).contains(&n));
        // After cluster() restores part=3.5 the material must still fit i8.
        assert_eq!((k as f32 as i8 as f32).to_bits(), (k as f32).to_bits());
        let key = (
            tag,
            (p[0] / 448.).floor() as i32,
            (p[2] / 448.).floor() as i32,
        );
        let b = self.bins.entry(key).or_default();
        let i = self.vertices;
        if b.ni == 0 {
            b.first = i;
        }
        b.nv += n;
        if (24..=27).contains(&k) {
            b.ribbons += n;
        }
        b.last = i + n - 1;
        for &offset in &[0u32, 1, 2, 0, 2, 3][..((n - 2) * 3) as usize] {
            b.hits += u32::from(i + offset == 65535);
            b.ni += 1;
        }
        self.vertices += n;
    }
    fn emit(&mut self, district: usize, page: &mut u32) {
        if self.vertices == 0 {
            return;
        }
        *page += 1;
        let mut cursor = 0;
        for (tile, ((lod, x, z), b)) in self.bins.iter().enumerate() {
            let end = cursor + b.ni;
            assert!(b.last < self.vertices && b.first <= b.last && b.ni % 3 == 0);
            println!(
                "{district},{page},{tile},{lod},{x},{z},{cursor},{end},{},{},{},{},{},{}",
                b.nv, self.vertices, b.first, b.last, b.hits, b.ribbons
            );
            cursor = end;
        }
        *self = Self::default();
    }
}
fn main() {
    let mut global = 0;
    println!("district,page,tile,lod,cell_x,cell_z,start,end,unique_vertices,page_vertices,min_ix,max_ix,refs_65535,ribbon_vertices");
    for (di, file) in std::env::args().skip(1).enumerate() {
        let path = Path::new(&file);
        let mut reader =
            BufReader::with_capacity(65536, ZlibDecoder::new(std::fs::File::open(path).unwrap()));
        assert_eq!(&take::<8>(&mut reader), b"KOVIK005");
        let [faces, nv, ni] = std::array::from_fn(|_| u32::from_le_bytes(take(&mut reader)));
        let mut counts = (0u32, 0u32);
        let mut page = Page::default();
        for _ in 0..faces {
            if page.vertices >= 1_000_000 {
                page.emit(di + 1, &mut global);
            }
            let [n, detail, k, _, _, _] = take::<6>(&mut reader);
            assert!(n == 3 || n == 4);
            let mut face = [0u8; 60];
            let bytes = 12 * (n as usize + usize::from((24..=27).contains(&k)));
            reader.read_exact(&mut face[..bytes]).unwrap();
            let point = std::array::from_fn(|j| {
                f32::from_le_bytes(face[j * 4..j * 4 + 4].try_into().unwrap())
            });
            page.face(detail, k, point, u32::from(n));
            counts.0 += u32::from(n);
            counts.1 += u32::from(n - 2) * 3;
        }
        assert_eq!(counts, (nv, ni));
        page.emit(di + 1, &mut global);
        // Consume the metadata tail only to check the compressed stream.
        std::io::copy(&mut reader, &mut std::io::sink()).unwrap();
    }
    assert_eq!(global, 22);
}
