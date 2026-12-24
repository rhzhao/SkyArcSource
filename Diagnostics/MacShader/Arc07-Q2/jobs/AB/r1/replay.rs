//! Offline CPU synthesis of Kovik immutable bytes for comparison to captured Mac CRCs.
//! Input is a sequence of zlib-decoded layers, each prefixed with a u64 byte count.
mod classify;
// A r1 is read-only. Verify its admission against original byte layout as well.
#[allow(dead_code)]
#[path = "../../A/r1/admit.rs"]
mod submitted;
use classify::{inspect_upload, KEEP_A1};
use glam::Vec3;
use std::{
    collections::BTreeMap,
    io::{self, Read},
};

fn take<const N: usize>(data: &mut &[u8]) -> [u8; N] {
    let (a, b) = data.split_at(N);
    *data = b;
    a.try_into().unwrap()
}
fn point(data: &mut &[u8]) -> [f32; 3] {
    std::array::from_fn(|_| f32::from_le_bytes(take(data)))
}
fn crc32(bytes: &[u8]) -> u32 {
    let table: [u32; 256] = std::array::from_fn(|i| {
        let mut c = i as u32;
        for _ in 0..8 {
            c = (c >> 1) ^ if c & 1 != 0 { 0xedb88320 } else { 0 };
        }
        c
    });
    !bytes.iter().fold(!0u32, |acc, b| {
        table[((acc as u8) ^ b) as usize] ^ (acc >> 8)
    })
}
fn to_point(v: &[u8], i: u32) -> Vec3 {
    let mut data = &v[24 * i as usize..];
    Vec3::from(point(&mut data))
}
#[derive(Default)]
struct Page {
    v: Vec<u8>,
    bins: BTreeMap<(u8, i32, i32), Vec<u32>>,
}
impl Page {
    fn finish(self, p: usize) {
        let nv = self.v.len() / 24;
        let width = if nv <= 65536 { 2 } else { 4 };
        let mut idx = vec![];
        let mut ranges = vec![];
        let mut expected = vec![];
        for (t, ((d, bx, bz), bin)) in self.bins.iter().enumerate() {
            let start = idx.len() / width;
            let mut hist = [0_u32; 128];
            let mut glass_area = [0_f64; 3];
            for tri in bin.chunks_exact(3) {
                let k = self.v[24 * tri[0] as usize + 15] as usize;
                hist[k] += 1;
                if let Some(j) = [32, 37, 63].iter().position(|&w| k == w) {
                    let [a, b, c] =
                        [tri[0], tri[1], tri[2]].map(|i| to_point(&self.v, i).as_dvec3());
                    glass_area[j] += (b - a).cross(c - a).length() * 0.5;
                }
                for i in tri {
                    idx.extend_from_slice(&i.to_le_bytes()[..width]);
                }
            }
            let end = idx.len() / width;
            ranges.push(start as u32..end as u32);
            expected.push(
                hist.iter()
                    .enumerate()
                    .filter(|(_, n)| **n != 0)
                    .fold(0_u128, |acc, (k, _)| acc | (1_u128 << k)),
            );
            let counts = hist
                .iter()
                .enumerate()
                .filter(|(_, n)| **n != 0)
                .map(|(k, n)| format!("{k}:{n}"))
                .collect::<Vec<_>>()
                .join("|");
            println!(
                "tile,{p},{t},{d},{bx},{bz},{start},{end},{counts},{:.6},{:.6},{:.6}",
                glass_area[0], glass_area[1], glass_area[2]
            );
        }
        let ni = idx.len() / width;
        let keys = inspect_upload(&self.v, &idx, nv, ni, width).unwrap();
        assert_eq!(KEEP_A1, submitted::KEEP);
        assert_eq!(
            keys.fits(KEEP_A1),
            submitted::admit(&self.v, &idx, width == 4)
        );
        let (rpage, masks) =
            classify::inspect_ranges(&self.v, &idx, nv, ni, width, ranges).unwrap();
        assert_eq!(keys, rpage);
        assert_eq!(&masks[..], &expected[..]);
        assert_eq!(keys.all, keys.indexed);
        let v31 = self.v.chunks_exact(24).filter(|r| r[15] == 31).count();
        let vcrc = crc32(&self.v);
        let icrc = crc32(&idx);
        println!(
            "page,{p},{nv},{v31},{vcrc},{icrc},{ni},{width},{:x},{:?},{}",
            keys.all,
            keys.hint(),
            keys.fits(KEEP_A1)
        );
    }
}
fn main() {
    assert_eq!(crc32(b"123456789"), 0xcbf43926);
    let mut stream = io::stdin().lock();
    let mut p = 0;
    for _ in 0..8 {
        let mut size = [0; 8];
        stream.read_exact(&mut size).unwrap();
        let mut layer = vec![0; u64::from_le_bytes(size) as usize];
        stream.read_exact(&mut layer).unwrap();
        let mut data = layer.as_slice();
        assert_eq!(&take::<8>(&mut data), b"KOVIK005");
        let [faces, nv, ni] = std::array::from_fn(|_| u32::from_le_bytes(take(&mut data)));
        let mut page = Page::default();
        let (mut vc, mut ic) = (0, 0);
        for _ in 0..faces {
            if page.v.len() >= 24_000_000 {
                p += 1;
                std::mem::take(&mut page).finish(p);
            }
            let [n, d, k, r, g, b] = take(&mut data);
            assert!(matches!(n, 3 | 4) && d <= 3 && k < 128);
            vc += n as u32;
            ic += 3 * (n as u32 - 2);
            let mut q = [[0_f32; 3]; 4];
            for v in &mut q[..n as usize] {
                *v = point(&mut data);
            }
            let ribbon = (24..=27).contains(&k);
            let [s, t, w] = if ribbon { point(&mut data) } else { [0.; 3] };
            let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
            let mut normal = [0_i8; 3];
            if (54..=60).contains(&k) {
                let [a, b, c] = [q[0], q[1], q[2]].map(Vec3::from);
                if let Some(u) = (b - a).cross(c - a).try_normalize() {
                    if u.to_array() != [0.6, -0.8, 0.] {
                        normal = u.to_array().map(|v| (v * 127.).round() as i8);
                    }
                }
            }
            let i = (page.v.len() / 24) as u32;
            for (j, v) in q[..n as usize].iter().enumerate() {
                let [u, v1, v2] = if ribbon {
                    [[s, s, t, t][j], [-0.5, 0.5, 0.5, -0.5][j] * w, w]
                } else {
                    [r, g, b]
                };
                for x in v {
                    page.v.extend_from_slice(&x.to_le_bytes());
                }
                page.v.extend(normal.map(|v| v as u8));
                page.v.push(k);
                page.v.extend_from_slice(&u.to_le_bytes());
                for a in [v1, v2] {
                    page.v
                        .extend_from_slice(&((a * 1024.).round() as i16).to_le_bytes());
                }
            }
            let bin = page
                .bins
                .entry((
                    d,
                    (q[0][0] / 448.).floor() as i32,
                    (q[0][2] / 448.).floor() as i32,
                ))
                .or_default();
            bin.extend_from_slice(&[i, i + 1, i + 2]);
            if n == 4 {
                bin.extend_from_slice(&[i, i + 2, i + 3]);
            }
        }
        assert_eq!((vc, ic), (nv, ni));
        p += 1;
        page.finish(p);
        for width in [12, 4, 9] {
            let n = u32::from_le_bytes(take(&mut data)) as usize;
            data = &data[n * width * 4..];
        }
        assert!(data.is_empty());
    }
    assert_eq!(p, 22);
    assert_eq!(stream.read(&mut [0]).unwrap(), 0);
}
