"""Builds tmp/h/t_dyn.rs: C03 R4dyn glue + real C05/C01 R4dyn files + minimal stubs (glam, flate2,
lab218, world). Checks wiring and signatures on the CPU only; stub maths is not the engine's."""
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; C = H.parent
c05 = pathlib.Path(sys.argv[1]); c01 = pathlib.Path(sys.argv[2]); out = C / "tmp/h"; out.mkdir(parents=True, exist_ok=True)
glue = (C / "src/dyn219.rs").read_text()
for a, b in [("bytemuck::", "crate::bytemuck::"), ("use glam::", "use crate::glam::"), ("flate2::", "crate::flate2::")]:
    glue = glue.replace(a, b)
(out / "glue.rs").write_text(glue)
(out / "t_dyn.rs").write_text(f'''#![allow(dead_code, unused)]
mod bytemuck {{
    pub unsafe trait Pod: Copy {{}}
    unsafe impl Pod for [f32; 4] {{}}
    unsafe impl Pod for crate::world::Vertex {{}}
    pub fn cast_slice<T: Pod>(v: &[T]) -> &[u8] {{ unsafe {{ std::slice::from_raw_parts(v.as_ptr() as *const u8, std::mem::size_of_val(v)) }} }}
}}
mod flate2 {{ pub struct Crc(u32); impl Crc {{ pub fn new() -> Self {{ Crc(0) }} pub fn update(&mut self, b: &[u8]) {{ for x in b {{ self.0 = self.0.rotate_left(5) ^ *x as u32; }} }} pub fn sum(&self) -> u32 {{ self.0 }} }} }}
mod glam {{
    use std::ops::*;
    #[derive(Clone, Copy, Debug, Default, PartialEq)] pub struct Vec3 {{ pub x: f32, pub y: f32, pub z: f32 }}
    impl Vec3 {{ pub const Y: Vec3 = Vec3 {{ x: 0., y: 1., z: 0. }}; pub fn new(x: f32, y: f32, z: f32) -> Self {{ Vec3 {{ x, y, z }} }}
        pub fn from_array(a: [f32; 3]) -> Self {{ Vec3::new(a[0], a[1], a[2]) }} pub fn to_array(self) -> [f32; 3] {{ [self.x, self.y, self.z] }}
        pub fn distance_squared(self, o: Vec3) -> f32 {{ let d = self - o; d.x * d.x + d.y * d.y + d.z * d.z }} pub fn length(self) -> f32 {{ self.distance_squared(Vec3::default()).sqrt() }} }}
    impl Sub for Vec3 {{ type Output = Vec3; fn sub(self, o: Vec3) -> Vec3 {{ Vec3::new(self.x - o.x, self.y - o.y, self.z - o.z) }} }}
    #[derive(Clone, Copy, Debug, Default)] pub struct Vec4(pub [f32; 4]);
    impl Vec4 {{ pub fn truncate(self) -> Vec3 {{ Vec3::new(self.0[0], self.0[1], self.0[2]) }} pub fn to_array(self) -> [f32; 4] {{ self.0 }} }}
    impl Add for Vec4 {{ type Output = Vec4; fn add(self, o: Vec4) -> Vec4 {{ Vec4([0, 1, 2, 3].map(|i| self.0[i] + o.0[i])) }} }}
    impl Sub for Vec4 {{ type Output = Vec4; fn sub(self, o: Vec4) -> Vec4 {{ Vec4([0, 1, 2, 3].map(|i| self.0[i] - o.0[i])) }} }}
    impl Div<f32> for Vec4 {{ type Output = Vec4; fn div(self, s: f32) -> Vec4 {{ Vec4(self.0.map(|x| x / s)) }} }}
    #[derive(Clone, Copy, Debug)] pub struct Mat4 {{ pub x_axis: Vec4, pub y_axis: Vec4, pub z_axis: Vec4, pub w_axis: Vec4 }}
    impl Mat4 {{ fn id() -> Self {{ Mat4 {{ x_axis: Vec4([1., 0., 0., 0.]), y_axis: Vec4([0., 1., 0., 0.]), z_axis: Vec4([0., 0., 1., 0.]), w_axis: Vec4([0., 0., 0., 1.]) }} }}
        pub fn perspective_infinite_reverse_rh(_: f32, _: f32, _: f32) -> Self {{ Self::id() }} pub fn look_at_rh(_: Vec3, _: Vec3, _: Vec3) -> Self {{ Self::id() }}
        pub fn transpose(&self) -> Self {{ *self }} pub fn to_cols_array(&self) -> [f32; 16] {{ let mut a = [0.; 16]; for (i, c) in [self.x_axis, self.y_axis, self.z_axis, self.w_axis].iter().enumerate() {{ a[i*4..i*4+4].copy_from_slice(&c.0); }} a }}
        pub fn from_cols_slice(s: &[f32]) -> Self {{ let c = |i: usize| Vec4([s[i*4], s[i*4+1], s[i*4+2], s[i*4+3]]); Mat4 {{ x_axis: c(0), y_axis: c(1), z_axis: c(2), w_axis: c(3) }} }} }}
    impl Mul for Mat4 {{ type Output = Mat4; fn mul(self, _: Mat4) -> Mat4 {{ self }} }}
}}
mod world {{
    #[repr(C)] #[derive(Clone, Copy, Default)] pub struct Vertex {{ pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }}
    #[derive(Default)] pub struct Mesh {{ pub vertices: Vec<Vertex>, pub indices: Vec<u32>, pub lights: Vec<[f32; 4]>, pub street_trees: Vec<Vertex>, pub casters: std::ops::Range<u32> }}
    #[path = "{c05}/dyn219.rs"] pub mod dyn219;
}}
mod apple {{
    pub mod lab218 {{
        pub fn depth_planes(_: crate::glam::Mat4) -> [crate::glam::Vec4; 2] {{ [crate::glam::Vec4([0., 0., 1., 0.]); 2] }}
        pub fn resources() -> &'static str {{ "00ff" }} pub fn content() -> &'static str {{ "c0" }} pub fn seal() -> String {{ "5e".into() }}
        pub fn meta_json() -> String {{ "{{\\"schema\\":1}}".into() }}
    }}
    #[path = "{c01}"] pub mod dyn219_evidence;
    #[path = "{out}/glue.rs"] pub mod dyn219;
    pub fn run(args: Vec<String>, trial: bool, dir: &std::path::Path) {{
        use crate::glam::{{Mat4, Vec3}}; use crate::world::{{Mesh, Vertex}};
        let order = dyn219::photo_order(&args, "photos", 7, |i| [i as f32 * 300., 0., 0.]);
        eprintln!("ORDER {{:?}}", order);
        dyn219::init(&args, trial);
        if !dyn219::on() {{ assert!(dyn219::camera(0, Vec3::default(), 1.).is_none()); assert!(dyn219::photo_path(dir, 0).unwrap().is_none()); eprintln!("OFF"); return; }}
        dyn219::begin_build();
        let tri = |x: f32, k: f32| (0..3).map(|j| Vertex {{ p: [1820. + x + j as f32, 30., -2633.], paint: [0.5, 0.5, 0.5, k], ..Default::default() }}).collect::<Vec<_>>();
        let mut m = Mesh::default(); m.vertices = [tri(0., 7.), tri(500., 9.)].concat(); m.indices = vec![0, 1, 2, 3, 4, 5]; m.casters = 0..6;
        dyn219::page(&m);
        dyn219::after_districts();
        let mut city = Mesh::default(); city.lights = vec![[1., 2., 3., 4.]];
        dyn219::city(&city); dyn219::terrain(&m); dyn219::blocks(&[[1., 2., 3., 4.]; 3]);
        let pts = vec![[0f32; 3]; 3]; let surf = vec![[0f32; 4]; 1];
        dyn219::blas(&[(&pts[..], &surf[..])], &[], &[]);
        dyn219::built(Some(123));
        let n = (0..6).filter(|k| dyn219::camera(*k, Vec3::new(1., 2., 3.), 1.5).is_some()).count();
        eprintln!("CAMERAS {{n}}");
        for k in 0..6 {{
            if k == 1 {{ dyn219::foliage_drawn(); }}
            dyn219::frame_state(&[1.0; 8], k % 2 == 0, k != 3, true, true, k == 0, true, false);
            if k != 5 {{ dyn219::lights(if k == 2 {{ Some(12) }} else {{ None }}, Some(40), Some(7)); }}
            let c = dyn219::camera(k, Vec3::new(1., 2., 3.), 1.5);
            let (e, vp) = c.map(|c| (c.0, c.1)).unwrap_or((Vec3::default(), Mat4::from_cols_slice(&[0.; 16])));
            dyn219::photo_frame(k, k, &vp, e, Vec3::new(1., 2., 3.), 8, 1, 1, true, true, 3);
            match dyn219::photo_path(dir, k) {{
                Ok(Some(p)) => {{ std::fs::write(&p, b"png").unwrap(); dyn219::photo_written(k, &p); }}
                Ok(None) => panic!("on but no path"),
                Err(e) => eprintln!("PATH ERR {{e}}"),
            }}
        }}
        dyn219::seal("trial finished");
        eprintln!("RUN DONE");
    }}
}}
fn main() {{
    let a: Vec<String> = std::env::args().skip(1).collect();
    let trial = a.first().map(|s| s != "notrial").unwrap_or(true);
    let dir = std::path::PathBuf::from(std::env::var("OUT").unwrap()); std::fs::create_dir_all(&dir).unwrap();
    apple::run(a, trial, &dir);
}}
''')
