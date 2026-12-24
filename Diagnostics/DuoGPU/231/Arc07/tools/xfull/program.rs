// Main-pass program variants are built in the test harness once per process.
// No alternate compile units can be reached by a signed application.
#[cfg(all(test,target_os="macos"))]
impl Programs {
    pub(super) fn xfull231(&self,d:&DeviceRef,kind:&str)->Result<(Self,Option<Pipe>),String>{
        let decorate = matches!(kind,"C"|"D"|"N");
        let resolve = matches!(kind,"D"|"N");
        assert!(decorate || kind=="B");
        assert!(self.option231.is_none() && self.gp219.is_none());
        let src=include_str!("pilot231.metal");
        assert!(src.starts_with(include_str!("bench219/F/daylight.metal")));
        let shader=d.new_library_with_source(src,&CompileOptions::new())?;
        let makep=|vs:&str,base:&str,alpha:bool,opaque:bool|->Result<Pipe,String>{
            let name=if decorate && opaque {
                if resolve && base=="facade_fs" {"x2_store60".to_string()}
                else {format!("x2_{base}60")}
            }else{base.to_string()};
            let fs=name.as_str();
            let desc=RenderPipelineDescriptor::new();
            desc.set_label(&format!("xfull-{kind}-{vs}-{fs}"));
            desc.set_vertex_function(Some(&*shader.get_function(vs,None)?));
            if vs!="x2_screen"{desc.set_vertex_descriptor(descriptors(vs));}
            desc.set_fragment_function(Some(&*shader.get_function(fs,None)?));
            let a=desc.color_attachments().object_at(0).unwrap();
            a.set_pixel_format(COLOR);
            if alpha {
                use MTLBlendFactor::*;
                a.set_blending_enabled(true);
                a.set_source_rgb_blend_factor(if matches!(base,"plume_fs"|"glass_fs"|"windscreen_fs"){One}else{SourceAlpha});
                a.set_destination_rgb_blend_factor(if base=="plume_fs"{One}else{OneMinusSourceAlpha});
                a.set_source_alpha_blend_factor(One);
                a.set_destination_alpha_blend_factor(OneMinusSourceAlpha);
            }
            if decorate {
                let rgba=MTLPixelFormat::RGBA32Float;
                for (i,f) in [rgba,rgba,rgba,MTLPixelFormat::RG32Float].into_iter().enumerate() {
                    let slot=desc.color_attachments().object_at(1+i as u64).unwrap();
                    slot.set_pixel_format(f);
                    if !opaque {slot.set_write_mask(MTLColorWriteMask::None);}
                }
                desc.set_depth_attachment_pixel_format(MTLPixelFormat::Depth32Float_Stencil8);
                desc.set_stencil_attachment_pixel_format(MTLPixelFormat::Depth32Float_Stencil8);
            } else {desc.set_depth_attachment_pixel_format(DEPTH);}
            d.new_render_pipeline_state(&desc).map_err(|e| format!("pilot {vs}+{fs}: {e}"))
        };
        let mut p=self.clone();
        p.air=makep("air_vs","air_fs",false,true)?;
        p.skin=makep("air_vs","skin_fs",false,true)?;
        p.deck=makep("deck_vs","deck_fs",false,true)?;
        p.land=makep("land_vs","terrain_fs",false,true)?;
        p.town=makep("settlement_vs","land_fs",false,true)?;
        p.ridge=makep("ridge_vs","ridge_fs",false,true)?;
        p.sea=makep("sea_vs","sea_fs",false,true)?;
        p.grove=makep("grove_vs","tree_fs",false,true)?;
        p.traffic=makep("traffic_vs","traffic_fs",false,true)?;
        p.facade=makep("facade_vs","facade_fs",false,true)?;
        p.sky=makep("sky_vs","sky_fs",false,false)?;
        p.canopy=makep("air_vs","canopy_fs",true,false)?;
        p.beacon=makep("obstruction_vs","obstruction_fs",true,false)?;
        p.plume=makep("plume_vs","plume_fs",true,false)?;
        p.spray=makep("spray_vs","spray_fs",true,false)?;
        p.eddy=makep("eddy_vs","eddy_fs",true,false)?;
        p.crest=makep("crest_vs","crest_fs",true,false)?;
        p.mist=makep("sky_vs","mist_fs",true,false)?;
        let extra=if resolve{Some(makep("x2_screen","x2_resolve60",false,false)?)}else{None};
        Ok((p,extra))
    }
}
