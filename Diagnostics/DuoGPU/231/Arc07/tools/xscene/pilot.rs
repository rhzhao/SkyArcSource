// Isolated Arc07 host after command completion. Never encode into a real display target.
thread_local! { static PILOT231: std::cell::Cell<Option<Uniforms>> = const {std::cell::Cell::new(None)}; }
impl Scene {
    pub(super) fn pilot231(&self,d:&DeviceRef,q:&CommandQueueRef,t:&Targets,dir:&std::path::Path,
        trace:&[(usize,u32,u32,u32,bool)]) {
        use std::{fs,io::Write};
        let root=dir.parent().unwrap().parent().unwrap().join("jobs/X1/r3");
        let orig = &self.daylight.as_ref().unwrap().facade;
        let u=PILOT231.with(|a|a.take()).unwrap();
        let camera:Vec<f32>=u.origin[..3].iter().chain(&u.eye[..3]).chain(&u.vp).copied().collect();
        assert_eq!(bytemuck::cast_slice::<_,u8>(&camera),fs::read(root.join("camera.f32")).unwrap());
        assert!(u.optics[0] > 0.5 && u.canopy_origin[0]==self.block_count as f32 && u.flap[3] < 0.5 && u.seat[2] >= -5.);
        assert!(self.rt.is_some() && !self.streaming());
        assert!(trace.len()==36 && self.city.len()==23 && t.size==[1536,1081]);
        fs::write(dir.join("globals.bin"),bytemuck::bytes_of(&u)).unwrap();
        let list=fs::read_to_string(root.join("draws.csv")).unwrap();
        assert_eq!(list.lines().count(),trace.len()+1);
        let mut selected=vec![Vec::<u32>::new();trace.len()];
        for (j,(line,&(page,lo,hi,width,alt))) in list.lines().skip(1).zip(trace).enumerate(){
            let m=&self.city[page];
            let a:Vec<u64>=line.split(',').take(12).map(|x|x.parse().unwrap()).collect();
            assert_eq!(&a[..3],&[325,j as u64,page as u64]);
            assert_eq!(&a[5..8],&[lo as u64,hi as u64,width as u64]);
            assert!(!alt && m.facade && m.v.length()==24*a[4] && width==m.main_index_bytes219() && hi<=m.len);
        }
        let word=|b:&[u8],i:usize| u32::from_le_bytes(b[4*i..4*i+4].try_into().unwrap());
        let v=fs::read(root.join("vertices.bin")).unwrap();
        assert_eq!(v.len(),87967*32);
        let mut found=std::collections::BTreeSet::new();
        for r in v.chunks_exact(32) {
            let (page,id)=(word(r,0) as usize,word(r,1));
            let m=&self.city[page];
            assert_eq!(m.v.storage_mode(),MTLStorageMode::Shared);
            let a=id as usize*24;
            assert!(a+24<=m.v.length() as usize && found.insert((page,id)));
            let blob=unsafe{std::slice::from_raw_parts(m.v.contents().cast::<u8>().add(a),24)};
            assert_eq!(blob,&r[8..]);
        }
        let f=fs::read(root.join("faces.bin")).unwrap();
        assert_eq!(f.len(),43871*32);
        let mut last=None;
        for r in f.chunks_exact(32){
            let j=word(r,5) as usize;
            let (page,lo,hi,width,_)=trace[j];
            let first=word(r,1);
            assert!(last.is_none_or(|p|p<(j,first)));
            last=Some((j,first));
            assert!(word(r,0) as usize==page && first==lo+word(r,6)*3 && first+3<=hi && width==4);
            let m=&self.city[page];
            assert_eq!(m.i.storage_mode(),MTLStorageMode::Shared);
            assert!((first as u64+3)*4<=m.i.length());
            let ids=unsafe{std::slice::from_raw_parts(m.i.contents().cast::<u32>().add(first as usize),3)};
            for (k,&id) in ids.iter().enumerate() {
                assert!(id==word(r,k+2) && found.contains(&(page,id)));
                selected[j].push(id);
            }
        }
        let mut sums=(0,0,0);
        let mut selected_gpu=Vec::new();
        for ((row,ix),&(_,a,b,_,_)) in list.lines().skip(1).zip(&selected).zip(trace) {
            assert_eq!(row.split(',').nth(11).unwrap().parse::<usize>().unwrap()*3,ix.len());
            sums.0+=(b-a)/3;
            if !ix.is_empty() {sums.1+=1; sums.2+=ix.len()/3;}
            selected_gpu.push((!ix.is_empty()).then(||buffer(d,bytemuck::cast_slice(ix)).unwrap()));
        }
        assert_eq!(sums,(6341445,7,43871));
        let mut out=fs::File::create(dir.join("pilot.csv")).unwrap();
        writeln!(out,"geometry,step,draws,faces,wall,resolve,bytes,active,invalid_alpha").unwrap();
        let library=d.new_library_with_source(include_str!("pilot231.metal"), &CompileOptions::new()).unwrap();
        let formats=[COLOR,MTLPixelFormat::RGBA32Float,MTLPixelFormat::RGBA32Float,MTLPixelFormat::RGBA32Float,MTLPixelFormat::RG32Float];
        let ds=MTLPixelFormat::Depth32Float_Stencil8;
        let pso=|vs:&str,fs:&str,aux:bool| {
            let p=RenderPipelineDescriptor::new();
            p.set_label(fs);
            p.set_vertex_function(Some(&*library.get_function(vs,None).unwrap()));
            if vs=="facade_vs" {p.set_vertex_descriptor(super::pipeline::descriptors(vs));}
            p.set_fragment_function(Some(&*library.get_function(fs,None).unwrap()));
            for(i,fmt) in formats.iter().take(if aux{5}else{1}).enumerate(){
                p.color_attachments().object_at(i as u64).unwrap().set_pixel_format(*fmt);
            }
            p.set_depth_attachment_pixel_format(if aux{ds}else{DEPTH});
            if aux{p.set_stencil_attachment_pixel_format(ds);}
            d.new_render_pipeline_state(&p).unwrap()
        };
        let fw=pso("facade_vs","facade_fs",false);
        let fw60=pso("facade_vs","x2_facade_fs60",true);
        let store=pso("facade_vs","x2_store60",true);
        let resolve=pso("x2_screen","x2_resolve60",true);
        let depth_state=|screen:bool|{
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
        let wall=depth_state(false);
        let screen=depth_state(true);
        let texture_for=|format:MTLPixelFormat|{
            let td=TextureDescriptor::new();
            td.set_width(1536); td.set_height(1081);
            td.set_pixel_format(format);
            td.set_usage(MTLTextureUsage::RenderTarget);
            td.set_storage_mode(if format==COLOR{MTLStorageMode::Private}else{MTLStorageMode::Memoryless});
            d.new_texture(&td)
        };
        let colors=formats.map(texture_for);
        let depth=texture_for(DEPTH);
        let deep=texture_for(ds);
        let large=std::env::var("SKYARC_X2_FULL").as_deref()==Ok("1");
        let reverse=std::env::var("SKYARC_X2_REVERSE").as_deref()==Ok("1");
        for selected_only in [false,true] {
            let (x,y,w,h)=if large && !selected_only{(0,0,1536,1081)}else{(704,640,128,96)};
            let bytes=w*h*4;
            let read=d.new_buffer(bytes,MTLResourceOptions::StorageModeShared);
            let geom=if selected_only {"select"} else {"full"};
            let mut plan=[
                ("A1",orig,false,false,1),
                ("B",&fw,false,false,1),
                ("C",&fw60,true,false,1),
                ("D",&store,true,true,1),
                ("A2",orig,false,false,1),
                ("N",&store,true,true,0)];
            if reverse{plan.swap(1,3);}
            for (key,pipe,aux,light,mask) in plan {
                let cmd=q.new_command_buffer();
                cmd.set_label(key);
                let rp=RenderPassDescriptor::new();
                for (i,tgt) in colors.iter().take(if aux{5}else{1}).enumerate(){
                    let a=rp.color_attachments().object_at(i as u64).unwrap();
                    a.set_texture(Some(tgt));
                    a.set_load_action(MTLLoadAction::Clear);
                    a.set_clear_color(MTLClearColor::new(0.,0.,0.,0.));
                    a.set_store_action(if i==0{MTLStoreAction::Store}else{MTLStoreAction::DontCare});
                }
                let z=rp.depth_attachment().unwrap();
                z.set_texture(Some(if aux{&deep}else{&depth}));
                z.set_clear_depth(0.);
                z.set_load_action(MTLLoadAction::Clear); z.set_store_action(MTLStoreAction::DontCare);
                if aux {
                    let st=rp.stencil_attachment().unwrap();
                    st.set_texture(Some(&deep)); st.set_clear_stencil(0);
                    st.set_load_action(MTLLoadAction::Clear);st.set_store_action(MTLStoreAction::DontCare);
                }
                let e=cmd.new_render_command_encoder(&rp);
                self.bind(e,&u,t);
                e.set_fragment_texture(8,Some(&t.mirror));
                e.set_cull_mode(MTLCullMode::None);
                e.set_viewport(MTLViewport{originX:0.,originY:0.,width:1536.,height:1081.,znear:0.,zfar:1.});
                e.set_scissor_rect(MTLScissorRect{x,y,width:w,height:h});
                e.set_depth_stencil_state(if aux{&wall}else{&self.opaque});
                if aux{ e.set_stencil_reference_value(mask); }
                e.set_render_pipeline_state(pipe);
                let mut draws=0;
                let mut faces=0;
                for (j,&(page,lo,hi,_,_)) in trace.iter().enumerate(){
                    let m=&self.city[page];
                    if selected_only {
                        let Some(ix)=&selected_gpu[j] else{continue;};
                        e.set_vertex_buffer(0,Some(&m.v),0);
                        e.draw_indexed_primitives(TRI,selected[j].len() as u64,MTLIndexType::UInt32,ix,0);
                        faces+=selected[j].len()/3;
                    } else {m.draw(e,lo..hi);faces+=((hi-lo)/3) as usize;}
                    draws+=1;
                }
                if light{
                    e.set_scissor_rect(MTLScissorRect{x,y,width:w,height:h});
                    e.set_depth_stencil_state(&screen);e.set_stencil_reference_value(1);
                    e.set_render_pipeline_state(&resolve);e.draw_primitives(TRI,0,3);
                }
                e.end_encoding();
                let b=cmd.new_blit_command_encoder();
                b.copy_from_texture_to_buffer(&colors[0],0,0,MTLOrigin{x,y,z:0},MTLSize{width:w,height:h,depth:1},&read,0,w*4,bytes,MTLBlitOption::empty());
                b.end_encoding();
                cmd.commit(); cmd.wait_until_completed(); assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                let bgra=unsafe{std::slice::from_raw_parts(read.contents().cast::<u8>(),bytes as usize)};
                let n=bgra.chunks_exact(4).filter(|p|p[3]==255).count();
                let bad=bgra.chunks_exact(4).filter(|p|p[3]!=0 && p[3]!=255).count();
                fs::write(dir.join(format!("{geom}-{key}.bgra")),bgra).unwrap();
                writeln!(out,"{geom},{key},{draws},{faces},{},{light},{bytes},{n},{bad}",if light{"store60"}else if aux{"F60"}else{"F"}).unwrap();
                if key=="N" {assert!(bgra.iter().all(|&x|x==0))} else {assert!(n>0)}
            }
        }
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
    }
}
