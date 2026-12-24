#![allow(unused,deprecated)]
use metal::*;
const COLOR:MTLPixelFormat=MTLPixelFormat::BGRA8Unorm_sRGB; const DEPTH:MTLPixelFormat=MTLPixelFormat::Depth32Float;
type Pipe=RenderPipelineState;
fn descriptors(_:&str)->Option<&VertexDescriptorRef>{None}
#[derive(Clone)] struct Programs{option231:Option<u8>,gp219:Option<u8>,air:Pipe,beacon:Pipe,canopy:Pipe,crest:Pipe,deck:Pipe,eddy:Pipe,facade:Pipe,grove:Pipe,land:Pipe,mist:Pipe,plume:Pipe,ridge:Pipe,sea:Pipe,skin:Pipe,sky:Pipe,spray:Pipe,town:Pipe,traffic:Pipe}
impl Programs {
    fn xfull231(&self,d:&DeviceRef,kind:&str)->Result<(Self,Option<Pipe>),String>{
        let decorate = matches!(kind,"C"|"D"|"N");
        let resolve = matches!(kind,"D"|"N");
        assert!(decorate || kind=="B");
        assert!(self.option231.is_none() && self.gp219.is_none());
        let src=include_str!("/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/X/r1/tmp/neg/graphics/src/apple/pilot231.metal");
        assert!(src.starts_with(include_str!("/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/X/r1/tmp/neg/graphics/src/apple/bench219/F/daylight.metal")));
        let shader=d.new_library_with_source(src,&CompileOptions::new())?;
        let make_in=|shader:&LibraryRef,vs:&str,base:&str,alpha:bool,opaque:bool|->Result<Pipe,String>{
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
        let makep=|vs:&str,base:&str,alpha:bool,opaque:bool|make_in(&shader,vs,base,alpha,opaque);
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
        // Q2-X R1: D only. Same store, attachments and draws; the resolve has no derivatives.
        let arm=std::env::var("SKYARC_X_RESOLVE").unwrap_or_else(|_|"r1".into());
        assert!(matches!(arm.as_str(),"r1"|"base"));
        let extra=if kind=="D" && arm=="r1" {
            let lib=d.new_library_with_source(include_str!("/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/X/r1/tmp/neg/graphics/src/apple/xresolve_r1.metal"),&CompileOptions::new())?;
            Some(make_in(&arm,"x2_screen","x2_resolve60_r1",false,false)?)
        }else if resolve{Some(makep("x2_screen","x2_resolve60",false,false)?)}else{None};
        println!("xresolve kind={kind} resolve={} sha={}",
            if !resolve{"none"}else if kind=="D"{arm.as_str()}else{"base"},
            if kind=="D" && arm=="r1"{"106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467"}else{"67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7"});
        Ok((p,extra))
    }
}
