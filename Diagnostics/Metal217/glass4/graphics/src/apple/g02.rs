#[path="rqueue.rs"] mod rqueue;
use super::*;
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
}
use std::{fs,env,io::Write,path::Path};
pub(in crate::apple) struct Audit {
    pub(in crate::apple) textures:[Texture;3],
    pub(in crate::apple) selected:bool,
    select:Vec<i32>,
    pipe:Option<ComputePipelineState>,
    rows:std::io::BufWriter<fs::File>,
    sums:Buffer, dst:Buffer,
    mode:String,
    size:[u32;2],
    blocks:u32, cost: Option<Cost02>,
    queue:Option<rqueue::Probe>,
}
impl Audit {
    pub(in crate::apple) fn new(d:&DeviceRef,size:[u32;2],out:&Path)->Self {
        let mode=env::var("G02_MODE").unwrap();
        let src=fs::read_to_string(env::var("G02_SRC").unwrap()).unwrap();
        let select=env::var("G02_SELECT").unwrap_or_default().split(',').filter(|x|!x.is_empty()).map(|x|x.parse().unwrap()).collect();
        let textures=super::super::pipeline::AUDIT_FORMATS.map(|f|texture(d,size,f,false).unwrap());
        let blocks=if mode.ends_with('8'){8}else{4};
        let pipe=if mode=="mrt" || mode.starts_with("q_"){None}else{
            let lib=d.new_library_with_source(&src,&CompileOptions::new()).expect("capture kernels");
            let key=mode.trim_end_matches(['4','8']);
            let f=lib.get_function(key,None).unwrap();Some(d.new_compute_pipeline_state_with_function(&f).unwrap())
        };
        let cost=if env::var_os("G02_TIMER").is_some()&&pipe.is_some(){Some(Cost02::build(d,out))}else{None};
        let sums=d.new_buffer(512*4,MTLResourceOptions::StorageModeShared);
        let dst=d.new_buffer((size[0] as u64)*(size[1] as u64)*8,MTLResourceOptions::StorageModePrivate);
        let mut rows=std::io::BufWriter::new(fs::File::create(out.join("class.csv")).unwrap());
        writeln!(rows,"frame,mode,group,eligible,city,opaque,changed,accepted,relief,weight,miss,aircraft,building,hill,with_target,complete,empty,allmiss,proved,false_empty,invalid,examples,compared,id_error,d_error,distinct,narrow").unwrap();
        Self{
            queue:if mode.starts_with("q_") {Some(rqueue::Probe::new(d,size,out,&src,&mode[2..]))}else{None},
            textures,selected:false,select,pipe,rows,sums,dst,mode,size,blocks,cost
        }
    }
    pub(in crate::apple) fn choose(&self,frame:i32)->bool{
        self.select.is_empty() || self.select.contains(&frame)
    }
    pub(in crate::apple) fn encode(&self,cmd:&CommandBufferRef,city:&AccelerationStructureRef,bounds:Option<&BufferRef>){
        if let Some(q)=&self.queue {q.encode(cmd,self.textures.each_ref().map(|t| t.as_ref()),city); return;}
        let Some(ref pipe)=self.pipe else{return;};
        let [w,h]=self.size.map(u64::from);
        let b=u64::from(self.blocks);
        if self.measured(){unsafe{self.sums.contents().cast::<u32>().write_bytes(0,512);}}
        let e=if let Some(c)=&self.cost{c.begin(cmd)}else{ cmd.new_compute_command_encoder() };
        e.set_label("G02 references");
        e.set_compute_pipeline_state(pipe);
        for (i,t) in self.textures.iter().enumerate(){e.set_texture(i as u64,Some(t));}
        e.set_acceleration_structure(2,Some(city));
        e.set_buffer(0,Some(&self.sums),0);
        e.set_buffer(1,Some(&self.dst),0);
        if let Some(b)=bounds{e.set_buffer(5,Some(b),0);}
        let arg=[w as u32,h as u32,b as u32,0u32];
        e.set_bytes(3,16,arg.as_ptr().cast());
        let wide=if matches!(self.mode.as_str(),"survey4"|"survey8"|"phase4"|"phase8"|"direct4"|"direct8"|"empty4"|"empty8"|"repeat4"|"repeat8"){8}else{b};
        e.dispatch_thread_groups(MTLSize::new(w.div_ceil(wide),h.div_ceil(wide),1),MTLSize::new(wide,wide,1));e.end_encoding();
    }
    fn measured(&self)->bool{
        self.mode.starts_with("survey")||self.mode.starts_with("audit")||self.mode.starts_with("check")||self.mode.starts_with("phase")||self.mode.starts_with("repeat")
    }
    pub(in crate::apple) fn report(&mut self,frame:i32){
        if let Some(q)=self.queue.as_mut(){q.report(frame);return;}
        if let Some(c)=&mut self.cost{c.end(frame,&self.mode);}
        if !self.measured(){return;}
        let sums=unsafe{std::slice::from_raw_parts(self.sums.contents().cast::<u32>(),512)};
        for i in 0..=14usize{
            let a=&sums[32*i..32*i+24];
            if i!=0 && a.iter().all(|&v|v==0){continue;}
            writeln!(self.rows,"{frame},{},{i},{}",self.mode,a.iter().map(|v|v.to_string()).collect::<Vec<_>>().join(",")).unwrap();
            if a[16]!=0 {self.rows.flush().unwrap();panic!("unexpected rejected hit {frame} {i}");}
        }
    }
}
