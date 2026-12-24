// Stand-in for Metal Shared memory. check.py inserts the exact patched
// concatenate function and build call site. No SDK, devices or GPU work.
use std::cell::UnsafeCell;
// INSERT_MODULE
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
        // INSERT_BUILD
        Ok(Trace{rays, surfaces, g2_generation})
    }
}
// INSERT_CONCAT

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
    // INSERT_METHOD
}

fn main(){
    let mode="MODE";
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
    // INSERT_ASSERT
    println!("PASS {mode} extracted host / default, malformed switch, opt-in / original AS and material prefix / fresh generation / allocation fallback");
}
