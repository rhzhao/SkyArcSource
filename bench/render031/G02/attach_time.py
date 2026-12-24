# Generate a new self-contained instrumented copy for encoder-local timestamp samples.
from pathlib import Path
from host import D,generate,once
import sys
root=D/sys.argv[1]
generate(root,True,True)
p=root/'graphics/src/apple/g02.rs'
once(p,'use super::*;', '''use super::*;
use metal::{CounterSampleBuffer,CounterSampleBufferDescriptor,MTLStorageMode,MTLCounterSamplingPoint,ComputePassDescriptor,MTLDispatchType,NSRange,Device};
struct Cost02{
 d:Device,sb:CounterSampleBuffer,epoch:std::time::Instant,t0:u64, csv:std::io::BufWriter<fs::File>,
}
impl Cost02{
 fn build(d:&DeviceRef,out:&Path)->Self{
    assert!(d.supports_counter_sampling(MTLCounterSamplingPoint::AtStageBoundary));
    let set=d.counter_sets().into_iter().find(|s|s.name()=="timestamp").unwrap();
    let desc=CounterSampleBufferDescriptor::new();
    desc.set_counter_set(&set);desc.set_sample_count(2);desc.set_storage_mode(MTLStorageMode::Shared);
    let sb=d.new_counter_sample_buffer_with_descriptor(&desc).unwrap();
    let mut csv=std::io::BufWriter::new(fs::File::create_new(out.join("cost02.csv")).unwrap());
    writeln!(csv,"frame,mode,begin,end,ns_tick,ms").unwrap();
    let(mut c,mut g)=(0,0);
    d.sample_timestamps(&mut c,&mut g);
    Self{d:d.to_owned(),sb,csv,epoch:std::time::Instant::now(),t0:g}
 }
 fn begin<'a>(&self,cmd:&'a CommandBufferRef)->&'a metal::ComputeCommandEncoderRef {
    let desc=ComputePassDescriptor::new();
    desc.set_dispatch_type(MTLDispatchType::Serial);
    let att=desc.sample_buffer_attachments().object_at(0).unwrap();
    att.set_sample_buffer(&self.sb);att.set_start_of_encoder_sample_index(0);att.set_end_of_encoder_sample_index(1);
    cmd.compute_command_encoder_with_descriptor(desc)
 }
 fn end(&mut self,f:i32,mode:&str) {
    let(mut c,mut g)=(0,0);
    self.d.sample_timestamps(&mut c,&mut g);
    let scale=self.epoch.elapsed().as_nanos() as f64/(g-self.t0) as f64;
    let tick=self.sb.resolve_counter_range(NSRange::new(0,2));
    if tick.len()==2&&tick[0]>0&&tick[1]>=tick[0]&&tick[1]!=u64::MAX {
        writeln!(self.csv,"{f},{mode},{},{},{scale:.8},{:.8}",tick[0],tick[1],(tick[1]-tick[0]) as f64*scale*1.0e-6).unwrap();
    }else{writeln!(self.csv,"{f},{mode},,,{scale:.8},").unwrap();}
 }
}''')
once(p,'    blocks:u32,','    blocks:u32, cost: Option<Cost02>,')
once(p,'        let sums=d.new_buffer','''        let cost=if env::var_os("G02_TIMER").is_some()&&pipe.is_some(){Some(Cost02::build(d,out))}else{None};
        let sums=d.new_buffer''')
once(p,'rows,sums,dst,mode,size,blocks','rows,sums,dst,mode,size,blocks,cost')
once(p,'let e=cmd.new_compute_command_encoder();','let e=if let Some(c)=&self.cost{c.begin(cmd)}else{ cmd.new_compute_command_encoder() };')
once(p,'        if !self.measured(){return;}','        if let Some(c)=&mut self.cost{c.end(frame,&self.mode);}\n        if !self.measured(){return;}')
