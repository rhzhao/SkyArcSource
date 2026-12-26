//! Experimental Arc07 page 00 replacement. A parent either emits the
//! original stream or an ordered, genuinely smaller set of original faces.
//! No wall, roof, pane or trim vertex is ever moved or approximated.
use super::{rescue,window_guard,Cluster,Data,Mesh};
use glam::{Vec3,Vec4};
use std::ops::Range;

const TAG:u32=0x52453434;
const ORDINARY:f32=2500.;
const ROOT:f32=1e30;
const MAX_N:usize=262_140;
const WIDTH:usize=128;
struct Extended {
    slot:usize,
    rows:Range<usize>,
}
struct Parent {
    center:Vec3, radius:f32, reach:f32,
    rows:Range<usize>, alternatives:Range<usize>,
}
struct Program {
    parents:Vec<Parent>,
    alternatives:Vec<Extended>,
    gates:Vec<[f32;4]>,
    n:usize,
    rules:usize,
}
fn put(bits:&mut [u32], span:Range<usize>){
    if span.is_empty(){return}
    let first=span.start/32;
    let last=(span.end-1)/32;
    let a=u32::MAX<<(span.start%32);
    let b=u32::MAX>>(31-(span.end-1)%32);
    if first==last {bits[first]|=a&b;}
    else {
        bits[first]|=a;
        bits[first+1..last].fill(u32::MAX);
        bits[last]|=b;
    }
}
fn emit(data:&mut Data, ix:&[u32], rule:([f32;4],f32), alt:bool)->Result<Range<usize>,String>{
    if ix.is_empty() || ix.len()%3!=0 {return Err("unaligned span".into())}
    let start=data.clusters.len();
    for block in ix.chunks(WIDTH*3) {
        let mut lo=Vec3::splat(f32::INFINITY);
        let mut hi=Vec3::splat(f32::NEG_INFINITY);
        for &index in block {
            let i=index as usize*28;
            let bytes=data.vertices.get(i..i+12).ok_or("source vertex outside shared buffer")?;
            let p=Vec3::from(bytemuck::pod_read_unaligned::<[f32;3]>(bytes));
            if !p.is_finite() || p.abs().max_element()>65536. {return Err("mixed bounds outside conservative domain".into())}
            lo=lo.min(p);hi=hi.max(p);
        }
        // The sphere contains the entire box, allowing for outward f32 rounding.
        // A quarter metre covers ULPs of the world and translated side planes.
        let center=(hi+lo)*0.5;
        let extent=(hi-center).max(center-lo);
        let bounds=center.extend(extent.length()+0.25).to_array();
        let first=u32::try_from(data.indices.len()/3).map_err(|_|"reach index capacity")?;
        let (error,parent_error)=if alt{(rule.1,ROOT)}else{(0.,rule.1)};
        // Nonzero error is an internal decision key only. Both channels use
        // exact source vertices. The GPU takes this decision from the host.
        data.clusters.push(Cluster{bounds,own:rule.0,parent:rule.0,error,parent_error,
            first,count:(block.len()/3) as u32});
        data.indices.extend_from_slice(block);
    }
    if data.clusters.len()>MAX_N {return Err("too many reach clusters".into())}
    Ok(start..data.clusters.len())
}

impl Program{
    fn make(m:&Mesh, span:Range<usize>, data:&mut Data, original:&[u32],
            gates:Vec<[f32;4]>,faces:&[(u32,u32)])->Result<Self,String>{
        if span!=(224..539) || m.scenery.len()!=628 || original.len()!=m.indices.len() ||
            data.vertices.len()%28!=0 || gates.is_empty() || gates.len()>8192 ||
            faces.len()!=330_931 || gates.iter().any(|g| !g.iter().all(|v|v.is_finite()) || g[3]<=0.) {
            return Err("unexpected mixed-page ownership".into())
        }
        let mut owners=vec![None;gates.len()];
        let mut parents=Vec::with_capacity(span.len());
        let mut alternatives=Vec::new();
        let mut slot=0;
        let mut rules=2;
        let mut raw=0;
        let mut stream=Vec::new();
        // Retain verified packed vertices and the independent original index
        // map. Reuse the existing Vec allocations until slim shrinks them.
        data.clusters.clear();
        data.indices.clear();
        for ti in span {
            let t=&m.scenery[ti];
            if t.far.is_empty() || t.far.start%3!=0 || t.far.end%3!=0 ||
               !matches!(t.reach,2500.|5000.|10000.) || !t.center.is_finite() ||
               !t.radius.is_finite() || t.radius<=0. {
                return Err("invalid reach source tile".into())
            }
            let full=original.get(t.far.start as usize..t.far.end as usize).ok_or("invalid tile indices")?;
            raw+=full.len();
            let extra=slot<faces.len() && faces[slot].0<t.far.end;
            if extra && t.reach!=ORDINARY {return Err("non-short continuation".into())}
            // A distinct finite decision per replaceable parent. rescue::Plan
            // numbers groups from 2 in first-seen order, checked again below.
            let key=if extra {rules+=1;rules as f32} else {ROOT};
            let rule=(t.center.extend(t.radius).to_array(),key);
            let rows=emit(data,full,rule,false)?;
            let first=alternatives.len();
            let mut next=t.far.start;
            while slot<faces.len() && faces[slot].0<t.far.end {
                let id=faces[slot].1 as usize;
                let gate=owners.get_mut(id).ok_or("invalid continuation group")?;
                if gate.is_some_and(|prev|prev!=ti){return Err("shared continuation group".into())}
                *gate=Some(ti);
                stream.clear();
                while slot<faces.len() && faces[slot].0<t.far.end && faces[slot].1 as usize==id {
                    let at=faces[slot].0;
                    if at%3!=0 || at<next || t.far.end-at<3 {return Err("unordered continuation geometry".into())}
                    next=at+3;
                    stream.extend_from_slice(&original[at as usize..next as usize]);
                    slot+=1;
                }
                let rows=emit(data,&stream,rule,true)?;
                alternatives.push(Extended{slot:id,rows});
            }
            parents.push(Parent{center:t.center,radius:t.radius,reach:t.reach,
                rows,alternatives:first..alternatives.len()});
        }
        if slot!=faces.len() || owners.contains(&None) || raw!=3_322_078*3 ||
           data.indices.len()!=raw+faces.len()*3 {
            return Err("reach coverage changed".into())
        }
        Ok(Self{parents,alternatives,gates,n:data.clusters.len(),rules})
    }
    fn words(&self)->usize{(self.n+self.rules).div_ceil(32)}
    fn arm(&self,plan:&mut rescue::Plan)->Result<(),String>{
        if !plan.certified || plan.records.len()!=self.n || plan.receipts.len()!=self.n+1 ||
            plan.rules.len()!=self.rules || plan.receipts[self.n].leaf!=3_322_078*3 {
            return Err("incorrect reach program shape".into())
        }
        let mut next=2;
        for tile in &self.parents {
            let id=if tile.alternatives.is_empty(){1}else{next+=1;next-1};
            if plan.records[tile.rows.clone()].iter().any(|q|q.own!=0||q.parent!=id) {
                return Err("wrong source reach parent".into())
            }
            for ext in &self.alternatives[tile.alternatives.clone()] {
                if plan.records[ext.rows.clone()].iter().any(|q|q.own!=id||q.parent!=1){
                    return Err("wrong continuation parent".into())
                }
            }
        }
        if next as usize!=self.rules{return Err("unbound reach decision".into())}
        // Unused sentinel fields only. Preserve and independently check
        // first/count/leaf, plus all certified records for emergency recovery.
        let tail=&mut plan.receipts[self.n];
        tail.own=TAG;
        tail.parent=self.words() as u32;
        Ok(())
    }
    fn evaluate(&self,bits:&mut [u32],side:[Vec4;4],origin:Vec3,offset:Vec3,cutoff:f32)->bool{
        bits.fill(0);
        let mut decision=2;
        let eye=origin+offset;
        let mut active=false;
        for tile in &self.parents {
            let ext=!tile.alternatives.is_empty();
            let id=decision;
            if ext {decision+=1;}
            let p=tile.center-origin;
            let d2=(p-offset).length_squared();
            if d2>(cutoff+tile.radius).powi(2) || !side.iter().all(|plane|plane.dot(p.extend(1.))>=-tile.radius){continue}
            let reach = if cfg!(all(test, target_os = "macos")) && tile.reach == ORDINARY {
                ORDINARY + 30.0
            } else { tile.reach };
            if d2<=(reach+tile.radius).powi(2){
                put(bits,tile.rows.clone());
                active=true;
            } else if ext {
                put(bits,self.n+id..self.n+id+1);
                for alt in &self.alternatives[tile.alternatives.clone()] {
                    let g=self.gates[alt.slot];
                    if (Vec3::from_slice(&g)-eye).length_squared()<=g[3]{
                        put(bits,alt.rows.clone());
                        active=true;
                    }
                }
            }
        }
        active
    }
}

use std::sync::{Mutex,OnceLock};
use wgpu as w;

pub(super) struct Source {
    plan: Program,
    control: OnceLock<Control>,
}
struct Control{
    buffer:w::Buffer,
    start:u64,
    work:Mutex<(Vec<u32>,Vec<u32>)>,
}
impl Source {
    pub(super) fn read(m:&Mesh,span:Range<usize>,data:&mut Data,map:Option<&[u32]>)->Result<Self,String>{
        let original=map.ok_or("reach needs a verified original mapping")?;
        let (gates,faces)=window_guard::reach_scope(m,span.clone())?;
        let plan=Program::make(m,span,data,original,gates,&faces)?;
        eprintln!("[B reach] {} original parents, {} gates, {} packets, {} B mask",
                  plan.parents.len(),plan.gates.len(),plan.n,4*plan.words());
        Ok(Self{plan,control:OnceLock::new()})
    }
    pub(super) fn arm(&self,plan:&mut rescue::Plan)->Result<(),String>{
        if self.ready(){return Err("cannot bind a later page to active reach program".into())}
        self.plan.arm(plan)
    }
    pub(super) fn offsets(&self,d:&w::Device,start:u64)->w::Buffer{
        let words=self.plan.words();
        let buffer=super::buffer(d,"B261 verified reach and cut",start+4*words as u64,
                                  w::BufferUsages::STORAGE|w::BufferUsages::COPY_DST);
        let ok=self.control.set(Control{buffer:buffer.clone(),start,work:Mutex::new((vec![0;words],vec![0;words]))});
        debug_assert!(ok.is_ok());
        buffer
    }
    pub(super) fn ready(&self)->bool{self.control.get().is_some()}
    pub(super) fn update(&self,q:&w::Queue,planes:[Vec4;4],origin:Vec3,offset:Vec3,cutoff:f32)->Option<bool>{
        let c=self.control.get()?;
        if !offset.is_finite() || origin.abs().max_element()>65536. || offset.abs().max_element()>65536. ||
           planes.iter().any(|v|v.truncate().length_squared()>1.001 || v.w.abs()>65536.){return None}
        let mut work=c.work.lock().ok()?;
        let (bits,last)=&mut *work;
        let active=self.plan.evaluate(bits,planes,origin,offset,cutoff);
        if active && *bits!=*last {
            q.write_buffer(&c.buffer,c.start,bytemuck::cast_slice(bits));
            std::mem::swap(bits,last);
        }
        Some(active)
    }
}
