// Intervals are inclusive and refer to the frozen block order, never to a
// clock. Count payload bytes only: immutable inputs, one current output,
// writes reference and ALU capture. Driver allocations and BLAS are separate.
#[derive(Debug)]
struct FixtureWindow {
    first: usize,
    last: usize,
}
fn fixture_windows(jobs: &[Job], seeds: &[Job]) -> Result<(Vec<FixtureWindow>, usize), String> {
    let mut windows: Vec<_> = seeds.iter().map(|_| FixtureWindow {
        first: usize::MAX,
        last: 0,
    }).collect();
    for (index, &job) in jobs.iter().enumerate() {
        if let Some(i) = fixture_slot(seeds, job)? {
            windows[i].first = windows[i].first.min(index);
            windows[i].last = index;
        }
    }
    if windows.is_empty() || windows.iter().any(|w| w.first > w.last) {
        return Err("unused or empty fixture".into());
    }
    windows[0].first = 0; // shared source prepared during setup
    let mut peak = 0;
    for (i, &job) in jobs.iter().enumerate() {
        let mut words = 2 * super::plan::N; // writes reference and retained FP32 copy
        for (w, seed) in windows.iter().zip(seeds) {
            if w.first <= i && i <= w.last {
                words = words.checked_add(seed.n).ok_or("input size overflow")?;
            }
        }
        let bytes = words.checked_add(job.words()).and_then(|n| n.checked_mul(16))
            .ok_or("fixture size overflow")?;
        peak = peak.max(bytes);
    }
    if peak > 136 * 1024 * 1024 {
        return Err("lean full fixture budget exceeded".into());
    }
    Ok((windows, peak))
}

impl Gpu<'_> {
    fn prepare_fixtures(&mut self, jobs: &[Job], r: &mut Report) -> Result<Vec<FixtureWindow>, String> {
        let seeds = fixture_plan(jobs)?;
        let (windows, peak) = if r.mode == Mode::Full {
            fixture_windows(jobs, &seeds)?
        } else {
            (Vec::new(),20 * 1024 * 1024)
        };
        let sizes: Vec<_> = seeds.iter().skip(1).map(|s| s.n).collect();
        let words = seeds[0].n + sizes.iter().sum::<usize>();
        let readers = jobs
            .iter()
            .filter(|job| {
                matches!(
                    job.kind,
                    Kind::Contiguous | Kind::Scattered | Kind::Alu | Kind::Texlin | Kind::Texrand
                )
            })
            .count();
        r.fixture_audit = json!({"schema":1,"source_words":seeds[0].n,"texture_words":sizes,
            "source_count":1,"readers":readers,"planned_input_bytes":words*16,
            "input_words_checked":0,"alu_words_checked":0,"alu_outputs":0,
            "sealed_at":null,"max_abs":null,"first_error":null,"errors":0});
        eprintln!("Duo meter lean budget run={} mode={} cumulative_input_bytes={} peak_payload_bytes={} excludes=scene,blas,driver,aux",
            r.run, r.mode.name(), words*16, peak);
        self.seeds = seeds;
        self.fixtures.resize_with(self.seeds.len(), || None);
        for i in 0..self.seeds.len() {
            if i == 0 || r.mode == Mode::Quick {
                self.open_input(i,r)?;
            }
        }
        Ok(windows)
    }

    fn open_input(&mut self, i: usize, r: &mut Report) -> Result<(),String> {
        self.gate.check()?;
        let seed=self.seeds[i];
        if self.fixtures[i].is_some()
            || (seed.kind == Kind::Texlin && seed.n == 1 << 22 && self.fixtures[0].is_some())
        {
            return Err("overlapping lean fixture lifetime".into());
        }
        let b=self.prepare(seed,true)?;
        self.fixtures[i]=Some(b);
        r.peak_bytes=r.peak_bytes.max(self.d.current_allocated_size());
        Ok(())
    }

    // A block has returned from its autorelease pool before the last reader
    // can be audited. A failed audit leaves the run closed to further work.
    fn retire_input(&mut self, i:usize, r:&mut Report) -> Result<(),String> {
        self.gate.check()?;
        if r.submitted == 0 || r.completed != r.submitted || r.metal_error.is_some()
            || r.missing_callback.is_some() || r.retirement_unknown {
            return Err("incomplete fixture retirement".into());
        }
        let expected=self.seeds[i];
        let b=self.fixtures[i].take().ok_or("fixture already retired")?;
        let correct_input = match expected.kind {
            Kind::Contiguous => b.src.is_some() && b.tex.is_none(),
            Kind::Texlin => b.tex.is_some() && b.src.is_none(),
            _ => false,
        };
        if !correct_input
            || b.job.kind != expected.kind
            || b.job.n != expected.n
            || b.slot.is_some()
            || b.dst.is_some()
            || !b.rays.is_empty()
        {
            return Err("missing or mismatched shared input".into());
        }
        b.inputs(self.gate)?;
        let n=b.job.n;
        drop(b);
        self.gate.check()?;
        let checked=r.fixture_audit["input_words_checked"].as_u64().ok_or("missing group count")?;
        r.fixture_audit["input_words_checked"]=json!(checked+n as u64);
        Ok(())
    }

    fn group_edge(&mut self, windows:&[FixtureWindow], index:usize, before:bool, r:&mut Report)
        -> Result<(),String> {
        for (i,w) in windows.iter().enumerate() {
            if before && i != 0 && w.first == index {
                self.open_input(i,r)?;
            } else if !before && w.last == index {
                self.retire_input(i,r)?;
            }
        }
        Ok(())
    }

    // Only the final seal certifies the run. Full inputs were checked one
    // group at a time. Quick keeps its original end-of-loop verification.
    fn audit(&mut self, r: &mut Report) -> Result<(), String> {
        self.gate.seal_submissions()?;
        if r.submitted == 0
            || r.completed != r.submitted
            || r.metal_error.is_some()
            || r.missing_callback.is_some()
            || r.retirement_unknown
            || self.seeds.len() != self.fixtures.len()
        {
            return Err("incomplete fixture retirement".into());
        }
        r.fixture_audit["sealed_at"] = json!(r.submitted);
        if r.mode == Mode::Quick {
            for i in 0..self.fixtures.len() {
                self.retire_input(i,r)?;
            }
        }
        let words = r.fixture_audit["input_words_checked"].as_u64().ok_or("missing group count")?;
        if self.fixtures.iter().any(Option::is_some) || words == 0 ||
            r.fixture_audit["planned_input_bytes"] != json!(words * 16) {
            return Err("fixture coverage mismatch".into());
        }
