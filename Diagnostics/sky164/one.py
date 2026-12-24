from pathlib import Path
def file(n):return Path('graphics/src/apple/'+n+'.rs')
p=file('render')
s=p.read_text().replace('self.slots[self.current].users.push(cmd.to_owned());','''let slot = &mut self.slots[self.current];
        // A flight can submit many frames between two changes of the HUD.
        // Release completed buffers even if the bitmap has not changed.
        slot.idle();
        slot.users.push(cmd.to_owned());
        debug_assert!(slot.users.len() < HUD_SLOTS);''')
s=s.replace('if slots.len() < HUD_SLOTS {','''// Resizing a window must not fill the pool with stale large images.
    if let Some(i) = (0..slots.len()).find(|&i| slots[i].1 && i != current) {
        return HudPick::Replace(i);
    }
    if slots.len() < HUD_SLOTS {''')
s=s.replace('        self.ui.retry(&self.d);\n        let s =','        let s =').replace('from `poll`/`draw`','from `poll`')
s=s.replace('self.submitted.pop_front();','''self.submitted.pop_front();
            for slot in &mut self.ui.slots { slot.idle(); }''')
p.write_text(s)
p=file('scene')
s=p.read_text().replace('render::{buffer, texture, Gate, View}', 'render::{allocate_texture,buffer, texture, Gate, View}')
s=s.replace('impl Targets {','''// Only the opaque scene and planar mirror have throwaway depth. Their
// encoders always clear on load and use DontCare on store. Shadow maps
// are sampled later, and must keep their private backing stores.
fn temporary_depth(d:&DeviceRef, size:[u32;2])->Option<Texture>{
    let desc=TextureDescriptor::new();
    desc.set_width(size[0] as u64);
    desc.set_height(size[1] as u64);
    desc.set_pixel_format(DEPTH);
    desc.set_usage(MTLTextureUsage::RenderTarget);
    if !cfg!(all(target_os="ios",any(target_abi="sim",target_arch="x86_64"))) && d.supports_family(MTLGPUFamily::Apple1) {
        desc.set_storage_mode(MTLStorageMode::Memoryless);
        if let Some(t)=allocate_texture(d,desc){return Some(t);}
    }
    desc.set_storage_mode(MTLStorageMode::Private);
    allocate_texture(d,desc)
}

impl Targets {''').replace('depth: texture(d, size, DEPTH, false)?','depth: temporary_depth(d, size)?').replace('mirror_depth: texture(d, mirror, DEPTH, false)?','mirror_depth: temporary_depth(d, mirror)?')
s=s.replace('fn triangle(e:', '''// Same uniforms, material functions, depth state and triangle order as
// the clipped pass. Only use the no-discard entry when every primitive
// in the run has been proved to survive both mirror clip conditions.
fn reflected_runs(m:&Geometry, e:&Encoder, tiles:&[Tile],opaque:&RenderPipelineStateRef,clipped:&RenderPipelineStateRef,mut visible:impl FnMut(&Tile)->bool) {
    let mut ix=0..0;
    let mut mode=None;
    for t in tiles.iter().filter(|t|visible(t)) {
        let clear=m.above_water.contains(&t.far.start);
        if ix.end!=t.far.start || mode!=Some(clear) {
            m.draw(e,ix);
            ix=t.far.clone();
            if mode!=Some(clear) {
                e.set_render_pipeline_state(if clear {opaque}else{clipped});
                mode=Some(clear);
            }
        } else {ix.end=t.far.end;}
    }
    m.draw(e,ix);
}

fn triangle(e:''')
s=s.replace('            e.set_render_pipeline_state(&pipes.mirror_land);','').replace('subset(m, e, &m.scenery, |t| visible(&sides, t) && range(t, 0.18));','reflected_runs(m,e,&m.scenery,&pipes.town,&pipes.mirror_land,|t|visible(&sides,t)&&range(t,0.18));').replace('            e.set_render_pipeline_state(&pipes.mirror_ridge);','').replace('subset(&self.land, e, tiles, |t| visible(&sides, t));','reflected_runs(&self.land,e,tiles,&pipes.ridge,&pipes.mirror_ridge,|t|visible(&sides,t));')
p.write_text(s)
p=file('geometry')
s=p.read_text().replace('    pub scenery: Vec<Tile>,','''    pub scenery: Vec<Tile>,
    pub above_water: HashSet<u32>,''').replace('        let count = m.vertices.len();','''        let count = m.vertices.len();
        // Evaluate before packing. The 1 m guard keeps the no-discard path
        // well away from roundoff in camera-relative interpolation. Moving
        // props, enlarged lamps and RT-only exclusions stay on the original
        // path. Both coarse ground and architecture keep the exact same LOD.
        let above_water = m.tiles.iter().chain(&m.scenery).filter(|t| {
            m.indices[t.far.start as usize..t.far.end as usize].iter().all(|&i|{
                let v=&m.vertices[i as usize];
                v.p[1]>1.0 && matches!(v.part,0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.)
            })
        }).map(|t|t.far.start).collect();''').replace('            scenery: m.scenery,','            scenery: m.scenery,\n            above_water,')
p.write_text(s)
