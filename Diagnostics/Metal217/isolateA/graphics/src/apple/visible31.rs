struct Visible31 {
    tex:[Texture;2],
    pipe:ComputePipelineState,
    bins:Buffer,
    issued:std::cell::Cell<u8>,
}
impl Visible31 {
    fn new(d:&DeviceRef,size:[u32;2])->Self{
        let lib=d.new_library_with_source(include_str!("visible31.metal"),&CompileOptions::new()).unwrap();
        let pipe=d.new_compute_pipeline_state_with_function(&lib.get_function("collect31",None).unwrap()).unwrap();
        let tex=[size,mirror_size(size)].map(|s|texture(d,s,MTLPixelFormat::R32Uint,false).unwrap());
        let bins=d.new_buffer(65536,MTLResourceOptions::StorageModeShared);
        let this=Self{tex,pipe,bins,issued:std::cell::Cell::new(0)};
        this.reset();
        this
    }
    fn reset(&self) {
        self.issued.set(0);
        // Test-only renderer waits for each command before starting the next frame.
        unsafe {std::ptr::write_bytes(self.bins.contents().cast::<u8>(),0,65536)}
    }
    fn measure(&self,cmd:&CommandBufferRef,planar:bool) {
        assert_eq!(self.issued.replace(1+u8::from(planar)),0);
        let e=cmd.new_compute_command_encoder();
        e.set_label("SS07 post-render depth-winner checker");
        e.set_compute_pipeline_state(&self.pipe);
        for i in 0..=usize::from(planar) {
            let t=&self.tex[i];
            e.set_texture(0,Some(t));
            e.set_buffer(0,Some(&self.bins),i as u64*32768);
            e.dispatch_thread_groups(MTLSize::new(t.width().div_ceil(64),t.height().div_ceil(64),1),MTLSize::new(8,8,1));
        }
        e.end_encoding();
    }
    fn totals(&self)->[u64;8]{
        eprintln!("V31 issued {}",self.issued.get());
        let rows=unsafe{std::slice::from_raw_parts(self.bins.contents().cast::<[u32;8]>(),2048)};
        let mut all=[0u64;8];
        for (idx,part) in rows.chunks_exact(1024).enumerate() {
            let mut sums=[0u64;8];
            for r in part {for (a,v) in sums.iter_mut().zip(r){*a+=*v as u64;}}
            for (x,y)in all.iter_mut().zip(sums){*x+=y;}
            eprintln!("V31 pass {idx} {sums:?}");
        }
        all
    }
}
