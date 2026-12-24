// Offline experiment only. Get content stamps from readable, immutable Metal
// buffers at publication, before opening the per-view comparison. No counter.
pub(super) fn bytes231(data:&[u8])->String {
    #[link(name="System")]
    extern "C" {
        fn CC_SHA256(data:*const u8,n:u32,out:*mut u8)->*mut u8;
    }
    let mut out=[0u8;32];
    let got=unsafe{CC_SHA256(data.as_ptr(),data.len().try_into().unwrap(),out.as_mut_ptr())};
    assert_eq!(got,out.as_mut_ptr());
    out.into_iter().map(|x|format!("{x:02x}")).collect()
}
pub(super) fn content231(x:&BufferRef)->String{
    assert_eq!(x.storage_mode(),MTLStorageMode::Shared);
    assert!(!x.contents().is_null());
    let n=usize::try_from(x.length()).unwrap();
    assert!(n>0 && n<isize::MAX as usize);
    let bytes=unsafe{std::slice::from_raw_parts(x.contents().cast::<u8>(),n)};
    format!("{n}:{}",bytes231(bytes))
}
pub(super) fn store231()->bool {
    static STORE:std::sync::OnceLock<bool>=std::sync::OnceLock::new();
    *STORE.get_or_init(||match std::env::var("SKYARC_SAVE_DEPTH").unwrap().as_str(){
        "yes"=>true,"no"=>false,_=>panic!("explicit depth policy")
    })
}
struct Plane231 {
    tag:&'static str, data:Buffer, row:usize, stride:usize, height:usize
}
impl Plane231 {
    fn take(d:&DeviceRef,cmd:&CommandBufferRef,t:&TextureRef,tag:&'static str)->Self{
        let n=match t.pixel_format(){
            MTLPixelFormat::Depth32Float=>4,
            MTLPixelFormat::RGBA16Float=>8,
            _=>panic!("unknown target"),
        };
        assert_eq!(t.storage_mode(),MTLStorageMode::Private);
        assert_eq!(t.sample_count(),1);
        let w=t.width();let h=t.height();
        assert!(w>0 && w<=4096 && h>0 && h<=4096);
        let stride=(w*n).div_ceil(256)*256;
        let data=d.new_buffer(stride*h,MTLResourceOptions::StorageModeShared);
        let b=cmd.new_blit_command_encoder();
        b.copy_from_texture_to_buffer(t,0,0,MTLOrigin{x:0,y:0,z:0},
           MTLSize{width:w,height:h,depth:1},&data,0,stride,stride*h,MTLBlitOption::None);
        b.end_encoding();
        Self{tag,data,row:(w*n)as usize,stride:stride as usize,height:h as usize}
    }
    fn save(self,dir:&Path,id:&str)->String{
        assert!(!self.data.contents().is_null());
        let all=unsafe{std::slice::from_raw_parts(self.data.contents().cast::<u8>(),self.height*self.stride)};
        let mut raw=Vec::with_capacity(self.row*self.height);
        for r in all.chunks_exact(self.stride){raw.extend_from_slice(&r[..self.row]);}
        let report=format!("{},{},{},{}",self.tag,self.row,self.height,bytes231(&raw));
        std::fs::write(dir.join("data").join(format!("{id}-{}.bin",self.tag)),raw).unwrap();
        report
    }
}
