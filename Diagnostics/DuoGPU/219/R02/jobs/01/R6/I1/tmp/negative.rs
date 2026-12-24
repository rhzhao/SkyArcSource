    #[test]
    fn zero_menu_stops_once_without_a_workload() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        let frame = FakeDraw { scene: Some(()), ..Default::default() };
        let state = c.meter.as_ref().unwrap().notice.as_ref().unwrap().state.clone();
        let mut draws = 0;
        for _ in 0..400 {
            assert!(!c.meter_tick());
            if !c.redraw { continue; }
            draws += 1;
            c.redraw = false;
            c.dirty = false;
            let epoch = frame.render(&c, None).unwrap();
            assert!(!Notice::presented(&state, epoch, 0.));
            assert!(!Notice::presented(&state, epoch, 0.));
            assert!(!Notice::presented(&state, epoch, 7.));
            assert!(draws <= 3);
        }
        assert_eq!(draws, 3);
        assert_eq!(state.load(Ordering::Acquire), u64::MAX);
        for _ in 0..360 {
            c.meter_stop("background");
            c.meter_stop("memory");
            assert!(!c.meter_tick() && !c.redraw && !c.dirty);
            assert_eq!(frame.render(&c, None), None);
        }
        let panel = c.meter.as_ref().unwrap();
        assert!(panel.report.is_none() && panel.task.is_none());
        assert_eq!(c.gpu.drains, 0);
        c.meter_action(Button::Back);
        assert!(c.meter.is_none() && c.dirty && !c.redraw);
    }
    #[test]
    fn mixed_unsubmitted_and_zero_share_one_budget() {
        let mut c = screenshot_client();
        c.gpu.ready = true;
        let mut frame = FakeDraw { scene: Some(()), ..Default::default() };
        assert!(!c.meter_tick() && c.redraw);
        c.dirty = false;
        // Simulate a drawable acquisition failure, redraw remains set.
        for _ in 0..15 {
            assert!(!c.meter_tick() && !c.redraw);
        }
        assert!(!c.meter_tick() && c.redraw);
        c.redraw = false;
        frame.ui.pending = Some(());
        assert!(frame.render(&c,None).is_none());
        c.meter_stop("background");
        frame.ui.pending = None;
        let last = frame.render(&c,None).unwrap();
        let n = c.meter.as_ref().unwrap().notice.as_ref().unwrap();
        assert!(!Notice::presented(&n.state, last, -1.));
        assert!(!Notice::presented(&n.state, last, 4.));
        assert_eq!(n.state.load(Ordering::Acquire), u64::MAX);
        for _ in 0..360 {assert!(!c.meter_tick() && !c.redraw);}
    }
    #[test]
    fn natural_retries_pressure_and_simultaneous_duplicates() {
        let c = screenshot_client();
        let n = c.meter.as_ref().unwrap().notice.as_ref().unwrap();
        for _ in 0..64 { n.defer(); }
        for t in [f64::INFINITY, f64::NAN] {
            let epoch = n.begin().unwrap();
            assert!(!Notice::presented(&n.state, epoch, t));
            assert!(!Notice::presented(&n.state, epoch, 1.));
        }
        n.invalidate();
        let epoch = n.begin().unwrap();
        std::thread::scope(|s| {
            for _ in 0..8 {
                let state = n.state.clone();
                s.spawn(move || assert!(!Notice::presented(&state,epoch,0.)));
            }
        });
        assert_eq!(n.state.load(Ordering::Acquire), u64::MAX);
        for _ in 0..360 { assert!(!n.request() && n.begin().is_none()); }
    }
    #[test]
    fn two_zero_presentations_then_positive_only_once() {
        let notice = Notice::default();
        for _ in 0..2 {
            let epoch = notice.begin().unwrap();
            assert!(!Notice::presented(&notice.state, epoch, 0.));
            notice.invalidate();
        }
        let last = notice.begin().unwrap();
        assert!(Notice::presented(&notice.state,last,1.));
        assert!(!Notice::presented(&notice.state,last,0.));
        assert!(!Notice::presented(&notice.state,last,1.));
        for _ in 0..360 { assert!(!notice.request() && notice.begin().is_none()); }
    }
