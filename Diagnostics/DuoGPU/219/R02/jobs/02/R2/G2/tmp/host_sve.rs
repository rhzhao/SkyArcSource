// Stand-in for Metal Shared memory. check.py inserts the exact patched
// concatenate function and build call site. No SDK, devices or GPU work.
use std::cell::UnsafeCell;
#[path="sve219.rs"] mod g2;
#[path = "generation.rs"]
mod g2_generation;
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
    fn finish(mut self, d: &DeviceRef) -> Result<Trace, String> {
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
        let g2_generation = g2_generation::next("sve");
        let marks = if g2_generation != 0 && points.length() == (total * 36) as u64 {
            g2::build(
                self.classes.iter().flat_map(|v| v.surfaces.iter()),
                total,
                g2_generation,
            )
        } else {
            None
        };
        if g2_generation != 0 && marks.is_none() {
            eprintln!("G2 fallback: no proof for generation {g2_generation}");
        }
        let rays = Rays::build_buffer(d, q, gate, points, total)?;
        let surfaces = concatenate(
            d,
            total,
            self.classes.map(|v| v.surfaces),
            marks.as_deref().unwrap_or_default(),
        )?;
        drop(marks);
        Ok(Trace{rays, surfaces, g2_generation})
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
            None => {
                eprintln!("G2 fallback: optional surface extension unavailable");
                (shared(d, bytes as u64)?, false)
            }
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



fn run(z: f32, reject_length: u64) -> Result<Trace, String> {
    let mut classes: [Store; CLASSES] = Default::default();
    for (i, depth) in [(0, 6.), (3, z)] {
        classes[i].points = vec![[0., 0., depth], [4., 0., depth], [0., 4., depth]];
        classes[i].surfaces = vec![[0.25, 0.5, 0.75, if i == 0 { 32. } else { 37. }]];
    }
    Builder { classes }.finish(&DeviceRef { reject_length })
}
struct Trace {
    rays:Buffer,
    surfaces:Buffer,
    g2_generation:u32,
}
impl Buffer {
    fn triangles(&self)->usize {self.length() as usize /36}
}
impl Trace {
    
    fn g2_bytes(&self) -> u32 {
        let n = self.rays.triangles();
        let original = n as u32 * 16;
        let bytes = self.surfaces.length() as usize;
        if self.g2_generation == 0 || bytes != 16 * (n + n.div_ceil(131072)) + 40 {
            return original;
        }
        // SAFETY: header is aligned and within the checked Shared allocation.
        // This Trace's material buffer is read-only after finish_fleet.
        let header = unsafe {
            std::slice::from_raw_parts(
                self.surfaces.contents().cast::<u8>().add(bytes - 40).cast::<u32>(),
                8,
            )
        };
        g2::verified_size(bytes, header, n, self.g2_generation).unwrap_or(original)
    }

}

fn main(){
    let mode="sve";
    std::env::remove_var("SKYARC_G2_219");
    let off=run(6.,0).unwrap();
    assert_eq!(off.surfaces.length(),32);
    assert_eq!(off.g2_generation,0);
    std::env::set_var("SKYARC_G2_219","unknown");
    assert_eq!(run(6.,0).unwrap().surfaces.length(),32);
    std::env::set_var("SKYARC_G2_219",mode);
    let a=run(7.,0).unwrap();
    let b=run(6.001,0).unwrap();
    assert!(a.g2_generation!=0 && b.g2_generation>a.g2_generation);
    let c=run(6.001,b.surfaces.length()).unwrap();
    assert_eq!(a.rays.words()[11],7f32.to_bits());
    assert_eq!(b.rays.words()[11],6.001f32.to_bits());
    assert_eq!(b.rays.words(),c.rays.words());
    assert_eq!(a.surfaces.length(),b.surfaces.length());
    assert_eq!(&a.surfaces.words()[..8],off.surfaces.words());
    assert_eq!(&b.surfaces.words()[..8],off.surfaces.words());
    assert_eq!(c.surfaces.words(),off.surfaces.words());
    assert_eq!(c.surfaces.words()[3],32f32.to_bits());
    assert_eq!(c.surfaces.words()[7],37f32.to_bits());
    assert!(run(7.,72).is_err());
    assert_eq!(off.g2_bytes(),32);
    assert_eq!(a.g2_bytes(),88);
    assert_eq!(b.g2_bytes(),88);
    assert_eq!(c.g2_bytes(),32);
    let mut stale=b;
    stale.g2_generation=a.g2_generation;
    assert_eq!(stale.g2_bytes(),32);
    println!("PASS {mode} extracted host / default, malformed switch, opt-in / original AS and material prefix / fresh generation / allocation fallback");
}
