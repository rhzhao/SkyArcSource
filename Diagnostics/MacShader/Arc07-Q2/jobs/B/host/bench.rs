//! bench <dir of NN.v and NN.i> > selector.csv. CPU only, std only.
//! Three ways to choose per upload, on the same bytes:
//!   r1    host2/host3 mac_clean: widen indices, then the withdrawn r1 model
//!   copy  widen indices, then the r2 rule
//!   r2    this patch: the r2 rule on the raw bytes
//! r1 to r2 changes the rule and the copy together. copy to r2 is the copy alone.
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
use std::time::Instant;
#[path = "../../../work/host2/graphics/src/apple/mac_clean.rs"]
#[allow(dead_code)]
mod old;
#[path = "src/mac_clean.rs"]
#[allow(dead_code)]
mod new;
#[path = "src/mac_b_route.rs"]
#[allow(dead_code)]
mod route;

struct Count;
static BYTES: AtomicU64 = AtomicU64::new(0);
unsafe impl GlobalAlloc for Count {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 { BYTES.fetch_add(l.size() as u64, Relaxed); System.alloc(l) }
    unsafe fn alloc_zeroed(&self, l: Layout) -> *mut u8 { BYTES.fetch_add(l.size() as u64, Relaxed); System.alloc_zeroed(l) }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 { BYTES.fetch_add(n as u64, Relaxed); System.realloc(p, l, n) }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) { System.dealloc(p, l) }
}
#[global_allocator]
static A: Count = Count;

fn widen(raw: &[u8], width: usize) -> Vec<u32> {
    raw.chunks_exact(width).map(|b| b.iter().rev().fold(0, |a, &x| a << 8 | u32::from(x))).collect()
}
/// Answer, milliseconds and bytes requested from the allocator.
fn once(f: &dyn Fn() -> Option<bool>) -> (Option<bool>, f64, u64) {
    let (b, t) = (BYTES.load(Relaxed), Instant::now());
    let r = std::hint::black_box(f());
    let ms = t.elapsed().as_secs_f64() * 1e3;
    (r, ms, BYTES.load(Relaxed) - b)
}
fn main() {
    let dir = std::env::args().nth(1).expect("directory of page bytes");
    println!("page,width,triangles,r1,r2,r1_ms,copy_ms,r2_ms,r1_alloc,copy_alloc,r2_alloc");
    let mut sum = [0f64; 3];
    for page in 1..=22 {
        let read = |x: &str| std::fs::read(format!("{dir}/{page:02}.{x}")).unwrap();
        let (v, wide) = (read("v"), read("i"));
        // The host uploads u16 when the page has at most 65536 vertices.
        let host = if v.len() / 24 <= 65536 { 2 } else { 4 };
        for width in [2usize, 4] {
            if width < host { continue; }
            let i: Vec<u8> = wide.chunks_exact(4).flat_map(|b| b[..width].iter().copied()).collect();
            let run: [&dyn Fn() -> Option<bool>; 3] = [
                &|| old::choose(&v, &i, width).fb,
                &|| route::select(&v, &widen(&i, width)).map(|d| d.fb),
                &|| new::choose(&v, &i, width).fb,
            ];
            let mut ms: [Vec<f64>; 3] = Default::default();
            let mut kept: [Option<(Option<bool>, u64)>; 3] = [None; 3];
            for round in 0..9 {
                for k in 0..3 {
                    let k = if round % 2 == 0 { k } else { 2 - k };
                    let (r, t, bytes) = once(run[k]);
                    ms[k].push(t);
                    assert_eq!(*kept[k].get_or_insert((r, bytes)), (r, bytes), "page {page} is not repeatable");
                }
            }
            let mid = ms.map(|mut m| { m.sort_by(f64::total_cmp); m[4] });
            let [r1, copy, r2] = kept.map(Option::unwrap);
            assert!(r1.0.is_some() && r2.0.is_some(), "page {page} was refused");
            assert_eq!(copy.0, r2.0, "page {page}: raw and widened disagree");
            assert_eq!(r2.1, 0, "page {page}: the selector allocated");
            if width == host { for k in 0..3 { sum[k] += mid[k]; } }
            let bit = |x: Option<bool>| u8::from(x.unwrap());
            println!("{page},{width},{},{},{},{:.3},{:.3},{:.3},{},{},{}", i.len() / width / 3, bit(r1.0), bit(r2.0),
                mid[0], mid[1], mid[2], r1.1, copy.1, r2.1);
        }
    }
    eprintln!("22 pages at host width, median ms summed: r1 {:.2}, copy {:.2}, r2 {:.2}. r2 allocated 0 bytes", sum[0], sum[1], sum[2]);
}
