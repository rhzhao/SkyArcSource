use std::{
    collections::{HashMap, HashSet},
    fs,
};
fn main() {
    let risk = fs::read_to_string("orig-risk.csv")
        .unwrap()
        .lines()
        .skip(1)
        .map(|l| {
            let mut a = l.split(',');
            (
                a.next().unwrap().parse::<usize>().unwrap(),
                a.next().unwrap().parse::<usize>().unwrap(),
            )
        })
        .collect::<HashSet<_>>();
    fs::create_dir("data/gate").unwrap();
    for i in 0..23 {
        let mut b = fs::read(format!("data/orig/page{i:02}.lod")).unwrap();
        let m = u32::from_le_bytes(b[8..12].try_into().unwrap()) as usize;
        let mut up = HashMap::<[u8; 20], f32>::new();
        let rows = &mut b[40..40 + 72 * m];
        let key = |a: &[u8], j: usize| -> [u8; 20] {
            let mut k = [0; 20];
            k[..16].copy_from_slice(&a[j..j + 16]);
            k[16..].copy_from_slice(&a[48 + (j - 16) / 4..52 + (j - 16) / 4]);
            k
        };
        for (j, a) in rows.chunks_exact(72).enumerate() {
            if risk.contains(&(i, j)) {
                up.insert(key(a, 16), 2.2);
            }
        }
        for a in rows.chunks_exact(72) {
            if let Some(&v) = up.get(&key(a, 16)) {
                let k = key(a, 32);
                let val = f32::from_le_bytes(k[16..].try_into().unwrap());
                if val <= v {
                    let z = up.entry(k).or_default();
                    *z = z.max(v + 0.001);
                }
            }
        }
        for a in rows.chunks_exact_mut(72) {
            for j in [16, 32] {
                if let Some(&v) = up.get(&key(a, j)) {
                    let o = 48 + (j - 16) / 4;
                    let old = f32::from_le_bytes(a[o..o + 4].try_into().unwrap());
                    a[o..o + 4].copy_from_slice(&old.max(v).to_le_bytes());
                }
            }
            assert!(
                f32::from_le_bytes(a[48..52].try_into().unwrap())
                    < f32::from_le_bytes(a[52..56].try_into().unwrap())
            );
        }
        fs::write(format!("data/gate/page{i:02}.lod"), b).unwrap()
    }
}
