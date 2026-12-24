from pathlib import Path
f=Path('graphics/src/gpu/crowns.rs')
s=f.read_text().replace('use std::cell::Cell;', 'use std::cell::{Cell, RefCell};')
s=s.replace('    key: Cell','    bins: RefCell<Vec<Vec<Stem>>>,\n    key: Cell')
insert=s[s.index('                let [x, y, z, data]'):s.index('            };\n            for &tree')]
s=s[:s.index('        if self.key.replace')] + '''        let key = Some((cell, time, resident));
        if self.key.get() != key {
            let mut bins = self.bins.borrow_mut();
            bins.resize_with(HEADERS, Vec::new);
            let mut insert = |stem| scatter(&mut bins, stem, center, axis, up, sun, origin);
''' + s[s.index('            for &tree'):]
s=s[:s.index('            let mut words')] + '''            let bytes = truncate(&mut bins);
            if let Some(mut staging) =
                queue.write_buffer_with(buffer, 0, wgpu::BufferSize::new(bytes as u64).unwrap())
            {
                write_bins(&mut bins, staging.as_mut());
            } else {
                // Some adapters do not expose a writable staging view.
                let mut data = vec![0; bytes];
                write_bins(&mut bins, &mut data);
                queue.write_buffer(buffer, 0, &data);
            }
            self.key.set(key);
        }
        origin
    }
}

fn scatter(bins: &mut [Vec<Stem>], stem: Stem, center: Vec3, axis: Vec3,
           up: Vec3, sun: Vec3, origin: Vec2) {
''' + insert+'''}

const STRIDE: usize = std::mem::size_of::<Stem>();
const PER_CELL: usize = 29;
const _: () = assert!(HEADERS * (1 + PER_CELL) <= WORDS);

// Keep the prior insertion order, tie-breaks and 29-tree cap, even on
// dense slopes. Only allocate staging for the entries we will actually use.
fn truncate(bins: &mut [Vec<Stem>]) -> usize {
    let mut total = HEADERS;
    for bin in bins {
        if bin.len() > PER_CELL {
            bin.select_nth_unstable_by(PER_CELL, |a, b| {
                ((b[3] as u32) & 511).cmp(&((a[3] as u32) & 511))
            });
            bin.truncate(PER_CELL);
        }
        total += bin.len();
    }
    total * STRIDE
}

// Write both sections without reading staging memory or assuming alignment.
// Retain only small buckets. Scratch payload stays below 4 MiB even after
// visiting every patch of dense forest, plus the fixed Vec headers.
fn write_bins(bins: &mut [Vec<Stem>], dest: &mut [u8]) {
    let (headers, body) = dest.split_at_mut(HEADERS * STRIDE);
    let mut offset = 0;
    for (header, bin) in headers.chunks_exact_mut(STRIDE).zip(bins) {
        let word = [(HEADERS + offset / STRIDE) as f32, bin.len() as f32, 0., 0.];
        header.copy_from_slice(bytemuck::bytes_of(&word));
        let end = offset + bin.len() * STRIDE;
        body[offset..end].copy_from_slice(bytemuck::cast_slice(bin));
        offset = end;
        if bin.capacity() > 16 {
            *bin = Vec::new();
        } else {
            bin.clear();
        }
    }
    debug_assert_eq!(offset, body.len());
}

''' + s[s.index('#[test]\nfn all_tree_species'):]
s=s.replace('below 4 MiB','at or below 4 MiB')
s+=r'''
#[cfg(test)]
mod parity {
    use super::*;
    use crate::period::TimeOfDay;

    // Frozen Build 164 encoder including the CPU copy into staging.
    fn legacy(bins: &mut [Vec<Stem>], out: &mut Vec<u8>) {
        let mut words = vec![[0.; 4]; HEADERS];
        for (i, bin) in bins.iter_mut().enumerate() {
            if bin.len() > 29 {
                bin.select_nth_unstable_by(29, |a,b| {
                    ((b[3] as u32) & 511).cmp(&((a[3] as u32) & 511))
                });
                bin.truncate(29);
            }
            words[i] = [words.len() as f32, bin.len() as f32, 0., 0.];
            words.extend_from_slice(bin);
        }
        out.clear();
        out.extend_from_slice(bytemuck::cast_slice(&words));
    }

    #[test]
    fn exact_offsets_selection_ties_and_empty_rebuild() {
        let mut bins = vec![Vec::new(); HEADERS];
        for n in [0, 1, 28, 29, 30, 64, 513] {
            for (i, index) in [0, 1, HEADERS-1].into_iter().enumerate() {
                for j in 0..n {
                    bins[index].push([i as f32,j as f32,-1.,(j%8) as f32]);
                }
            }
            let mut expected = vec![];
            legacy(&mut bins.clone(), &mut expected);
            let bytes = truncate(&mut bins);
            let mut out = vec![255; bytes+1];
            write_bins(&mut bins, &mut out[1..]);
            assert_eq!(out[0], 255);
            assert!(out[1..] == expected);
            assert!(bins.iter().all(|b| b.is_empty() && b.capacity() <= 16));
        }
    }

    #[test]
    #[ignore = "CPU benchmark. Uses the same terrain stream source as flight."]
    #[cfg(not(feature="survey143"))]
    fn crown_rebuild_cpu() {
        use std::time::Instant;
        let mut input = Vec::new();
        // Sample real tree instances in a 4x4 tile region. No GPU timing.
        let center = Vec3::new(-1536., 128., -1024.);
        for j in -3..=0 {
            for i in -4..=-1 {
                let id = (world::SIDE/2).checked_add_signed(j).unwrap()*world::SIDE
                    + (world::SIDE/2).checked_add_signed(i).unwrap();
                let m = world::detailed_map(id,TimeOfDay::Day.bake(),Some(127));
                input.extend(stems(&m));
            }
        }
        assert!(input.len() > 100);
        let mut reuse = vec![Vec::new(); HEADERS];
        let mut new = vec![];
        let mut old = vec![];
        let mut samples = [vec![],vec![]];
        for k in 0..44 {
            let sun = [TimeOfDay::Day,TimeOfDay::Dusk,TimeOfDay::Sunset][k%3].sun();
            let axis = sun.cross(Vec3::Y).normalize();
            let up = axis.cross(sun);
            let eye = center + Vec3::X * ((k%4) as f32 * 128.);
            let origin = Vec2::new(eye.dot(axis),eye.dot(up));
            let fill = |bins: &mut [Vec<Stem>]| {
                for &stem in &input { scatter(bins, stem, eye, axis, up, sun, origin); }
            };
            for which in [k%2,1-k%2] {
                let t=Instant::now();
                if which==0 {
                    let mut bins=vec![Vec::new();HEADERS];
                    fill(&mut bins);
                    legacy(&mut bins, &mut old);
                } else {
                    fill(&mut reuse);
                    new.resize(truncate(&mut reuse),0);
                    write_bins(&mut reuse,&mut new);
                }
                if k>=4 { samples[which].push(t.elapsed().as_micros()); }
            }
            assert!(old == new);
            assert!(new.len() > HEADERS*STRIDE);
        }
        eprintln!("trees={} rebuilt=44 byte_match=44",input.len());
        for (n,row) in samples.iter_mut().enumerate() {
            row.sort_unstable();
            eprintln!("{} n={} lower_median_us={} p95_us={} sorted_us={row:?}",["before","after"][n],row.len(),row[19],row[37]);
        }
    }
}
'''
f.write_text(s)
