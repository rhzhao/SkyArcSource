#[path="rqueue.rs"] mod rqueue;
use super::*;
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
    blocks:u32,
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
        let sums=d.new_buffer(512*4,MTLResourceOptions::StorageModeShared);
        let dst=d.new_buffer((size[0] as u64)*(size[1] as u64)*8,MTLResourceOptions::StorageModePrivate);
        let mut rows=std::io::BufWriter::new(fs::File::create(out.join("class.csv")).unwrap());
        writeln!(rows,"frame,mode,group,eligible,city,opaque,changed,accepted,relief,weight,miss,aircraft,building,hill,with_target,complete,empty,allmiss,proved,false_empty,invalid,examples,compared,id_error,d_error,distinct,narrow").unwrap();
        Self{
            queue:if mode.starts_with("q_") {Some(rqueue::Probe::new(d,size,out,&src,&mode[2..]))}else{None},
            textures,selected:false,select,pipe,rows,sums,dst,mode,size,blocks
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
        let e=cmd.new_compute_command_encoder();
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
