#[cfg(all(test,target_os="macos"))]
struct XFull231 {
    state:String,
    programs:Programs,
    resolve:Option<RenderPipelineState>,
    aux:Option<[Texture;5]>,
    write:DepthStencilState,
    read:DepthStencilState,
    count:std::cell::Cell<u32>,
}
#[cfg(all(test,target_os="macos"))]
impl Targets {
    pub(super) fn setup_full(&mut self,d:&DeviceRef,s:&Scene,kind:&str){
        assert!(self.xfull.is_none() && self.size==[1536,1081]);
        assert!(s.supports_rt() && s.daylight.is_some());
        if kind=="F" {return}
        let (programs,resolve)=s.daylight.as_ref().unwrap().xfull231(d,kind).unwrap();
        let rgba=MTLPixelFormat::RGBA32Float;
        let aux=(kind!="B").then(||[rgba,rgba,rgba,MTLPixelFormat::RG32Float,MTLPixelFormat::Depth32Float_Stencil8].map(|format|{
            let td=TextureDescriptor::new();
            td.set_width(1536); td.set_height(1081);
            td.set_pixel_format(format);
            td.set_usage(MTLTextureUsage::RenderTarget);
            td.set_storage_mode(MTLStorageMode::Memoryless);
            d.new_texture(&td)
        }));
        let ds=|screen:bool|{
            let dd=DepthStencilDescriptor::new();
            dd.set_depth_write_enabled(!screen);
            dd.set_depth_compare_function(if screen{MTLCompareFunction::Always}else{MTLCompareFunction::GreaterEqual});
            let s=StencilDescriptor::new();
            s.set_stencil_compare_function(if screen{MTLCompareFunction::Equal}else{MTLCompareFunction::Always});
            s.set_depth_stencil_pass_operation(if screen{MTLStencilOperation::Keep}else{MTLStencilOperation::Replace});
            dd.set_front_face_stencil(Some(&*s));
            dd.set_back_face_stencil(Some(&*s));
            d.new_depth_stencil_state(&dd)
        };
        self.xfull=Some(XFull231{state:kind.into(),programs,resolve,aux,write:ds(false),read:ds(true),count:std::cell::Cell::new(0)});
    }
    pub(super) fn full_evidence(&self,kind:&str)->u32{
        if kind=="F"{assert!(self.xfull.is_none());return 0}
        let x=self.xfull.as_ref().unwrap();
        assert_eq!(x.state,kind);
        assert_eq!(x.resolve.is_some(),matches!(kind,"D"|"N"));
        assert_eq!(x.aux.is_some(),kind!="B");
        x.count.get()
    }
}
#[cfg(all(test,target_os="macos"))]
impl XFull231{
    fn encoder<'a>(&self,cmd:&'a CommandBufferRef,t:&Targets)->&'a Encoder{
        let pics=self.aux.as_ref().unwrap();
        let rp=RenderPassDescriptor::new();
        for (i,tgt) in [&t.image,&pics[0],&pics[1],&pics[2],&pics[3]].into_iter().enumerate(){
            let a=rp.color_attachments().object_at(i as u64).unwrap();
            a.set_texture(Some(tgt));a.set_load_action(MTLLoadAction::Clear);
            a.set_clear_color(MTLClearColor::new(0.,0.,0.,if i==0{1.}else{0.}));
            a.set_store_action(if i==0{MTLStoreAction::Store}else{MTLStoreAction::DontCare});
        }
        let z=rp.depth_attachment().unwrap();
        z.set_texture(Some(&pics[4]));z.set_clear_depth(0.);
        z.set_load_action(MTLLoadAction::Clear);z.set_store_action(MTLStoreAction::DontCare);
        let st=rp.stencil_attachment().unwrap();
        st.set_texture(Some(&pics[4]));st.set_clear_stencil(0);
        st.set_load_action(MTLLoadAction::Clear);st.set_store_action(MTLStoreAction::DontCare);
        super::review::observe(rp,"Survey and flight");
        super::stages::attach(rp,"Survey and flight");
        let e=cmd.new_render_command_encoder(rp);
        e.set_label("Survey and flight");
        e
    }
}
