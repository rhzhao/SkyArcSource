// Stand-in for Metal Shared memory. check.py inserts the exact patched
// concatenate function and build call site. No SDK, devices or GPU work.
use std::cell::UnsafeCell;
#[path = "gb219.rs"]
mod gb219;
mod bytemuck {
    pub trait Pod {}
    impl Pod for u32 {}
    impl Pod for [f32; 3] {}
    impl Pod for [f32; 4] {}
    pub fn cast_slice<T: Pod>(v: &[T]) -> &[u8] {
        // Fixture implements Pod only for initialized, padding-free words.
        unsafe { std::slice::from_raw_parts(v.as_ptr().cast::<u8>(), std::mem::size_of_val(v)) }
    }
}

const CLASSES: usize = 5;
struct DeviceRef {
    reject_length: u64,
}
struct Buffer(UnsafeCell<Vec<u32>>);
impl Buffer {
    fn contents(&self) -> *mut u32 {
        unsafe { (*self.0.get()).as_mut_ptr() }
    }
    fn length(&self) -> u64 {
        unsafe { (&*self.0.get()).len() as u64 * 4 }
    }
    fn words(&self) -> &[u32] {
        unsafe { &*self.0.get() }
    }
}

fn shared(d: &DeviceRef, n: u64) -> Result<Buffer, String> {
    assert_eq!(n % 4, 0);
    if n == d.reject_length {
        return Err("fixture allocation failure".into());
    }
    Ok(Buffer(UnsafeCell::new(vec![0; n as usize / 4])))
}

struct Rays;
impl Rays {
    fn build_buffer(_: &DeviceRef, _: (), _: (), p: Buffer, n: usize) -> Result<Buffer, String> {
        assert_eq!(p.length(), n as u64 * 36);
        Ok(p)
    }
}

#[derive(Default)]
struct Store {
    points: Vec<[f32; 3]>,
    surfaces: Vec<[f32; 4]>,
}
struct Builder {
    classes: [Store; CLASSES],
}
impl Builder {
    fn finish(mut self, d: &DeviceRef) -> Result<(Buffer, Buffer), String> {
        let total = self.classes.iter().map(|s| s.surfaces.len()).sum::<usize>();
        let (q, gate) = ((), ());
        let points = concatenate(
            d,
            total * 3,
            self.classes
                .each_mut()
                .map(|v| std::mem::take(&mut v.points)),
            &[],
        )?;
        // SAFETY: concatenate filled exactly 3*total packed float3s in
        // fresh shared storage. The CPU borrow ends before the first GPU
        // submission. Use this exact soup, never a separate scene lookup.
        let marks = if points.length() == (total * 36) as u64 {
            let soup = unsafe {
                std::slice::from_raw_parts(points.contents().cast::<[f32; 3]>(), total * 3)
            };
            gb219::build(soup, total)
        } else {
            None
        };
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(
            d,
            total,
            self.classes.map(|v| v.surfaces),
            marks.as_deref().unwrap_or_default(),
        )?;
        drop(marks);
        Ok((rays, surfaces))
    }
}
fn concatenate<T: bytemuck::Pod>(
    d: &DeviceRef,
    count: usize,
    chunks: [Vec<T>; CLASSES],
    tail: &[u32],
) -> Result<Buffer, String> {
    let bytes = count
        .checked_mul(std::mem::size_of::<T>())
        .ok_or("ray: allocation overflow")?;
    let extra: &[u8] = bytemuck::cast_slice(tail);
    let (out, append) = if extra.is_empty() {
        (shared(d, bytes as u64)?, false)
    } else {
        match bytes
            .checked_add(extra.len())
            .and_then(|n| shared(d, n as u64).ok())
        {
            Some(buffer) => (buffer, true),
            None => (shared(d, bytes as u64)?, false),
        }
    };
    let mut offset = 0;
    for chunk in chunks {
        let src: &[u8] = bytemuck::cast_slice(&chunk);
        assert!(src.len() <= bytes - offset);
        // SAFETY: the new Shared allocation has no GPU users. The checked
        // range belongs to this chunk only, and the sources are distinct.
        unsafe {
            std::ptr::copy_nonoverlapping(
                src.as_ptr(),
                out.contents().cast::<u8>().add(offset),
                src.len(),
            );
        }
        offset += src.len();
    }
    assert_eq!(offset, bytes);
    if append {
        // SAFETY: append is set only for the checked extended allocation.
        // No existing material byte is overwritten or moved.
        unsafe {
            std::ptr::copy_nonoverlapping(
                extra.as_ptr(),
                out.contents().cast::<u8>().add(bytes),
                extra.len(),
            );
        }
    }
    Ok(out)
}



fn run(z: f32, reject_length: u64) -> Result<(Buffer, Buffer), String> {
    let mut classes: [Store; CLASSES] = Default::default();
    for (i, depth) in [(0, 6.), (3, z)] {
        classes[i].points = vec![[0., 0., depth], [4., 0., depth], [0., 4., depth]];
        classes[i].surfaces = vec![[0.25, 0.5, 0.75, if i == 0 { 32. } else { 37. }]];
    }
    Builder { classes }.finish(&DeviceRef { reject_length })
}
fn main() {
    let (old, a) = run(7., 0).unwrap();
    let (new, b) = run(6.001, 0).unwrap();
    let (fallback, c) = run(6.001, 68).unwrap();
    assert_eq!(a.length(), 68);
    assert_eq!(b.length(), 68);
    assert_eq!(c.length(), 32);
    assert_eq!(a.words()[8], 5); // 01 01
    assert_eq!(b.words()[8], 0);
    assert_eq!(old.words()[11], 7f32.to_bits());
    assert_eq!(new.words()[11], 6.001f32.to_bits());
    assert_eq!(new.words(), fallback.words());
    assert_eq!(&a.words()[..8], c.words());
    assert_eq!(&b.words()[..8], c.words());
    assert_eq!(c.words()[3], 32f32.to_bits());
    assert_eq!(c.words()[7], 37f32.to_bits());
    assert_eq!(&b.words()[12..], &[0x47423231, 2, 1, !0x47423231u32, 0]);
    let (_, bad) = run(66000., 0).unwrap();
    assert_eq!(bad.words(), c.words());
    assert!(run(7., 72).is_err());
    println!("PASS extracted host / empty classes / original AS order / byte-identical surface prefix / move / allocation fallback");
}
