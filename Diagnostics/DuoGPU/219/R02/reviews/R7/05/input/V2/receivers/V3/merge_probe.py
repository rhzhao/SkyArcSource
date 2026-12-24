"""J05-R2-03, isolated clone only. Add a second check to the full VA proof.
This file is never imported by patch.py. The plain VO seal is not issued.
"""
import importlib.util
from pathlib import Path

HERE=Path(__file__).resolve().parent


def core():
    spec=importlib.util.spec_from_file_location('v3_full',HERE/'patch.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def prepare(read):
    baseline=core()
    if 'EDGE_ENABLED: bool = true' in read('v219.rs') or 'mod hiz219;' in read('mod.rs'):
        raise ValueError('isolate from V-B and edge candidate')
    added,changed=baseline.prepare(read)
    s=added['v3.rs']
    for key,value in [
        ('/* VB complete */','|| !self.port_hit'),
        ('// VB module','#[path = "v3_merge.rs"] mod merge;'),
        ('// VB pending','merged: merge::Plan, merge_buffers: Vec<Buffer>,'),
        ('// VB device','merge_log: BufWriter<File>, port_hit:bool,'),
        ('/* VB init */','merge_log,port_hit:false,'),
        ('            Ok(Self {','''            let mut merge_log=BufWriter::new(File::create_new(dir.join("v3.merge.csv")).map_err(io)?);
            writeln!(merge_log,"serial,group,head,tail,ordinal,lo,hi,page,tile,generation,first,end,samples").map_err(io)?;
            Ok(Self {'''),
        ('// VB issue','''// Keep separate result buffers. Clear the same private depth again.
        let mut merged=merge::Plan::new(&slots,&pages)?;
        merged.append_port(self.serial+1,&slots);
        let merge_buffers=count_samples(d,cmd,size,&merged.draws,pipes,readonly,&bind,&depth,false,u,false,
            |e,_,s| city[s.page].witness_draw219(e,s.first..s.first+s.count))?;'''),
        ('/* VB result */','merged,merge_buffers,'),
        ('// VB finish','''if p.merge_buffers.len()!=groups(p.merged.draws.len()) {
            return Err("missing merge group".into());
        }
        let mut original=Vec::new();
        if audit::port(serial) {
            for (g,b) in p.batches.iter().enumerate(){
                let n=(p.slots.len()-g*GROUP).min(GROUP);
                original.extend_from_slice(audit::controls(&readback(b,n+3)?,n)?);
            }
        }
        let mut positive=false;
        for (g,b) in p.merge_buffers.iter().enumerate(){
            let n=(p.merged.draws.len()-g*GROUP).min(GROUP);
            let words=readback(b,n+3)?;
            record_controls(&mut self.controls,serial,"VM",g,n,&words)?;
            positive|=p.merged.positives(g*GROUP,audit::controls(&words,n)?,&original)?;
            p.merged.record(serial,g,&p.pages,&words,&mut self.merge_log)?;
        }
        self.port_hit |= audit::port(serial) && positive;
        if serial==276 && !self.port_hit {return Err("missing VM visible port geometry".into())}
        self.merge_log.flush().map_err(io)?;'''),
        ('let _ = self.rows.flush();','let _ = self.merge_log.flush();\n        let _ = self.rows.flush();'),
        ('let mode = "VO";','let mode = "VM";'),
    ]:
        s=baseline.one(s,key,value)
    added.update({'v3.rs':s,'v3_merge.rs':(HERE/'v3_merge.rs').read_text()})
    return added,changed


def apply(root:Path,*,r7=False):
    return core()._fixture(root,'VM',prepare,r7=r7)
