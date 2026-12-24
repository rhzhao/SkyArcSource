from pathlib import Path
import os
p=Path('meter/worker.rs')
s=p.read_text()
def sub(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
sub('    closed: bool,','    closed: bool,\n    submissions_sealed: bool,')
sub('    fn close(&self)', '''    fn seal_submissions(&self)->Result<(),String> {
        let mut life=self.0.lock().unwrap_or_else(|p|p.into_inner());
        if life.stop.is_some(){return Err("cancelled".into());}
        if life.closed || life.submissions_sealed || life.pending.is_some() || life.scheduling {
            return Err("cannot seal an active or closed queue".into());
        }
        life.submissions_sealed=true;
        Ok(())
    }
    fn close(&self)''')
sub('if life.stop.is_some() || life.closed {','if life.stop.is_some() || life.closed || life.submissions_sealed {')
sub('    alu_reference: Vec<Word>,','''    alu_reference: Vec<Word>,
    seeds: Vec<Job>,
    fixtures: Vec<Buffers>,
    captured: Option<verify::Capture>,''')
sub('''        let e = cb.new_compute_command_encoder();''','''        let read = match b.slot {
            Some(i) => self.fixtures.get(i).ok_or("read-only input no longer available")?,
            None => b,
        };
        let e = cb.new_compute_command_encoder();''')
sub('if let Some(src) = &b.src {','if let Some(src) = &read.src {')
sub('if let Some(tex) = &b.tex {','if let Some(tex) = &read.tex {')
sub('fn prepare(&self, job: Job)', 'fn prepare(&self, job: Job, seed:bool)')
sub('''        let mut b = Buffers {
            job,''','''        let slot = if seed || self.seeds.is_empty() {None} else {fixture_slot(&self.seeds,job)?};
        let mut b = Buffers {
            job,
            slot,
            capture: (slot.is_some() && job.kind==Kind::Alu).then(verify::Capture::default),''')
sub('        if job.words() != 0 {','        if !seed && job.words() != 0 {')
sub('''        self.gate.check()?;
        match job.kind {''','''        self.gate.check()?;
        if slot.is_some() { return Ok(b); }
        match job.kind {''')
sub('''    job: Job,
    dst:''','''    job: Job,
    slot: Option<usize>,
    capture: Option<verify::Capture>,
    dst:''')
sub('inject: bool) -> Check {','inject: bool) -> Result<Check,String> {')
sub('''        let mut check = verify::verify(''','''        if let Some(capture)=self.capture.as_mut() {
            return capture.observe(out);
        }
        let mut check = verify::verify(''')
sub('''        check
    }
    fn inputs''','''        Ok(check)
    }
    fn inputs''')
sub("impl Gpu<'_> {\n    fn sample(",(Path(os.environ["J"])/"tmp/fixtures.inc").read_text()+"impl Gpu<'_> {\n    fn sample(")
sub('''            inject,
        );
        r.injected''','''            inject,
        )?;
        r.injected''')
sub('''        if matches!(job.kind, Kind::Layers(_)) {
            data["fixtures"]''','''        if b.capture.is_some() {
            data["max_abs"]=json!(null);
            data["oracle_checked"]=json!(false);
        }
        if matches!(job.kind, Kind::Layers(_)) {
            data["fixtures"]''')
sub('fn block(&self, job:', 'fn block(&mut self, job:')
sub('let mut b = self.prepare(job)?;', 'let mut b = self.prepare(job,false)?;')
sub('''            b.inputs(self.gate)?;
            if job.measured()''','''            if b.slot.is_none() {
                b.inputs(self.gate)?;
            }
            if let Some(capture)=b.capture.take() {
                if self.captured.replace(capture).is_some(){return Err("duplicate ALU capture".into());}
            }
            if job.measured()''')
sub('''        alu_reference: Vec::new(),''','''        alu_reference: Vec::new(),
        seeds:Vec::new(),
        fixtures:Vec::new(),
        captured:None,''')
sub('''    if let Some(job) = jobs.iter().find(|job| job.kind == Kind::Alu) {''','''    if r.lean_host {
        gpu.prepare_fixtures(&jobs,r)?;
    } else if let Some(job) = jobs.iter().find(|job| job.kind == Kind::Alu) {''')
sub('gpu.prepare(REFERENCE)?','gpu.prepare(REFERENCE,false)?')
sub('''        return Err("negative control did not trigger".into());
    }
    Ok(())''','''        return Err("negative control did not trigger".into());
    }
    if r.lean_host {
        let verify_start=Instant::now();
        let result=gpu.audit(r);
        r.deferred_verify_ms=Some(milliseconds(verify_start));
        if let Err(error)=result {
            if error!="cancelled" && r.fixture_audit["first_error"].is_null() {
                r.fixture_audit["first_error"]=json!(error);
                r.fixture_audit["errors"]=json!(1);
            }
            return Err(error);
        }
        r.deferred_verified=true;
    }
    Ok(())''')
p.write_text(s)
