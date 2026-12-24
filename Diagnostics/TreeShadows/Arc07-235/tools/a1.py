from patchlib import change,Path
def block(f,start,end,s):
 t=Path(f).read_text()
 change(f,t[t.index(start):t.index(end,t.index(start))],s)
f='native_shaders.rs'
change(f,'                        "optional_skin",','                        "optional_skin",\n                        "vessel_depth",')
block(f,'    // All three fixed sun positions','    // Naga flattens','')
block(f,' // A shadow weakens',' ("let packed=u32(blocks','')
change(f,' ("if v.c.w<=-1.", "if v.c.w<=-1. && sunset()"),\n','')
f='src/apple/lighting.wgsl'
block(f,'// Day and dusk','fn building_eclipse','''// Both direct-light channels share the Dev survey. At twilight the sun
// is below the horizon. Keep ambient light but no directional occlusion.
fn periodShade(p:vec3f,standard:f32)->f32{
 return select(standard,0.,no_direct_sun());
}
fn ridge_eclipse(p:vec3f)->f32{return horizon_shadow(p);}
// Confirm elevated architectural receivers with the terrain-only BLAS.
''')
f='src/apple/frame.rs'
change(f,'let (focus, _) = s.streaming_focus(camera, eye);','let focus = s.p + eye;')
f='src/apple/geometry.rs'
change(f,'    pub(super) fn has_trees(&self) -> bool {','''    /// Select the vessel's depth tile with Metal's base instance.
    /// Vertex and index buffers are the colour pass survey itself.
    pub(super) fn draw_vessel(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>, slot: u64) {
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives_instanced_base_instance(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
            1,
            0,
            slot,
        );
    }
    pub(super) fn has_trees(&self) -> bool {''')
f='src/apple/pipeline.rs'
change(f,'"settlement_vs" | "ridge_vs" | "district_vs" =>','"settlement_vs" | "ridge_vs" | "district_vs" | "vessel_vs" =>')
change(f,'    pub district: Pipe,','    pub district: Pipe,\n    pub vessel: Option<Pipe>,')
change(f,'            district: pipe("district_vs", "")?,','''            district: pipe("district_vs", "")?,
            vessel: (!rt).then(|| pipe("vessel_vs", "")).transpose()?,''')
f='src/apple/scene.rs'
block(f,'        // Each channel uses the same horizon','        let inputs = Inputs::new','''        let ridge = world::lighting::horizon::build(heights, bake);
''')
change(f,'        pages.insert(0, Geometry::upload(d, city)?);','''        let vessels = std::mem::take(&mut city.vessels);
        let vessel_side = world::vessels::side(vessels.len());
        pages.insert(0, Geometry::upload(d, city)?);''')
change(f,'    district: Texture,','''    district: Texture,
    vessels: Vec<world::vessels::Vessel>,
    vessel_depth: Texture,''')
change(f,'[&self.shadow, &self.district, &self.foliage]','[&self.shadow, &self.district, &self.foliage, &self.vessel_depth]',2)
change(f,'            (9, &self.foliage),','            (9, &self.foliage),\n            (13, &self.vessel_depth),')
change(f,'            district: texture(d, [4096; 2], DEPTH, false).ok_or("district depth")?,','''            district: texture(d, [4096; 2], DEPTH, false).ok_or("district depth")?,
            vessels,
            vessel_depth: texture(d, [vessel_side; 2], DEPTH, false).ok_or("vessel depth")?,''')
change(f,'        let cell = ([(focus.x / 192.).round(), (focus.z / 192.).round()], time);','''        // Use the same wave phase and camera as the settlement pass.
        // The mapping and geometry belong to this scene, not a global cache.
        if direct && !self.vessels.is_empty() {
            let e = pass("Vessel depth", None, Some(&self.vessel_depth));
            e.set_depth_stencil_state(&self.shade);
            send(e, &u);
            self.inputs.bind(e);
            e.set_render_pipeline_state(self.raster.vessel.as_ref().expect("raster vessel pipeline"));
            for (slot, ship) in self.vessels.iter().enumerate() {
                self.city[0].draw_vessel(e, ship.indices.clone(), slot as u64);
            }
            e.end_encoding();
        }
        let cell = ([(absolute.x / 192.).round(), (absolute.z / 192.).round()], time);''')
