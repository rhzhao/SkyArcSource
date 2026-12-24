        // Separate pass checks frontmost primitives in the small window with a different PSO.
        let lib=d.new_library_with_source(concat!(include_str!("bench219/F/daylight.metal"),"\n",include_str!("pilot-id.metal")), &CompileOptions::new()).unwrap();
        let pd=RenderPipelineDescriptor::new();
        pd.set_vertex_function(Some(&*lib.get_function("facade_vs",None).unwrap()));
        pd.set_fragment_function(Some(&*lib.get_function("pilot_id",None).unwrap()));
        pd.set_vertex_descriptor(super::pipeline::descriptors("facade_vs"));
        let dtype=MTLPixelFormat::RGBA32Uint;
        pd.color_attachments().object_at(0).unwrap().set_pixel_format(dtype);
        pd.set_depth_attachment_pixel_format(DEPTH);
        let idpso=d.new_render_pipeline_state(&pd).unwrap();
        let td=TextureDescriptor::new();
        td.set_width(1536);td.set_height(1081);
        td.set_pixel_format(dtype);
        td.set_usage(MTLTextureUsage::RenderTarget);
        td.set_storage_mode(MTLStorageMode::Private);
        let idtex=d.new_texture(&td);
        let (x,y,w,h)=(704,640,128,96);
        let nbytes=w*h*16;
        let rd=d.new_buffer(nbytes,MTLResourceOptions::StorageModeShared);
        for k in ["full","select"] {
            let cmd=q.new_command_buffer();
            let rp=RenderPassDescriptor::new();
            let a=rp.color_attachments().object_at(0).unwrap();
            a.set_texture(Some(&idtex));
            a.set_clear_color(MTLClearColor::new(0.,0.,0.,0.));
            a.set_load_action(MTLLoadAction::Clear);a.set_store_action(MTLStoreAction::Store);
            let z=rp.depth_attachment().unwrap();
            z.set_texture(Some(&depth));z.set_clear_depth(0.);
            z.set_load_action(MTLLoadAction::Clear); z.set_store_action(MTLStoreAction::DontCare);
            let e=cmd.new_render_command_encoder(&rp);
            self.bind(e,&u,t);
            e.set_cull_mode(MTLCullMode::None);
            e.set_viewport(MTLViewport{originX:0.,originY:0.,width:1536.,height:1081.,znear:0.,zfar:1.});
            e.set_scissor_rect(MTLScissorRect{x,y,width:w,height:h});
            e.set_render_pipeline_state(&idpso);e.set_depth_stencil_state(&self.opaque);
            for (j,&(page,lo,hi,_,_)) in trace.iter().enumerate(){
                let m=&self.city[page];
                let seq=j as u32;
                e.set_fragment_bytes(18,4,(&seq as *const u32).cast());
                if k=="select" {
                    let Some(ix)=&selected_gpu[j] else{continue;};
                    e.set_vertex_buffer(0,Some(&m.v),0);
                    e.draw_indexed_primitives(TRI,selected[j].len() as u64,MTLIndexType::UInt32,ix,0);
                }else{m.draw(e,lo..hi);}
            }
            e.end_encoding();
            let b=cmd.new_blit_command_encoder();
            b.copy_from_texture_to_buffer(&idtex,0,0,MTLOrigin{x,y,z:0},MTLSize{width:w,height:h,depth:1},&rd,0,w*16,nbytes,MTLBlitOption::empty());
            b.end_encoding();
            cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
            let blob=unsafe{std::slice::from_raw_parts(rd.contents().cast::<u8>(),nbytes as usize)};
            fs::write(dir.join(format!("{k}.id32x4")),blob).unwrap();
        }
