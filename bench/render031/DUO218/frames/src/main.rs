// Offline review utility. Input is the recorded game only. Decoded RGB pixels stay on the SSD.
#![allow(unexpected_cfgs)]
use objc::{class,msg_send,sel,sel_impl,runtime::Object};
use std::{ffi::CString,fs::{self,File},io::{BufWriter,Write},path::Path,env,ptr};
type Obj=*mut Object;
#[repr(C)]
#[derive(Clone,Copy,Debug)]
struct MediaTime{value:i64,scale:i32,flags:u32,epoch:i64}
#[link(name="Foundation",kind="framework")]
#[link(name="AVFoundation",kind="framework")]
#[link(name="CoreMedia",kind="framework")]
#[link(name="CoreVideo",kind="framework")]
#[link(name="CoreFoundation",kind="framework")]
extern "C" {
 static AVMediaTypeVideo:Obj;
 static kCVPixelBufferPixelFormatTypeKey:Obj;
 fn CMSampleBufferGetImageBuffer(s:Obj)->Obj;
 fn CMSampleBufferGetPresentationTimeStamp(s:Obj)->MediaTime;
 fn CVPixelBufferLockBaseAddress(buf:Obj,flags:usize)->i32;
 fn CVPixelBufferUnlockBaseAddress(buf:Obj,flags:usize)->i32;
 fn CVPixelBufferGetWidth(buf:Obj)->usize;
 fn CVPixelBufferGetHeight(buf:Obj)->usize;
 fn CVPixelBufferGetBytesPerRow(buf:Obj)->usize;
 fn CVPixelBufferGetBaseAddress(buf:Obj)->*const u8;
 fn CVPixelBufferGetPixelFormatType(buf:Obj)->u32;
 fn CFRelease(v:Obj);
}
unsafe fn nonnull(o:Obj)->Obj{ assert!(!o.is_null(),"missing AV object");o }
unsafe fn string(s:&str)->Obj{
 let c=CString::new(s).unwrap();
 nonnull(msg_send![class!(NSString),stringWithUTF8String:c.as_ptr()])
}
unsafe fn decode(path:&Path,dst:&Path){
 let url:Obj=nonnull(msg_send![class!(NSURL),fileURLWithPath:string(path.to_str().unwrap())]);
 let asset:Obj=nonnull(msg_send![class!(AVURLAsset),URLAssetWithURL:url options:ptr::null_mut::<Object>()]);
 let tracks:Obj=nonnull(msg_send![asset,tracksWithMediaType:AVMediaTypeVideo]);
 let track:Obj=nonnull(msg_send![tracks,firstObject]);
 let mut err:Obj=ptr::null_mut();
 let reader:Obj=nonnull(msg_send![class!(AVAssetReader),assetReaderWithAsset:asset error:&mut err]);
 let bgra=u32::from_be_bytes(*b"BGRA");
 let fmt:Obj=nonnull(msg_send![class!(NSNumber),numberWithUnsignedInt:bgra]);
 let opt:Obj=nonnull(msg_send![class!(NSDictionary),dictionaryWithObject:fmt forKey:kCVPixelBufferPixelFormatTypeKey]);
 let out:Obj=nonnull(msg_send![class!(AVAssetReaderTrackOutput),assetReaderTrackOutputWithTrack:track outputSettings:opt]);
 let yes:i8=msg_send![reader,canAddOutput:out];assert_ne!(yes,0);
 let _:()=msg_send![reader,addOutput:out];
 let ok:i8=msg_send![reader,startReading];assert_ne!(ok,0);
 fs::create_dir(dst).unwrap();
 let mut idx=BufWriter::new(File::create(dst.join("times.csv")).unwrap());
 writeln!(&mut idx,"serial,pts_s,offset_s,width,height,epoch,raw_time,scale").unwrap();
 let mut n=0;let mut first=0.;let mut last=-1.;
 loop {
  let some:Obj=msg_send![out,copyNextSampleBuffer];
  if some.is_null(){break}
  let stamp=CMSampleBufferGetPresentationTimeStamp(some);
  assert!(stamp.scale>0&&stamp.flags&1==1);
  let t=stamp.value as f64/stamp.scale as f64;
  if n==0{first=t;}else{assert!(t>=last);}
  last=t;
  let v=nonnull(CMSampleBufferGetImageBuffer(some));
  assert_eq!(CVPixelBufferGetPixelFormatType(v),bgra);
  assert_eq!(CVPixelBufferLockBaseAddress(v,1),0);
  let (w,h,r)=(CVPixelBufferGetWidth(v),CVPixelBufferGetHeight(v),CVPixelBufferGetBytesPerRow(v));
  let bytes=CVPixelBufferGetBaseAddress(v);
  assert!(!bytes.is_null()&&w>0&&h>0&&w<8192&&h<8192&&r>=4*w);
  let data=std::slice::from_raw_parts(bytes,r*h);
  n+=1;
  writeln!(&mut idx,"{n},{t:.9},{:.9},{w},{h},{},{},{}",t-first,stamp.epoch,stamp.value,stamp.scale).unwrap();
  let mut pixels=Vec::with_capacity(w*h*3);
  for line in data.chunks_exact(r) {
    for x in line[..w*4].chunks_exact(4){pixels.extend_from_slice(&[x[2],x[1],x[0]])}
  }
  assert_eq!(CVPixelBufferUnlockBaseAddress(v,1),0);
  CFRelease(some);
  let f=BufWriter::new(File::create(dst.join(format!("{:04}.png",n))).unwrap());
  let mut png=png::Encoder::new(f,w as u32,h as u32);
  png.set_color(png::ColorType::Rgb);
  png.set_depth(png::BitDepth::Eight);
  png.set_compression(png::Compression::Fast);
  let mut writer=png.write_header().unwrap();
  writer.write_image_data(&pixels).unwrap();writer.finish().unwrap();
 }
 let status:isize=msg_send![reader,status];
 assert_eq!(status,2);assert!(n>0);
 println!("decoded {n} frames, span {:.3} s",last-first);
 idx.flush().unwrap();
 fs::write(dst.join("ok"),format!("{n}\n")).unwrap();
}
fn main(){
 let a:Vec<_>=env::args().collect();
 assert_eq!(a.len(),3);
 let p=Path::new(&a[1]).canonicalize().unwrap();let d=Path::new(&a[2]);
 assert!(p.ends_with("flight.mp4")&&p.starts_with("/Volumes/SkyArcStorage/Diagnostics/Metal217/duo-now/screen"));
 assert!(d.starts_with(p.parent().unwrap())&&!d.exists());
 objc::rc::autoreleasepool(|| unsafe{decode(&p,d)});
}
