from pathlib import Path
p=Path('graphics/src/apple/render.rs');s=p.read_text()
s=s[:s.index('        let Some(drawable)')] + s[s.index('        let cmd = self.q.new_command_buffer();',s.index('pub fn draw(&mut')):]
s=s[:s.index('        let fx =\n            s.fx.as_ref()')] + '''
        let td=TextureDescriptor::new();td.set_width(1024);td.set_height(640);td.set_pixel_format(COLOR);td.set_storage_mode(MTLStorageMode::Shared);td.set_usage(MTLTextureUsage::ShaderRead);
        let t=self.d.new_texture(&td);
        let blit=cmd.new_blit_command_encoder();
        blit.copy_from_texture(&s.color,0,0,MTLOrigin{x:0,y:0,z:0},MTLSize{width:1024,height:640,depth:1},&t,0,0,MTLOrigin{x:0,y:0,z:0});blit.end_encoding();
        cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
        let mut data=vec![0u8;1024*640*4];t.get_bytes(data.as_mut_ptr().cast(),4096,MTLRegion::new_2d(0,0,1024,640),0);
        for c in data.chunks_exact_mut(4){c.swap(0,2);}
        let mut png=png::Encoder::new(std::fs::File::create(std::env::var("FILE").unwrap()).unwrap(),1024,640);png.set_color(png::ColorType::Rgba);png.set_depth(png::BitDepth::Eight);png.write_header().unwrap().write_image_data(&data).unwrap();
        true
    }
}
#[test] fn reference162(){
 let mut r=Renderer::new(MetalLayer::new()).unwrap();
 while !r.ready(){r.poll();assert!(!r.failed);std::thread::sleep(std::time::Duration::from_millis(10));} assert!(r.supports_rt());
 for period in 0..4 { for l in std::fs::read_to_string("/tmp/sky163/poses.txt").unwrap().lines(){
 let a=l.split_whitespace().map(|v|v.parse::<f32>().unwrap()).collect::<Vec<_>>();let eye=Vec3::new(a[1],a[2],a[3]);let rot=glam::Quat::from_rotation_y(-a[4].to_radians())*glam::Quat::from_rotation_x(a[5].to_radians());let vp=Mat4::perspective_infinite_reverse_rh(60f32.to_radians(),1.6,0.15)*Mat4::from_quat(rot.conjugate())*Mat4::from_translation(-eye);
 std::env::set_var("FILE",format!("/tmp/sky163/base/{:02}.png",period*8+a[0] as u8));objc::rc::autoreleasepool(||assert!(r.draw([1024,640],View{rig:[Vec4::ZERO;3],vp,eye,model:None,gear:false,drone:false,time:1.,period,quality:1,preview:false,map:true,rays:true},true)));
 }}
}
'''
p.write_text(s)
