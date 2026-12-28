//! One immutable launch per diagnostic process. Refuse a bad script before
//! setting up a window, renderer, display driver or cadence writer.
use super::{
    ga3, j_al7, j_leaf, j_leaf_snap, j_still, lab218, live305, pipeline::Programs, t2, trial,
};

pub(super) struct Checked {
    pub(super) trial: Option<trial::Trial>,
    pub(super) live305: Option<live305::Run>,
    pub(super) ga3: Option<ga3::Run>,
    pub(super) leaf_snap: Option<j_leaf_snap::Run>,
}

pub(super) fn jitter(k: &str) -> bool {
    k.starts_with("--j-") || (k.starts_with("--") && k.ends_with("305"))
}

fn value<'a>(args: &'a [String], key: &str) -> Option<&'a str> {
    args.windows(2).find(|p| p[0] == key).map(|p| p[1].as_str())
}

// Only check token ownership here. The corresponding arm chooses its own
// values, periods and legal combinations, including compound city requests.
fn syntax(args: &[String]) -> Result<(), &'static str> {
    let Some((_, tokens)) = args.split_first() else {
        return Err("argv");
    };
    let script = tokens.iter().any(|s| {
        let key = s.split('=').next().unwrap_or("");
        jitter(key) || matches!(key, "--duo" | "--run" | "--only-period" | "--experiment218")
    });
    if !script {
        return Ok(());
    }
    let has = |key: &str| tokens.iter().any(|s| s == key);
    let live = has("--j-live");
    let duo = has("--duo");
    if live == duo || live != has("--fly") {
        return Err("script route");
    }
    let city = tokens.iter().any(|k| Programs::city_selected(k).is_some());
    let lab = tokens.iter().any(|k| jitter(k));
    if lab && (!t2::configured() || t2::mode() != t2::Mode::T2) {
        return Err("standard T2");
    }
    if lab && has("--experiment218") {
        return Err("mixed experiment218");
    }
    let mut it = tokens.iter().map(String::as_str).peekable();
    while let Some(k) = it.next() {
        if !k.starts_with("--") || tokens.iter().filter(|s| s.as_str() == k).count() != 1 {
            return Err("stray or repeated argument");
        }
        let ok = match k {
            "--quality" => it.next() == Some("1"),
            "--only-period" => matches!(it.next(), Some("0" | "1" | "2" | "3")),
            "--scene-display-link" => true,
            "--duo" => it.next().is_some_and(|s| !s.starts_with('-')),
            "--run" => {
                duo && it.next().is_some_and(|s| {
                    !s.is_empty()
                        && !s.starts_with('-')
                        && s.len() <= 48
                        && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
                })
            }
            "--experiment218" => duo && matches!(it.next(), Some("A" | "SEA" | "C")),
            "--only-shot" => {
                duo && !lab
                    && it
                        .next()
                        .and_then(|s| s.parse::<usize>().ok())
                        .is_some_and(|n| (1..=4 * super::route::LEGS.len()).contains(&n))
            }
            "--photo-weather" => duo && !lab && matches!(it.next(), Some("0" | "1" | "2")),
            "--mist-test" => duo && !lab && matches!(it.next(), Some("clear" | "direct")),
            "--full-mirror" => duo && !lab,
            "--fly" | "--j-stick" | "--j-track" | "--j-agl" | "--j-stages" => live,
            "--j-stages-sim" => live && has("--j-stages") && !city,
            "--j-no-trace" => !has("--j-stages"),
            "--j-aq" | "--j-aq-wall" => cfg!(target_os = "ios") && live,
            "--j-slot" => cfg!(target_os = "ios") && live && it.next().is_some(),
            "--j-live" | "--j-clock" => live && it.next().is_some_and(|s| !s.starts_with('-')),
            "--j-leaf" | "--j-still" => it.next().is_some_and(|s| !s.starts_with('-')),
            "--j-leaf-snap" => {
                it.next_if(|s| !s.starts_with('-'));
                true
            }
            "--j-ga3" => true,
            _ => Programs::city_selected(k).is_some(),
        };
        if !ok {
            return Err("unknown, incompatible or malformed argument");
        }
    }
    #[cfg(target_os = "ios")]
    if (has("--j-aq") || has("--j-aq-wall")) && super::aq::policy(args)?.is_none() {
        return Err("AQ route");
    }
    Ok(())
}

impl Checked {
    pub(super) fn prepare(args: &[String]) -> Result<Self, &'static str> {
        syntax(args)?;
        let has = |key: &str| args.iter().any(|v| v == key);
        let live305 = live305::Run::new(args);
        let live = live305.is_some();
        if live != has("--j-live") {
            return Err("j-live");
        }
        #[cfg(target_os = "ios")]
        if has("--j-slot")
            && !live305
                .as_ref()
                .is_some_and(|r| r.slot != super::slot305::Arm::Off)
        {
            return Err("j-slot");
        }

        // Defer Trial::new (creates the output directory) until every requested
        // arm has accepted. Confirm the actual Nora timing and label below.
        let nora = value(args, "--duo") == Some("nora");
        let label = live305
            .as_ref()
            .map(|r| r.label.as_str())
            .or_else(|| nora.then(|| value(args, "--run").unwrap_or("nora")));
        j_still::init(args, live, nora, has("--j-still") && label.is_some());
        j_leaf::init(args, live, nora, has("--j-leaf") && label.is_some());
        Programs::select_day_city(args, live || nora);
        if has("--j-still") != j_still::enabled() {
            return Err("j-still");
        }
        if has("--j-leaf") != j_leaf::enabled() {
            return Err("j-leaf");
        }
        if args
            .iter()
            .any(|s| Programs::city_selected(s) == Some(false))
        {
            return Err("city arm");
        }
        let ga3 = ga3::Run::new(args, live, nora, has("--j-ga3") && t2::configured());
        if has("--j-ga3") != ga3.is_some() {
            return Err("j-ga3");
        }
        let leaf_snap = j_leaf_snap::Run::new(args, label, live, nora);
        if has("--j-leaf-snap") != leaf_snap.is_some() {
            return Err("j-leaf-snap");
        }

        let trial = trial::Trial::new(args);
        if has("--duo") != trial.is_some()
            || (nora
                && !trial
                    .as_ref()
                    .is_some_and(|t| t.live_timing() && t.sample_label() == label))
            || (has("--j-no-trace")
                && !live
                && trial
                    .as_ref()
                    .and_then(trial::Trial::sample_label)
                    .is_none())
        {
            return Err("trial route or label");
        }
        j_al7::init(
            args,
            live,
            trial.as_ref().is_some_and(trial::Trial::live_timing),
            label.is_some() && t2::configured() && t2::mode() == t2::Mode::T2,
            Programs::townleaf_requested(),
            j_still::enabled(),
        );
        if j_al7::route(args) != j_al7::arm() {
            return Err("AL7 route or arm");
        }
        lab218::init(args, trial.is_some());
        Ok(Self {
            trial,
            live305,
            ga3,
            leaf_snap,
        })
    }
}
