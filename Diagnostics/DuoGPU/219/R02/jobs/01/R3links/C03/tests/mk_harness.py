"""Builds tmp/h/t_dyn.rs: C03 glue + real C05/C01 files + minimal world stubs. CPU only."""
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; C = H.parent
c05 = pathlib.Path(sys.argv[1]); c01 = pathlib.Path(sys.argv[2]); out = C / "tmp/h"; out.mkdir(parents=True, exist_ok=True)
glue = (C / "src/dyn219.rs").read_text().replace("bytemuck::", "crate::bytemuck::")
(out / "glue.rs").write_text(glue)
(out / "t_dyn.rs").write_text(f'''#![allow(dead_code)]
mod bytemuck {{
    pub unsafe trait Pod: Copy {{}}
    unsafe impl Pod for [f32; 4] {{}}
    unsafe impl Pod for crate::world::Vertex {{}}
    pub fn cast_slice<T: Pod>(v: &[T]) -> &[u8] {{ unsafe {{ std::slice::from_raw_parts(v.as_ptr() as *const u8, std::mem::size_of_val(v)) }} }}
}}
mod world {{
    #[repr(C)] #[derive(Clone, Copy, Default)] pub struct Vertex {{ pub p: [f32; 3], pub n: [f32; 3], pub paint: [f32; 4], pub part: f32 }}
    #[derive(Default)] pub struct Mesh {{ pub vertices: Vec<Vertex>, pub indices: Vec<u32>, pub lights: Vec<[f32; 4]>, pub street_trees: Vec<Vertex>, pub casters: std::ops::Range<u32> }}
    #[path = "{c05}/dyn219.rs"] pub mod dyn219;
}}
mod apple {{
    #[path = "{c01}/dyn219_evidence.rs"] pub mod dyn219_evidence;
    #[path = "{out}/glue.rs"] pub mod dyn219;
    pub fn run(args: Vec<String>, trial: bool) {{
        use crate::world::{{Mesh, Vertex}};
        dyn219::init(&args, trial);
        if !dyn219::on() {{ eprintln!("OFF"); return; }}
        dyn219::begin_build();
        let tri = |x: f32, k: f32| (0..3).map(|j| Vertex {{ p: [1820. + x + j as f32, 30., -2633.], paint: [0.5, 0.5, 0.5, k], ..Default::default() }}).collect::<Vec<_>>();
        let mut m = Mesh::default();
        m.vertices = [tri(0., 7.), tri(500., 9.)].concat(); m.indices = vec![0, 1, 2, 3, 4, 5]; m.casters = 0..6;
        dyn219::page(&m);
        dyn219::after_districts();
        let mut city = Mesh::default(); city.lights = vec![[1., 2., 3., 4.]]; city.casters = 0..0;
        dyn219::city(&city);
        dyn219::terrain(&m);
        dyn219::blocks(&[[1., 2., 3., 4.]; 3]);
        let pts = vec![[0f32; 3]; 3]; let surf = vec![[0f32; 4]; 1];
        dyn219::blas(&[(&pts[..], &surf[..])], &[], &[]);
        dyn219::built(Some(123));
        let vp = [1f32; 16];
        dyn219::frame(&vp, [0., 1., 2.], &[(3, 10), (1, 20)], false, (2, 30));
        dyn219::frame(&vp, [0., 1., 2.], &[(3, 10)], false, (2, 30));      // same view: no line
        dyn219::frame(&[2f32; 16], [0., 1., 2.], &[], true, (2, 30));
        dyn219::seal("trial finished");
        dyn219::frame(&[3f32; 16], [0., 1., 2.], &[], true, (2, 30));      // after seal: nothing
        eprintln!("RUN DONE");
    }}
}}
fn main() {{
    let a: Vec<String> = std::env::args().skip(1).collect();
    let trial = a.first().map(|s| s != "notrial").unwrap_or(true);
    apple::run(a, trial);
}}
''')
