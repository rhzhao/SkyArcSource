    #[test]
    fn full_plan_excludes_large_overlap_and_rejects_budget_violation() {
        let mut jobs=plan(true,true);
        let seeds=fixture_plan(&jobs).unwrap();
        let (w,peak)=fixture_windows(&jobs,&seeds).unwrap();
        assert_eq!(peak,136*1024*1024);
        assert_eq!(seeds.iter().map(|x| x.n*16).sum::<usize>(),133*1024*1024);
        assert!(w[0].last<w[3].first && w[1].last<w[2].first && w[2].last<w[3].first);
        // Introduce a late reader of the 64 MiB source after the last texture.
        jobs.push(jobs[w[0].last]);
        assert_eq!(fixture_windows(&jobs,&seeds).unwrap_err(),"lean full fixture budget exceeded");
    }
    fn scaled_full() -> Vec<Job> {
        // Same block order, identities and row boundaries with the three texture
        // extents reduced to 1 / 2 / 4 pages. No large hardware allocations.
        let mut jobs=plan(true,true);
        for job in &mut jobs {
            if matches!(job.kind, Kind::Contiguous|Kind::Scattered|Kind::Texlin|Kind::Texrand) {
                job.n=match job.n {65536=>65536, N=>131072, 4194304=>N,_=>unreachable!()};
            }
        }
        jobs
    }
    #[test]
    fn scaled_full_handoff_audits_and_drops_each_group_once() {
        let (gate,ledger)=(Control::default(),Rc::new(Ledger::default()));
        let mut gpu=mock(&gate,&ledger);
        let mut r=super::fixture(Mode::Full);
        r.lean_host=true;
        let jobs=scaled_full();
        let windows=gpu.prepare_fixtures(&jobs,&mut r).unwrap();
        assert_eq!(ledger.live.get(),1);
        for (i,&job) in jobs.iter().enumerate() {
            gpu.group_edge(&windows,i,true,&mut r).unwrap();
            let slot=fixture_slot(&gpu.seeds,job).unwrap();
            if let Some(n)=slot {
                assert!(gpu.fixtures[n].is_some());
                if n==3 {assert!(gpu.fixtures[0].is_none())}
                let output=gpu.prepare(job,false).unwrap();
                assert!(output.dst.is_some());
                drop(output);
            }
            gpu.group_edge(&windows,i,false,&mut r).unwrap();
            if let Some(n)=slot {
                if i==windows[n].last {
                    assert!(gpu.fixtures[n].is_none());
                    assert!(gpu.prepare(job,false).is_err());
                    assert!(gpu.retire_input(n,&mut r).is_err());
                }
            }
        }
        assert_eq!(ledger.live.get(),0);
        assert_eq!(r.fixture_audit["input_words_checked"],11*65536);
        assert_eq!(r.fixture_audit["readers"],13);
        assert_eq!(r.fixture_audit["planned_input_bytes"],11*65536*16);
        let data=(0..N).map(verify::alu).collect::<Vec<_>>();
        let mut capture=verify::Capture::default();
        for _ in 0..9 { assert_eq!(capture.observe(&data).unwrap().errors,0); }
        gpu.captured=Some(capture);
        gpu.audit(&mut r).unwrap();
        assert_eq!(r.fixture_audit["alu_outputs"],9);
        assert_eq!(r.fixture_audit["alu_words_checked"],N);
        assert_eq!(r.fixture_audit["sealed_at"],r.submitted);
        assert!(gate.seal_submissions().is_err());
    }
    #[test]
    fn group_faults_stop_before_new_allocation_no_retry() {
        for fault in 0..5 {
            let (gate,ledger)=(Control::default(),Rc::new(Ledger::default()));
            let mut gpu=mock(&gate,&ledger);
            let mut r=super::fixture(Mode::Full);
            r.lean_host=true;
            let jobs=scaled_full();
            let w=gpu.prepare_fixtures(&jobs,&mut r).unwrap();
            let mut result=Ok(());
            for i in 0..=w[0].last {
                gpu.group_edge(&w,i,true,&mut r).unwrap();
                if i==w[0].last {
                    match fault {
                        0=>gate.cancel("memory"),
                        1=>r.completed-=1,
                        2=>r.metal_error=Some((5,2,r.submitted)),
                        3=>unsafe { (*gpu.fixtures[0].as_ref().unwrap().src.as_ref().unwrap()
                                  .contents().add(N-1))[0]^=1; },
                        _=>r.retirement_unknown=true,
                    }
                }
                result=gpu.group_edge(&w,i,false,&mut r);
                if result.is_err() {break;}
            }
            assert!(result.is_err() && gpu.fixtures[3].is_none());
            assert_eq!(r.fixture_audit["input_words_checked"],3*65536);
            assert_eq!(ledger.created.get(),3);
            drop(gpu);
            assert_eq!(ledger.live.get(),0);
            r.finish(result,gate.close());
            assert!(!r.deferred_verified && !r.recovery_safe() && !r.expected());
            assert_eq!(r.valid(),0);
        }
    }
