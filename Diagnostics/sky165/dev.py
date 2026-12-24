from pathlib import Path
p=Path("graphics/src/gpu.rs")
s=p.read_text()
def edit(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
def replace(a,b,n):
 global s
 i=s.index(a);j=s.index(b,i);s=s[:i]+n+s[j:]
edit('use crate::{\n    session','use crate::world::survey::{self, FacadeVertex, MirrorFlags, SurveyVertex, SURVEY_STRIDE, FACADE_STRIDE};\nuse crate::{\n    session')
edit('    include_str!("../shaders/deck.wgsl")','    include_str!("../shaders/deck.wgsl"),\n    include_str!("../shaders/facade.wgsl")')
replace('// Static world positions','// A positive-w convex box', '''// Populate the backend-provided mapping before the buffer becomes visible to
// the GPU. On discrete adapters wgpu can use staging and device-local memory.
fn packed_buffer<S, T: Pod>(
    d: &w::Device,
    label: &str,
    usage: w::BufferUsages,
    src: &[S],
    encode: impl Fn(&S) -> T,
) -> w::Buffer {
    let bytes = (src.len() * std::mem::size_of::<T>()) as u64;
    let size = bytes.next_multiple_of(w::COPY_BUFFER_ALIGNMENT);
    let buffer = d.create_buffer(&w::BufferDescriptor {
        size,
        label: Some(label),
        usage,
        mapped_at_creation: size > 0,
    });
    if size > 0 {
        let mut mapped = buffer.slice(..).get_mapped_range_mut();
        let (payload, padding) = mapped.split_at_mut(bytes as usize);
        for (target, item) in bytemuck::cast_slice_mut::<u8, T>(payload).iter_mut().zip(src) {
            *target = encode(item);
        }
        padding.fill(0);
        drop(mapped);
        buffer.unmap();
    }
    buffer
}

struct MirrorPipelines {
    opaque: w::RenderPipeline,
    clipped: w::RenderPipeline,
}

impl MirrorPipelines {
    fn draw(
        &self,
        pass: &mut w::RenderPass,
        tiles: &[Tile],
        flags: &[bool],
        visible: impl FnMut(&Tile) -> bool,
    ) {
        let mut mode = None;
        survey::mirror_runs(tiles, flags, visible, |dry, ix| {
            if mode != Some(dry) {
                pass.set_pipeline(if dry { &self.opaque } else { &self.clipped });
                mode = Some(dry);
            }
            pass.draw_indexed(ix, 0, 0..1);
        });
    }
}

struct CityPipelines {
    main: w::RenderPipeline,
    mirror: MirrorPipelines,
    depth: w::RenderPipeline,
}

''')
edit('struct Geometry {\n    stems:', 'struct Geometry {\n    facade: bool,\n    above_water: MirrorFlags,\n    stems:')
replace('        let v = if !m.tiles.is_empty() || !m.scenery.is_empty() {','        let stems = crowns::stems(&m);','''        let compact = FacadeVertex::supports(&m);
        let above_water = MirrorFlags::new(&m, compact);
        let facade = compact;
        let v = if facade {
            packed_buffer(d, "Facade", w::BufferUsages::VERTEX, &m.vertices, FacadeVertex::encode)
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            packed_buffer(d, "World survey", w::BufferUsages::VERTEX, &m.vertices, SurveyVertex::quantize)
        } else {
            array(d, "vertices", &m.vertices, w::BufferUsages::VERTEX)
        };
''')
edit('''            let indices: Vec<u16> = m.indices.iter().map(|&idx| idx as u16).collect();
            (
                array(d, "local indices", &indices, w::BufferUsages::INDEX),''','''            (
                packed_buffer(d, "local indices", w::BufferUsages::INDEX, &m.indices, |&i| i as u16),''')
edit('            index_format,\n            stems,','            index_format,\n            above_water,\n            facade,\n            stems,')
edit('    district_pipe: w::RenderPipeline,\n','')
edit('    reflected: [w::RenderPipeline; 3],','    reflected: [w::RenderPipeline; 2],')
edit('    place_pipe: w::RenderPipeline,','    city: [CityPipelines; 2],')
edit('    mirror_ridge: w::RenderPipeline,','    mirror_ridge: MirrorPipelines,')
edit('            array_stride: std::mem::size_of::<SurveyVertex>() as u64,','            array_stride: SURVEY_STRIDE,')
edit('        let (town_vs, town_layout) = ("settlement_vs", &survey[..]);','''        let facade = [w::VertexBufferLayout {
            array_stride: FACADE_STRIDE,
            step_mode: w::VertexStepMode::Vertex,
            attributes: &w::vertex_attr_array![0=>Float32x3,1=>Sint8x4,2=>Float32,3=>Sint16x2],
        }];''')
edit('        // Construct the independent, expensive terrain and water pipelines','''        // Reflections always have one sample, even with a 4x main target.
        let mirrors = |vs: &str, fs: &str, clipped: &str, layout: &[w::VertexBufferLayout], main: &w::RenderPipeline| {
            MirrorPipelines {
                opaque: if samples == 1 { main.clone() } else { make(vs, fs, layout, false, 1) },
                clipped: make(vs, clipped, layout, false, 1),
            }
        };
        let city_pipes = |vs: &str, depth_vs: &str, layout: &[w::VertexBufferLayout]| {
            let main = pipe(vs, "land_fs", layout, false);
            CityPipelines {
                mirror: mirrors(vs, "land_fs", "mirror_land_fs", layout, &main),
                depth: pipe(depth_vs, "", layout, false),
                main,
            }
        };
        // Construct the independent, expensive terrain and water pipelines''')
edit('let (clouds, reflected, land_pipe, place_pipe, deck_pipe, sea_pipe) =','let (clouds, reflected, land_pipe, city_pipelines, deck_pipe, sea_pipe) =')
edit('                let town = scope.spawn(|| pipe(town_vs, "land_fs", town_layout, false));','''                let town = scope.spawn(|| city_pipes("settlement_vs", "district_vs", &survey));
                let facades = scope.spawn(|| city_pipes("facade_vs", "facade_depth_vs", &facade));''')
edit('                    make(town_vs, "mirror_land_fs", town_layout, false, 1),\n','')
edit('                    town.join().unwrap(),','                    [town.join().unwrap(), facades.join().unwrap()],')
edit('            (reflected[0].clone(), reflected[2].clone())','            (reflected[0].clone(), reflected[1].clone())')
edit('        let shade_pipe = pipe("shadow_vs"', '''        let ridge_pipe = pipe("ridge_vs", "ridge_fs", &survey, false);
        let mirror_ridge = mirrors("ridge_vs", "ridge_fs", "mirror_ridge_fs", &survey, &ridge_pipe);
        let shade_pipe = pipe("shadow_vs"''')
replace('            place_pipe,','            trees: pipe(','''            city: city_pipelines,
            ridge_pipe,
            mirror_ridge,
''')
edit('            district_pipe: pipe("district_vs", "", &survey, false),\n','')
edit('(true, &self.district, &self.district_pipe),','(true, &self.district, &self.city[0].depth),')
edit('                for page in &self.places {\n                    page.bind(&mut p);','                for page in &self.places {\n                    p.set_pipeline(&self.city[page.facade as usize].depth);\n                    page.bind(&mut p);')
replace('            r.set_pipeline(&self.reflected[1]);','            r.draw(0..3, 0..1);','''            for page in &self.places {
                page.bind(&mut r);
                self.city[page.facade as usize].mirror.draw(
                    &mut r, &page.scenery, &page.above_water.scenery,
                    |t| in_view(&reflection_planes, t) && near_enough(t, 0.18),
                );
            }
            self.land.bind(&mut r);
            for (tiles, flags) in [
                (&self.land.scenery, &self.land.above_water.scenery),
                (&self.land.tiles, &self.land.above_water.tiles),
            ] {
                self.mirror_ridge.draw(&mut r, tiles, flags, |t| in_view(&reflection_planes, t));
            }
            r.set_pipeline(&self.reflected[1]);
''')
edit('        p.set_pipeline(&self.place_pipe);\n','')
edit('        for page in &self.places {\n            page.bind(&mut p);','        for page in &self.places {\n            p.set_pipeline(&self.city[page.facade as usize].main);\n            page.bind(&mut p);')
replace('    #[test]\n    fn packed_vertices_preserve_survey_positions_and_custom_materials','    #[test]\n    fn expanding_mist_keeps','')
p.write_text(s)
