fn fixture(mode: Mode) -> Report {
    fixture_guard(mode, false)
}
fn fixture_guard(mode: Mode, guard: bool) -> Report {
    let req = Request {
        run: format!("CPU-FIXTURE-{}", mode.name()),
        mode,
        automatic: true,
        dvfs_guard: guard,lean_host:false,
        recovery: if guard { None } else { Some(vec![]) },
    };
    let mut r = Report::new(&req);
    r.gpu = "CPU-FIXTURE".into();
    r.rt = true;
    r.library_sha256 = SHAS[1];
    r.created = 3;
    r.peak_objects = 2;
    r.submitted = if mode == Mode::Full { 2 } else { 1 };
    r.completed = r.submitted;
    let offset = std::cell::Cell::new(0.0);
    let control = |r: &mut Report, job: plan::Job, role: &str, ordinal: usize| {
        let (test, n) = if role == "warmup" {
            (job.label, job.n)
        } else {
            ("writes", plan::N)
        };
        r.submitted += 1;
        r.completed += 1;
        let start = r.submitted as f64 * 0.001 + offset.get();
        r.record_sample(json!({"test":test,"n":n,"block":job.label,"block_n":job.n,"role":role,"ordinal":ordinal,
            "thermal0":0,"thermal1":0,"gpu_start":start,"gpu_end":start+0.0001,
            "loops":if role=="warmup"{job.loops()}else{1},"errors":0,"valid":false,"gpu_ms":0.1,"fixture":"CPU-FIXTURE"}));
    };
    control(&mut r, plan::REFERENCE, "reference_warmup", 0);
    let jobs = if matches!(mode, Mode::Cancel | Mode::Fail) {
        vec![plan::REFERENCE]
    } else {
        plan(mode == Mode::Full, true)
    };
    for job in jobs {
        control(&mut r, job, "warmup", 0);
        if guard && job.label == "alu" {
            offset.set(0.006);
            for i in 0..2 {
                control(&mut r, job, "dvfs_settle", i);
            }
        }
        for i in 0..3 {
            control(&mut r, job, "before", i);
        }
        let mut row = Row::new(job);
        row.post_warmup_cpu_ms = guard.then_some(0.2);
        if guard && job.label == "alu" {
            row.post_warmup_cpu_ms = Some(6.0);
            row.settle_trigger_ms = Some(6.0);
        }
        if matches!(job.kind, plan::Kind::Trace(..)) {
            row.hits = 131072;
        }
        let mut times = vec![];
        if job.label == "writes" && matches!(mode, Mode::Fail | Mode::Cancel) {
            if mode == Mode::Fail {
                r.injected = true;
                row.errors = 1;
                r.errors = 1;
            }
            r.submitted += 1;
            r.completed += 1;
            let start = r.submitted as f64 * 0.001;
            r.record_sample(json!({"thermal0":0,"thermal1":0,"gpu_start":start,"gpu_end":start+0.0001,"test":"writes","n":job.n,"block":job.label,"block_n":job.n,
                "role":"sample","ordinal":0,"cancelled":mode==Mode::Cancel,"errors":row.errors,"valid":false,
                "gpu_ms":0.1,"fixture":"CPU-FIXTURE"}));
            row.summarize(&[], &[0.1; 3], &[], mode == Mode::Cancel);
            r.tests.push(row);
            break;
        }
        for i in 0..job.repeats(mode) {
            let valid = job.measured() && job.label != "empty";
            let ms = (i + 1) as f64 / 100.;
            if valid {
                times.push(ms)
            }
            row.checks += 1;
            r.submitted += 1;
            r.completed += 1;
            let start = r.submitted as f64 * 0.001 + offset.get();
            r.record_sample(json!({"thermal0":0,"thermal1":0,"gpu_start":start,"gpu_end":start+ms/1000.,"test":job.label,"n":job.n,"block":job.label,"block_n":job.n,
                "role":if job.measured(){"sample"}else{"check"},"ordinal":i,"errors":0,"hits":row.hits,
                "valid":valid,"gpu_ms":ms,"fixture":"CPU-FIXTURE"}));
        }
        for i in 0..3 {
            control(&mut r, job, "after", i);
        }
        row.summarize(&times, &[0.1; 3], &[0.1; 3], false);
        r.tests.push(row);
    }
    match mode {
        Mode::Cancel => r.finish(Err("cancelled".into()), Some("auto-cancel")),
        Mode::Fail => r.finish(Err("injected memory lane".into()), None),
        _ => r.finish(Ok(()), None),
    }
    r
}
