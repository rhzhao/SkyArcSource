#[allow(private_interfaces)] mod cpu{
include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3/scan.rs");
impl Mesh {
    pub(crate) fn face(&mut self, p: [Vec3; 4], col: [f32; 4], kind: f32) {
        let i = self.vertices.len() as u32;
        let n = (p[1] - p[0])
            .cross(p[2] - p[0])
            .normalize_or_zero()
            .to_array();
        self.vertices.extend(p.map(|v| Vertex {
            p: v.to_array(),
            n,
            paint: col,
            part: kind,
        }));
        self.indices.extend([i, i + 1, i + 2, i, i + 2, i + 3]);
    }
    fn block(&mut self, p: Vec3, d: Vec3, c: [f32; 4], kind: f32) {
        let (x, y, z) = (Vec3::X * d.x * 0.5, Vec3::Y * d.y, Vec3::Z * d.z * 0.5);
        for (a, b) in [(x, z), (-z, x), (-x, -z), (z, -x)] {
            self.face(
                [p + a + b, p + a - b, p + a - b + y, p + a + b + y],
                c,
                kind,
            );
        }
        self.face(
            [p + y - x - z, p + y - x + z, p + y + x + z, p + y + x - z],
            c,
            kind,
        );
    }
}
fn extra_lenses(m:&mut Mesh){
    for side in [-1., 1.] {
        let lens = if side < 0. { [1., 0.004, 0.001, 11.] } else { [0.002, 1., 0.045, 11.] };
        let base = Vec3::new(side * 7.956, -0.192, 1.94);
        m.block(base, Vec3::new(0.242, 0.174, 0.52), lens, 0.);
        let x = Vec3::X * 0.121;
        let z = Vec3::Z * 0.26;
        m.face([base-x-z, base+x-z, base+x+z, base-x+z], lens, 0.);
        let skin = |x: f32, z: f32| {
            Vec3::new(side*x, 0.080-0.051*(x-4.5)-0.05*(z-1.7), z)
        };
        for i in 0..3 {
            let a = 4.45 + 0.94 * i as f32;
            let b = a + 0.83;
            let mut strip = [skin(a,1.654),skin(a,1.746),skin(b,1.746),skin(b,1.654)];
            if side<0. {strip.reverse();}
            m.face(strip, [0.29,0.79,0.88,10.], 0.);
        }
    }
}
pub(super) fn port_clear(x: f32, z: f32) -> bool {
    if (560. ..1360.).contains(&x) && (-3880. ..-2680.).contains(&z) {
        const PORT: &[u8; 30000] = include_bytes!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas154/port.bin");
        let cell = (z + 3880.) as usize / 2 * 400 + (x - 560.) as usize / 2;
        return PORT[cell/8] & (1 << (cell%8)) != 0;
    }
    false
}
const JET:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/arc09.mesh";
const OUTFIT:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/outfit.mesh";
const FUSED:&str="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/work/f230/graphics/assets/atlas152/fused.z";

include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r3/other.rs");}
fn main(){cpu::run()}
