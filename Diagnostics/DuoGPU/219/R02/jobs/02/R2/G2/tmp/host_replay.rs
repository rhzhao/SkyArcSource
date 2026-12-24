// Stand-in for Metal Shared memory. check.py inserts the exact patched
// concatenate function and build call site. No SDK, devices or GPU work.
use std::cell::UnsafeCell;
#[path="gb219.rs"] mod g2;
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
        let g2_generation = g2_generation::next("replay");
        let marks = if g2_generation != 0 && points.length() == (total * 36) as u64 {
            // SAFETY: concatenate initialized exactly 3 * total packed
            // float3s before the first GPU read of this Shared allocation.
            let soup = unsafe {
                std::slice::from_raw_parts(points.contents().cast::<[f32; 3]>(), total * 3)
            };
            g2::build(soup, total, g2_generation)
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
    
    // Caller retains this Trace (including slots 2/3) until completion.
    fn g2_replay_sizes(&self, count: u32) -> Option<[u32; 4]> {
        if self.g2_generation == 0 || count == 0 {
            return None;
        }
        Some([
            self.rays.triangles() as u32,
            self.surfaces.length() as u32,
            self.g2_generation,
            count,
        ])
    }

}

fn main(){
    let mode="replay";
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
    assert!(off.g2_replay_sizes(1).is_none());
    assert_eq!(b.g2_replay_sizes(2),Some([2,80,b.g2_generation,2]));
    assert_eq!(c.g2_replay_sizes(3),Some([2,32,c.g2_generation,3]));
    assert_eq!(a.surfaces.words()[8],5);
    assert_eq!(b.surfaces.words()[8],0);
    assert_eq!(b.surfaces.words()[16],b.g2_generation);
    assert_eq!(run(66000.,0).unwrap().surfaces.words(),off.surfaces.words());
    println!("PASS {mode} extracted host / default, malformed switch, opt-in / original AS and material prefix / fresh generation / allocation fallback");
}
