import pathlib
f=pathlib.Path('/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-1/graphics/src/main.rs')
t=f.read_text()
def sub(a,b,n=1):
    global t
    assert t.count(a)==n,(t.count(a),a)
    t=t.replace(a,b)
sub("mod battle_check;\n","mod battle_check;\nmod battle_demo;\n")
sub("""    /// Key that asked to leave the battle, waiting for a second press.
""","""    /// Keep ruins and burnt ground between sessions. Only the window turns this
    /// on: tests, checks, timed runs and the demo never touch the player's file.
    persistent: bool,
    /// Ground target given to Blue 2, marked until it is struck or given up.
    order: Option<hud::tactical::Order>,
    /// Key that asked to leave the battle, waiting for a second press.
""")
sub("""const BATTLE: usize = 10;
""","""const BATTLE: usize = 10;
/// The runway start of the three minute demo.
const DEPARTURE: usize = 1;
""")
sub("""fn advance(s: &mut Session, elapsed: std::time::Duration, input: PilotInput, gun: bool) {
""","""fn advance(s: &mut Session, elapsed: std::time::Duration, input: PilotInput, gun: bool) {
    // The demo flies itself. Nothing held on the keyboard may reach it.
    if s.sortie_active() || s.sortie_done() {
        s.update(elapsed, PilotInput::default());
        return;
    }
""")
sub("""        let battle = flags("--battle") && soak.is_none();
""","""        let demo = flags("--battle-demo") && soak.is_none();
        let battle = flags("--battle") && soak.is_none() && !demo;
""")
sub("""        let mut s = if drone {
""","""        let mut s = if demo {
            Session::new(DEPARTURE, true)
        } else if drone {
""")
sub("""        if battle {
            s.start_battle();
        }
        Self {
""","""        if battle {
            s.start_battle();
        }
        if demo {
            s.start_sortie();
        }
        Self {
""")
sub("""(flags("--day") || battle && !flags("--dusk")).into()""","""(flags("--day") || (battle || demo) && !flags("--dusk")).into()""")
sub("""                camera: if drone ||""","""                camera: if demo {
                    0
                } else if drone ||""")
sub("""            notice: None,
            leaving: None,
            option_up: None,
""","""            notice: None,
            persistent: false,
            order: None,
            leaving: None,
            option_up: None,
""")
sub("""    /// Start a battle from the present position. Live Arc 07 only.
    fn engage(&mut self) {
        self.s.start_battle();
        self.notice = None;
        self.leaving = None;
""","""    /// The three minute demo is on screen, running or at its last frame.
    fn demo(&self) -> bool {
        self.s.sortie_active() || self.s.sortie_done()
    }
    /// The window keeps what the player destroys. Call once, before flying.
    fn persist(&mut self) {
        self.persistent = true;
        if self.s.battle.is_some() && !self.demo() {
            self.s.persistent_battle();
        }
    }
    /// Every battle that the player flies starts here. When it replaces another
    /// one, load the new Session first, so that the old battle has been saved.
    fn begin_battle(&mut self) {
        self.s.start_battle();
        if self.persistent && self.s.battle.is_some() {
            self.s.persistent_battle();
        }
        self.notice = None;
        self.leaving = None;
        self.order = None;
    }
    /// Swap in a flight with standard weather, not the settings of the last one.
    fn load(&mut self, next: Session) {
        self.s = next;
        self.settle();
        self.previous_jet = None;
        self.notice = None;
        self.leaving = None;
        self.order = None;
        self.opt.camera = 0;
        self.opt.center();
    }
    fn start_demo(&mut self) {
        let mut next = Session::new(DEPARTURE, true);
        next.start_sortie();
        self.load(next);
    }
    /// From the demo to the same 4v4 that opens with the app.
    fn leave_demo(&mut self) {
        self.load(Session::new(BATTLE, true));
        self.begin_battle();
    }
    fn demo_key(&mut self, k: Key) {
        match k {
            Key::Space if self.s.sortie_active() => self.s.paused = !self.s.paused,
            Key::KeyR => self.start_demo(),
            Key::Enter => self.leave_demo(),
            Key::KeyL => self.opt.time_of_day = self.opt.time_of_day.next(),
            Key::KeyH => self.hud = !self.hud,
            _ => {}
        }
    }
    /// Start a battle from the present position. Live Arc 07 only.
    fn engage(&mut self) {
        self.begin_battle();
""")
sub("""        if kind == Kind::Ground {
            let me = b.snap.player().pose;
            b.input.aim = hud::tactical::ground_aim(me.p, me.forward());
        }
        b.input.launch = Some(kind);
    }
""","""        let mut straight = false;
        if kind == Kind::Ground {
            let me = b.snap.player().pose;
            b.input.aim = strike::designate(me, &b.snap.wards).map(|v| v.0);
            straight = b.input.aim.is_none();
        }
        b.input.launch = Some(kind);
        if straight {
            self.say("NO GROUND POINT   /   UNGUIDED");
        }
    }
    /// Send Blue 2 to whatever lies under the nose.
    fn send_wingman(&mut self) {
        let Some(b) = self.s.battle.as_mut() else {
            return;
        };
        if let Some(msg) = hud::tactical::wingman_refusal(b) {
            self.say(msg);
            return;
        }
        let Some((at, building)) = strike::designate(b.snap.player().pose, &b.snap.wards) else {
            self.say("POINT THE NOSE AT A TARGET");
            return;
        };
        b.assign_strike(Some(at));
        self.order = Some(hud::tactical::Order {
            at,
            building,
            time: b.snap.time,
        });
        self.say("BLUE 2   ATTACKING");
    }
    fn recall_wingman(&mut self) {
        let Some(b) = self.s.battle.as_mut() else {
            return;
        };
        b.assign_strike(None);
        let had = self.order.take().is_some();
        self.say(if had {
            "BLUE 2   REJOINING"
        } else {
            "BLUE 2   NO GROUND TARGET"
        });
    }
    /// Blue 2 has struck, given up or been lost.
    fn review_order(&mut self) {
        let open = match (&self.order, &self.s.battle) {
            (Some(order), Some(b)) => order.open(b),
            _ => false,
        };
        if !open {
            self.order = None;
        }
    }
""")
sub("""        let Some(b) = self.s.battle.as_mut() else {
            if option && k == KeyB""","""        // Held, not just released: a plain D is the roll control.
        if option && k == KeyD {
            if self.s.battle.is_none() || self.confirm(k) {
                self.start_demo();
            }
            return true;
        }
        let Some(b) = self.s.battle.as_mut() else {
            if option && k == KeyB""")
sub("""                let mut next = Session::for_jet(self.s.demo, true, self.s.profile(), false);
                next.start_battle();
                self.reload(next);
                self.notice = None;
                self.leaving = None;
""","""                self.reload(Session::for_jet(
                    self.s.demo,
                    true,
                    self.s.profile(),
                    false,
                ));
                self.begin_battle();
""")
sub("""                    self.s.exit_battle();
""","""                    self.s.exit_battle();
                    self.order = None;
""")
sub("""            Digit1 | Digit2 | Digit3 | KeyT if chord => {""","""            Digit1 | Digit2 | Digit3 | Digit4 | Digit5 | Digit6 | KeyT if chord => {""")
sub("""                        Digit3 => self.launch(Kind::Ground),
""","""                        Digit3 => self.launch(Kind::Ground),
                        Digit4 => self.launch(Kind::Bomb),
                        Digit5 => self.send_wingman(),
                        Digit6 => self.recall_wingman(),
""")
sub("""        // Option B is not the wheel brake.
        let chord = k == Key::KeyB && self.option_down();
""","""        // Option B is not the wheel brake, Option D is not a roll.
        let chord = matches!(k, Key::KeyB | Key::KeyD) && self.option_down();
""")
sub("""        self.s.reload(next);
        self.keys.clear();
        self.drag = false;
""","""        self.s.reload(next);
        self.settle();
    }
    fn settle(&mut self) {
        self.keys.clear();
        self.drag = false;
        self.option_up = None;
""")
sub("""        use Key::*;
        if self.combat(k) {
""","""        use Key::*;
        if self.demo() {
            self.demo_key(k);
            return;
        }
        if self.combat(k) {
""")
sub("""        d.hud.notice.set(notice);
""","""        d.hud.notice.set(notice);
        d.hud.order.set(self.order);
""")
sub("""        let (input, gun, notice) = (self.input(), self.gun(), self.message());
""","""        self.review_order();
        let (input, gun, notice) = (self.input(), self.gun(), self.message());
""")
sub("""        let Some(d) = self.d.as_mut() else { return };
""","""        let demo = self.demo();
        let Some(d) = self.d.as_mut() else { return };
""")
sub("""            } if self.s.battle.is_some() && !self.s.paused => {
""","""            } if self.s.battle.is_some() && !self.s.paused && !demo => {
""")
sub("""                    self.drag = true;
                    self.press =""","""                    // The demo has its own camera.
                    self.drag = !demo;
                    self.press =""")
sub("""                    let mut game = Game::new(&args);
""","""                    let mut game = Game::new(&args);
                    if !game.smoke && game.soak.is_none() {
                        game.persist();
                    }
""")
sub("""    if has("--battle") || has("--battle-check") {
""","""    let fight = [
        "--battle",
        "--battle-check",
        "--battle-demo",
        "--battle-demo-check",
    ];
    if fight.into_iter().any(has) {
""")
sub("""    if let Some(i) = args.iter().position(|v| v == "--battle-check") {
        let Some(dir) = args.get(i + 1).filter(|v| !v.starts_with("--")) else {
            eprintln!("SkyArc: --battle-check needs an output directory");
            std::process::exit(2)
        };
        std::process::exit(i32::from(!battle_check::run(dir.as_ref(), &args)));
    }
""","""    type Check = fn(&std::path::Path, &[String]) -> bool;
    let checks: [(&str, Check); 2] = [
        ("--battle-check", battle_check::run),
        ("--battle-demo-check", battle_demo::run),
    ];
    for (name, check) in checks {
        let Some(i) = args.iter().position(|v| v == name) else {
            continue;
        };
        let Some(dir) = args.get(i + 1).filter(|v| !v.starts_with("--")) else {
            eprintln!("SkyArc: {name} needs an output directory");
            std::process::exit(2)
        };
        std::process::exit(i32::from(!check(dir.as_ref(), &args)));
    }
""")
sub("use sky_battle::{Command, Kind};","use sky_battle::{strike, Command, Kind};")
# tests
sub("""        for bad in ["--arc49", "--drone", "--solo"] {
            assert!(launch_args(["--battle", bad].map(String::from).to_vec()).is_err());
        }
    }
""","""        for bad in ["--arc49", "--drone", "--solo"] {
            for mode in ["--battle", "--battle-demo", "--battle-demo-check"] {
                assert!(launch_args([mode, bad].map(String::from).to_vec()).is_err());
            }
        }
    }

    #[test]
    fn the_demo_is_one_chord_away_and_hands_back_a_fresh_battle() {
        for (light, time) in [
            ("--day", gpu::TimeOfDay::Day),
            ("--dusk", gpu::TimeOfDay::Dusk),
            ("--night", gpu::TimeOfDay::Night),
        ] {
            let app = Game::new(&["--battle-demo", light].map(String::from));
            assert!(app.demo() && app.s.sortie_active() && !app.persistent);
            assert_eq!((app.s.demo, app.opt.camera), (DEPARTURE, 0));
            assert_eq!(app.opt.time_of_day, time);
        }
        // Leaving a battle asks first. The chord never rolls the aircraft.
        let mut app = Game::new(&["--battle".into()]);
        app.s.set_weather(2);
        app.press(Key::AltLeft);
        app.press(Key::KeyD);
        assert!(!app.demo() && app.message().is_some() && app.input().keys == [0; 3]);
        app.press(Key::KeyD);
        assert!(app.demo() && app.keys.is_empty());
        assert_eq!((app.s.demo, app.s.weather), (DEPARTURE, 0));
        // Keys, buttons and flight controls stay out of the show.
        let tick = app.s.cur().tick;
        for k in [Key::KeyW, Key::KeyD, Key::Tab, Key::Digit2, Key::F1, Key::KeyP, Key::KeyC] {
            app.press(k);
        }
        assert!(app.demo() && app.s.cur().tick == tick && app.s.events.is_empty());
        app.press(Key::Space);
        assert!(app.s.paused);
        app.press(Key::Space);
        for _ in 0..30 {
            advance(&mut app.s, std::time::Duration::from_millis(10), app.input(), true);
        }
        assert!(app.s.cur().tick > tick + 20 && !app.s.paused);
        app.press(Key::KeyR);
        assert!(app.demo() && app.s.cur().tick <= tick);
        app.press(Key::Enter);
        assert!(!app.demo() && app.s.battle.is_some() && app.s.live && !app.gun());
        assert_eq!((app.s.demo, app.opt.camera), (BATTLE, 0));
        assert!(!app.persistent);
        // A plain D right after Option is still the roll control.
        app.press(Key::AltLeft);
        app.release(Key::AltLeft);
        app.press(Key::KeyD);
        assert!(!app.demo() && app.input().keys == [0, 1, 0]);
    }

    #[test]
    fn ground_weapons_and_the_wingman_follow_the_nose() {
        let mut app = Game::new(&["--battle".into()]);
        let sent = |app: &Game| app.s.battle.as_ref().unwrap().input;
        let chord = |app: &mut Game, k: Key| {
            app.press(Key::AltLeft);
            app.press(k);
            app.release(k);
            app.release(Key::AltLeft);
        };
        // Nose down over the bay, so that there is a point below it.
        let b = app.s.battle.as_mut().unwrap();
        let me = b.snap.planes.iter_mut().find(|p| p.id == sky_battle::PLAYER).unwrap();
        me.pose.q *= glam::Quat::from_rotation_x(-0.9);
        chord(&mut app, Key::Digit4);
        assert_eq!(sent(&app).launch, Some(Kind::Bomb));
        assert!(sent(&app).aim.is_none() && app.s.demo == BATTLE);
        chord(&mut app, Key::Digit3);
        assert_eq!(sent(&app).launch, Some(Kind::Ground));
        assert!(sent(&app).aim.is_some_and(|p| p.is_finite()));
        chord(&mut app, Key::Digit5);
        assert!(app.order.is_some());
        app.review_order();
        assert!(app.order.is_some());
        chord(&mut app, Key::Digit6);
        assert!(app.order.is_none() && app.message() == Some("BLUE 2   REJOINING"));
        // Empty racks and a lost wingman are refused with a reason.
        let b = app.s.battle.as_mut().unwrap();
        b.input = Command::default();
        for p in b.snap.planes.iter_mut().take(2) {
            (p.ag, p.bombs) = (0, 0);
        }
        for k in [Key::Digit3, Key::Digit4, Key::Digit5] {
            app.notice = None;
            chord(&mut app, k);
            assert!(sent(&app).launch.is_none() && app.order.is_none());
            assert!(app.message().is_some());
        }
    }
""")
f.write_text(t)
