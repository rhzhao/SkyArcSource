// The slot is tied to this exact run and device. No mutable output, O01
// ray buffer, or world object is ever stored in the read-only set.
fn fixture_plan(jobs: &[Job]) -> Result<Vec<Job>,String> {
    let src = jobs.iter().copied().filter(|j| j.kind==Kind::Contiguous)
        .max_by_key(|j| j.n).ok_or("missing contiguous fixture")?;
    let mut seeds=vec![src];
    seeds.extend(jobs.iter().copied().filter(|j| j.kind==Kind::Texlin));
    for job in jobs {
        fixture_slot(&seeds,*job)?;
    }
    Ok(seeds)
}

fn fixture_slot(seeds:&[Job], job:Job) -> Result<Option<usize>,String> {
    let slot=match job.kind {
        Kind::Alu | Kind::Contiguous | Kind::Scattered =>
            seeds.iter().position(|s| s.kind==Kind::Contiguous && job.n<=s.n),
        Kind::Texlin | Kind::Texrand =>
            seeds.iter().position(|s| s.kind==Kind::Texlin && job.n==s.n),
        _ => return Ok(None),
    };
    slot.map(Some).ok_or_else(||format!("missing read-only input {} {}",job.label,job.n))
}

impl Gpu<'_> {
    fn prepare_fixtures(&mut self,jobs:&[Job],r:&mut Report)->Result<(),String> {
        let seeds=fixture_plan(jobs)?;
        let sizes:Vec<_>=seeds.iter().skip(1).map(|s|s.n).collect();
        let words=seeds[0].n + sizes.iter().sum::<usize>();
        let readers=jobs.iter().filter(|job|matches!(job.kind,
            Kind::Contiguous|Kind::Scattered|Kind::Alu|Kind::Texlin|Kind::Texrand)).count();
        r.fixture_audit=json!({"schema":1,"source_words":seeds[0].n,"texture_words":sizes,
            "source_count":1,"readers":readers,"planned_input_bytes":words*16,
            "input_words_checked":0,"alu_words_checked":0,"alu_outputs":0,
            "sealed_at":null,"max_abs":null,"first_error":null,"errors":0});
        for &seed in &seeds {
            self.gate.check()?;
            let fixture=self.prepare(seed,true)?;
            self.fixtures.push(fixture);
            r.peak_bytes=r.peak_bytes.max(self.d.current_allocated_size());
        }
        self.seeds=seeds;
        Ok(())
    }

    // Only called after every submitted GPU command has retired. The worker
    // is the sole submitter. Seal it before the first deferred read.
    fn audit(&self,r:&mut Report)->Result<(),String> {
        self.gate.seal_submissions()?;
        if r.submitted==0 || r.completed!=r.submitted || r.metal_error.is_some()
            || r.missing_callback.is_some() || self.seeds.len()!=self.fixtures.len() {
            return Err("incomplete fixture retirement".into());
        }
        r.fixture_audit["sealed_at"]=json!(r.submitted);
        let mut words=0usize;
        for b in &self.fixtures {
            self.gate.check()?;
            b.inputs(self.gate)?;
            words+=b.job.n;
            r.fixture_audit["input_words_checked"]=json!(words);
        }
        if r.fixture_audit["planned_input_bytes"] != json!(words*16) {
            return Err("fixture coverage mismatch".into());
        }
        let capture=self.captured.as_ref().ok_or("missing captured ALU output")?;
        let expected=if r.mode==Mode::Full {9} else {5};
        if capture.outputs!=expected { return Err("incomplete ALU observations".into()); }
        r.fixture_audit["alu_outputs"]=json!(capture.outputs);
        let checked=capture.audit(super::plan::N,||self.gate.check())?;
        r.fixture_audit["alu_words_checked"]=json!(super::plan::N);
        r.fixture_audit["first_error"]=json!(checked.first);
        r.fixture_audit["max_abs"]=json!(checked.max_abs);
        r.fixture_audit["errors"]=json!(checked.errors);
        for s in &mut r.samples {
            if s["test"]=="alu" {
                s["max_abs"]=json!(checked.max_abs);
                s["oracle_checked"]=json!(true);
                if checked.errors!=0 {
                    s["errors"]=json!(checked.errors);
                    s["first_error"]=json!(checked.first);
                }
            }
        }
        if checked.errors!=0 {
            r.errors+=checked.errors;
            if let Some(row)=r.tests.iter_mut().find(|row|row.test=="alu") {
                row.errors+=checked.errors;
            }
            return Err(format!("deferred ALU mismatch {:?}",checked.first));
        }
        self.gate.check()
    }
}

