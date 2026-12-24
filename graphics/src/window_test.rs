//! Only used by --soak. Export the real window's integration history. The
//! program never links or reads the Web results. Verify the trace outside it.
use crate::session::Session;
use sky_replay::Run;
use sky_sim::Frame;
use std::{fmt::Write, fs, path::PathBuf, time::Instant};

pub struct WindowTest {
    root: PathBuf,
    raw: Vec<Frame>,
    rows: Vec<(u32, u64, [u64; 5])>,
    prev: Option<Instant>,
}
impl WindowTest {
    pub fn new(root: &str) -> Self {
        let root = PathBuf::from(root);
        fs::create_dir_all(&root).expect("test output");
        Self {
            root,
            raw: Vec::with_capacity(3600),
            rows: Vec::with_capacity(7300),
            prev: None,
        }
    }
    pub fn streaming(&self, stats: &str) {
        println!("{stats}");
        fs::write(self.root.join("live-stream.txt"), format!("{stats}\n")).unwrap();
    }
    pub fn submitted(
        &mut self,
        s: &Session,
        dim: [u32; 2],
        adapter: &str,
        times: [Instant; 4],
    ) -> bool {
        if self.rows.last().is_some_and(|r| r.0 == 3600) {
            return true;
        }
        let now = Instant::now();
        let interval = self.prev.map_or(0, |t| (now - t).as_nanos() as u64);
        let [request, acquired, received, submitted] = times;
        let phases = [
            request - self.prev.unwrap_or(request),
            acquired - request,
            received - acquired,
            submitted - received,
            now - submitted,
        ]
        .map(|t| t.as_nanos() as u64);
        self.prev = Some(now);
        let tick = s.cur().tick;
        let steps = tick as usize - self.raw.len();
        assert!(steps <= s.frames.len());
        self.raw
            .extend(s.frames.range(s.frames.len() - steps..).copied());
        self.rows.push((tick, interval, phases));
        if !s.finished() {
            return false;
        }
        assert_eq!(self.raw.len(), 3600);
        assert_eq!((self.rows[0].0, self.rows[1].0), (1, 1));
        assert_eq!(tick, 3600);
        for (i, f) in self.raw.iter().enumerate() {
            assert_eq!(f.tick as usize, i + 1);
        }
        let trace = Run {
            route: s.route(),
            frames: std::mem::take(&mut self.raw),
            total_ns: 0,
            p95_ns: 0,
            max_ns: 0,
        };
        fs::write(self.root.join("00-skimming.bin"), trace.encode()).unwrap();
        let mut csv = String::from(
            "present,tick,interval_ns,event_ns,drawable_ns,wake_ns,encode_submit_ns,present_ns\n",
        );
        for (i, (tick, ns, [event, drawable, wake, cpu, present])) in self.rows.iter().enumerate() {
            writeln!(
                csv,
                "{},{tick},{ns},{event},{drawable},{wake},{cpu},{present}",
                i + 1
            )
            .unwrap();
        }
        fs::write(self.root.join("present.csv"), csv).unwrap();
        let mut intervals: Vec<_> = self.rows[1..].iter().map(|v| v.1).collect();
        intervals.sort_unstable();
        let n = intervals.len();
        let secs = intervals.iter().sum::<u64>() as f64 / 1e9;
        let ms = |pct: usize| intervals[(pct * n).div_ceil(100) - 1] as f64 / 1e6;
        let result=format!("{adapter} {dim:?} {} presents, 3600 physics steps, {:.3} s between first and last present calls, avg {:.2} FPS, P50 {:.3} ms, P95 {:.3} ms, P99 {:.3} ms, max {:.3} ms\n",n+1,secs,n as f64/secs,ms(50),ms(95),ms(99),ms(100));
        print!("{result}");
        fs::write(self.root.join("present.txt"), result).unwrap();
        true
    }
}
