#[cfg(all(test,target_os="macos"))]
struct Witness231 {
    kind:String, pipes:Programs, aux:[Texture;5], count:std::cell::Cell<u32>,
}
#[cfg(all(test,target_os="macos"))]
impl Targets {
    pub(super) fn open_witness(&mut self,d:&DeviceRef,s:&Scene,kind:&str){
        assert!(self.witness.is_none() && self.size==[1536,1081] && self.gp219.is_none());
        assert!(s.supports_rt() && s.daylight.is_some());
        if kind=="F" {return}
        let pipes=s.daylight.as_ref().unwrap().witness(d,kind).expect("witness pipeline");
        let large=MTLPixelFormat::RGBA32Uint;
        let aux=[large,large,large,MTLPixelFormat::RG32Uint,MTLPixelFormat::R32Uint].map(|fmt|texture(d,self.size,fmt,false).unwrap());
        self.witness=Some(Witness231{kind:kind.to_string(),pipes,aux,count:std::cell::Cell::new(0)});
    }
    pub(super) fn witness_index(&self,kind:&str)->u32{
        if kind=="F"{assert!(self.witness.is_none());return 0}
        let x=self.witness.as_ref().unwrap();
        assert_eq!(x.kind,kind);
        x.count.get()
    }
}
#[cfg(all(test,target_os="macos"))]
impl Witness231 {
    fn encoder<'a>(&self,cmd:&'a CommandBufferRef,t:&Targets)->&'a Encoder{
        let rp=RenderPassDescriptor::new();
        for (i,tgt)in std::iter::once(&t.image).chain(self.aux.iter()).enumerate(){
            let a=rp.color_attachments().object_at(i as u64).unwrap();
            a.set_texture(Some(tgt));a.set_load_action(MTLLoadAction::Clear);
            a.set_clear_color(MTLClearColor::new(0.,0.,0.,if i==0{1.}else{0.}));
            a.set_store_action(MTLStoreAction::Store);
        }
        let z=rp.depth_attachment().unwrap();
        z.set_texture(Some(&t.depth));z.set_clear_depth(0.);
        z.set_load_action(MTLLoadAction::Clear);z.set_store_action(MTLStoreAction::Store);
        super::review::observe(rp,"Survey and flight");
        super::stages::attach(rp,"Survey and flight");
        let enc=cmd.new_render_command_encoder(rp);
        enc.set_label("Survey and flight");enc
    }
}
