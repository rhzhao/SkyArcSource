//! No Metal or UIKit dependencies. Shared by the iOS worker and CPU-only tests.
pub const N: usize = 1 << 18;
pub const ITERS: u32 = 256;

#[derive(Debug, PartialEq, Eq, Copy, Clone)]
pub enum Mode {
    Menu,
    Quick,
    Full,
    Cancel,
    Fail,
}
impl Mode {
    pub fn name(self) -> &'static str {
        match self {
            Self::Menu => "menu",
            Self::Quick => "quick",
            Self::Full => "full",
            Self::Cancel => "cancel",
            Self::Fail => "fail",
        }
    }
}

#[derive(Debug, Clone)]
pub struct Request {
    pub run: String,
    pub mode: Mode,
    pub automatic: bool,
    pub dvfs_guard: bool,
    pub lean_host: bool,
    pub recovery: Option<Vec<String>>,
}

pub fn unique() -> String {
    let id = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    format!("meter-{id}")
}

fn option<'a>(args: &'a [String], key: &str) -> Result<Option<&'a str>, String> {
    let mut iter = args.iter().enumerate().filter(|(_, a)| a.as_str() == key);
    let Some((i, _)) = iter.next() else {
        return Ok(None);
    };
    if iter.next().is_some() {
        return Err(format!("duplicate {key}"));
    }
    args.get(i + 1)
        .map(String::as_str)
        .filter(|s| !s.starts_with("--"))
        .map(Some)
        .ok_or_else(|| format!("missing {key}"))
}

pub fn parse(args: &[String]) -> Result<Request, String> {
    if option(args, "--duo")? != Some("meter") {
        return Err("not meter".into());
    }
    // Don't let a stray fly, map or screenshot flag start a competing session.
    for flag in args.iter().filter(|s| s.starts_with("--")) {
        if !matches!(
            flag.as_str(),
            "--duo"
                | "--run"
                | "--meter"
                | "--meter-recover"
                | "--meter-dvfs-guard"
                | "--meter-lean-host"
                | "--quality"
                | "--only-period"
                | "--experiment219"
                | "--rt-off"
        ) {
            return Err(format!("conflicting option {flag}"));
        }
    }
    let mode = match option(args, "--meter")?.unwrap_or("quick") {
        "menu" => Mode::Menu,
        "quick" => Mode::Quick,
        "full" => Mode::Full,
        "cancel" => Mode::Cancel,
        "fail" => Mode::Fail,
        _ => return Err("invalid --meter".into()),
    };
    let run = option(args, "--run")?
        .map(str::to_owned)
        .unwrap_or_else(unique);
    if run.is_empty()
        || run.len() > 48
        || !run.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
    {
        return Err("invalid --run".into());
    }
    // C03 freezes an explicit selector outside of Trial as "untrialled".
    // Default A is the only clean input for same-process Nora recovery.
    if option(args, "--experiment219")?.is_some() {
        return Err("omit --experiment219 for meter (implicit A)".into());
    }
    let q = option(args, "--quality")?.unwrap_or("1");
    let period = option(args, "--only-period")?.unwrap_or("1");
    if !matches!(q, "0" | "1" | "2") || !matches!(period, "0" | "1") {
        return Err("invalid quality or period".into());
    }
    let recovery = match option(args, "--meter-recover")? {
        None => None,
        Some("nora")
            if mode != Mode::Menu && run.len() <= 43 && !args.iter().any(|s| s == "--rt-off") =>
        {
            if q == "0" {
                return Err("invalid Nora settings".into());
            }
            let label = format!("{run}-nora");
            Some(
                [
                    "SkyArc",
                    "--duo",
                    "nora",
                    "--run",
                    &label,
                    "--only-period",
                    period,
                    "--quality",
                    q,
                    "--experiment219",
                    "A",
                ]
                .into_iter()
                .map(str::to_owned)
                .collect(),
            )
        }
        _ => return Err("recovery requires nora, RT and run length <=43".into()),
    };
    let dvfs_guard = match option(args, "--meter-dvfs-guard")?.unwrap_or("off") {
        "off" => false,
        "on" if matches!(mode, Mode::Quick | Mode::Full) && recovery.is_none() => true,
        _ => return Err("guard requires independent quick or full".into()),
    };
    let lean_host = match option(args, "--meter-lean-host")?.unwrap_or("off") {
        "off" => false,
        "on" if matches!(mode, Mode::Quick | Mode::Full) && !dvfs_guard && recovery.is_none() => {
            true
        }
        _ => return Err("lean host requires standalone quick/full without guard".into()),
    };
    Ok(Request {
        lean_host,
        dvfs_guard,
        run,
        mode,
        automatic: true,
        recovery,
    })
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Query {
    Any,
    Closest,
    Narrow,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Empty,
    Nop,
    Writes,
    Alu,
    Contiguous,
    Scattered,
    Texlin,
    Texrand,
    Trace(bool, Query),
    Layers(bool),
}
#[derive(Debug, Clone, Copy)]
pub struct Job {
    pub label: &'static str,
    pub kernel: &'static str,
    pub kind: Kind,
    pub n: usize,
}
impl Job {
    pub fn words(self) -> usize {
        match self.kind {
            Kind::Empty | Kind::Nop => 0,
            Kind::Layers(_) => 2 * self.n,
            _ => self.n,
        }
    }
    pub fn loops(self) -> u32 {
        if self.kind == Kind::Alu {
            ITERS
        } else {
            1
        }
    }
    pub fn measured(self) -> bool {
        !matches!(self.kind, Kind::Layers(_))
    }
    pub fn repeats(self, mode: Mode) -> usize {
        if !self.measured() {
            2
        } else if self.label == "repeatWrites" {
            16
        } else if mode == Mode::Full {
            8
        } else {
            4
        }
    }
    pub fn stable(self) -> bool {
        !matches!(
            self.kind,
            Kind::Trace(_, Query::Any | Query::Closest) | Kind::Layers(_)
        )
    }
}
pub const REFERENCE: Job = Job {
    label: "writes",
    kernel: "writes",
    kind: Kind::Writes,
    n: N,
};

pub fn plan(full: bool, rt: bool) -> Vec<Job> {
    use Kind::*;
    use Query::*;
    let mut tests = vec![];
    let mut append = |label, kernel, kind, n| {
        tests.push(Job {
            label,
            kernel,
            kind,
            n,
        })
    };
    append("empty", "", Empty, 0);
    append("nop1", "nop", Nop, 1);
    append("nop", "nop", Nop, N);
    append("writes", "writes", Writes, N);
    append("alu", "alu", Alu, N);
    for n in [1 << 16, N, 1 << 22] {
        if n != N && !full {
            continue;
        }
        for (name, kind) in [
            ("contiguous", Contiguous),
            ("scattered", Scattered),
            ("texlin", Texlin),
            ("texrand", Texrand),
        ] {
            append(name, name, kind, n);
        }
    }
    if rt {
        for (name, spread, q) in [
            ("anyCoherent", false, Any),
            ("closestCoherent", false, Closest),
            ("narrowCoherent", false, Narrow),
            ("anySpread", true, Any),
            ("closestSpread", true, Closest),
            ("narrowSpread", true, Narrow),
        ] {
            if !spread || full {
                append(name, name, Trace(spread, q), N)
            }
        }
        if full {
            append("checkTraceCoherent", "checkTrace", Layers(false), N);
            append("checkTraceSpread", "checkTrace", Layers(true), N);
        }
    }
    if full {
        append("repeatWrites", "writes", Writes, N)
    }
    tests
}

pub fn stats(times: &[f64]) -> (Option<f64>, Option<f64>) {
    if times.is_empty() {
        return (None, None);
    }
    let mut sorted = times.to_vec();
    sorted.sort_by(f64::total_cmp);
    let n = sorted.len();
    (
        Some((sorted[(n - 1) / 2] + sorted[n / 2]) * 0.5),
        Some(sorted[(n * 95).div_ceil(100) - 1]),
    )
}
pub fn drift(before: &[f64], after: &[f64]) -> bool {
    match (stats(before).0, stats(after).0) {
        (Some(a), Some(b)) => (a - b).abs() > 0.05f64.max(0.20 * a),
        _ => false,
    }
}

// This is a receipt timeout, never a timeout on the GPU itself. A process
// suspension may consume the first window while the handler is still queued.
// Retry once on that boundary only. Disconnection can never deliver a receipt.
pub fn receive_completion<T>(
    mut receive: impl FnMut(std::time::Duration) -> Result<T, std::sync::mpsc::RecvTimeoutError>,
    backgrounded: impl FnOnce() -> bool,
) -> (Result<T, std::sync::mpsc::RecvTimeoutError>, bool) {
    use std::{sync::mpsc::RecvTimeoutError::Timeout, time::Duration};
    match receive(Duration::from_millis(250)) {
        Err(Timeout) if backgrounded() => (receive(Duration::from_millis(750)), true),
        receipt => (receipt, false),
    }
}

// MTLCommandBuffer.h: NotPermitted = 7. Internal = 1 is a real fault,
// even during backgrounding. Never relabel device loss or an unrelated error.
pub fn background_abort(backgrounded: bool, code: isize) -> bool {
    backgrounded && code == 7
}

pub const MAX_SETTLE: usize = 4;
pub const IDLE_MS: f64 = 5.0;
pub fn settled(previous: f64, current: f64) -> bool {
    previous > 0. && current > 0. && (current - previous).abs() < 0.1 * previous
}

// Descriptive signatures only. There is no observation of clock frequency.
pub fn drift_class(
    thermal: bool,
    skipped: bool,
    changed: bool,
    before: Option<f64>,
    after: Option<f64>,
    gap: Option<f64>,
    times: &[f64],
) -> &'static str {
    if thermal {
        return "thermal_tier";
    }
    if skipped {
        return "incomplete";
    }
    if !changed {
        return "none";
    }
    let (Some(a), Some(b)) = (before, after) else {
        return "incomplete";
    };
    if a.min(b) > 0. && a.max(b) / a.min(b) >= 1.8 && gap.is_some_and(|g| g > IDLE_MS) {
        return "dvfs_idle_step";
    }
    // Require a monotone trend as well as a matching median pairwise slope.
    // For complete measured blocks the sample ordinals are contiguous.
    if times.len() >= 3 && times.windows(2).all(|w| (w[1] - w[0]) * (b - a) >= 0.) {
        let mut slopes = Vec::new();
        for i in 0..times.len() {
            for j in i + 1..times.len() {
                slopes.push((times[j] - times[i]) / (j - i) as f64);
            }
        }
        if stats(&slopes).0.is_some_and(|s| s * (b - a) > 0.) {
            return "subtier_power_ramp";
        }
    }
    "unclassified"
}
