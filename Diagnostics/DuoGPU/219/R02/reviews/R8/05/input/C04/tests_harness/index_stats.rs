// J05-R6-01 offline statistics on a real page dump (tools/dump_page.py):
// GPU index width (u16 iff vertices <= 65536, geometry.rs), max index,
// restart exposure (a u16 page whose index 0xFFFF is referenced), and for
// u32 pages the indices in parents whose referenced span <= 65535 (relative
// index <= 65534, i.e. never 0xFFFF) -- an upper bound of what baseVertex +
// u16 could narrow, since merged A draws only widen spans. No reorder.
use std::io::Read;
fn main() {
    let path = std::env::args().nth(1).expect("page.bin");
    let mut b = Vec::new();
    std::fs::File::open(&path).unwrap().read_to_end(&mut b).unwrap();
    let rd = |at: &mut usize| { let v = u32::from_le_bytes(b[*at..*at + 4].try_into().unwrap()); *at += 4; v };
    let mut at = 0usize;
    let nv = rd(&mut at) as usize;
    at += nv * 16;
    let mut u = || rd(&mut at);
    let ni = u() as usize;
    let ix: Vec<u32> = (0..ni).map(|_| u()).collect();
    let nt = u() as usize;
    let tiles: Vec<(u32, u32)> = (0..nt).map(|_| { let a = u(); let e = u(); let _r = u(); (a, e) }).collect();
    let width = if nv <= 65536 { 2 } else { 4 };
    let max = ix.iter().copied().max().unwrap_or(0);
    let restart = width == 2 && ix.iter().any(|&i| i == 0xFFFF);
    let (mut narrow_ix, mut narrow_parents) = (0u64, 0usize);
    for &(a, e) in &tiles {
        let s = &ix[a as usize..e as usize];
        if s.is_empty() { continue; }
        let (lo, hi) = s.iter().fold((u32::MAX, 0), |(l, h), &i| (l.min(i), h.max(i)));
        if hi - lo <= 65534 { narrow_ix += s.len() as u64; narrow_parents += 1; }
    }
    let page_span_ok = width == 4 && max - ix.iter().copied().min().unwrap_or(0) <= 65534;
    println!("{path} verts={nv} indices={ni} width={width} max_index={max} u16_restart_exposed={restart} parents={nt} u32_narrowable_parents={} u32_narrowable_indices={} whole_page_narrowable={page_span_ok}",
        if width == 4 { narrow_parents } else { 0 }, if width == 4 { narrow_ix } else { 0 });
}
