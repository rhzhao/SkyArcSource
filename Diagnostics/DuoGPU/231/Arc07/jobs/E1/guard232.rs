// Arc07 Build 232. The route uses committed, zero-based formal frames only.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Capture232 {
    Two60,
    Fixed,
}

impl Capture232 {
    fn parse(args: &[String]) -> Result<Option<Self>, ()> {
        // Client::new passes std::env::args(), including the executable.
        let tail = args.get(1..).ok_or(())?;
        let has = |p: &str| tail.iter().any(|s| s.starts_with(p));
        if has("--motion") || has("--ablate") {
            return Err(()); // This package never emits a legacy one-window recording.
        }
        let flag = |k: &str| tail.windows(2).find(|p| p[0] == k).map(|p| p[1].as_str());
        let candidate = flag("--experiment219") == Some("@CANDIDATE@");
        let timing = flag("--duo") == Some("nora") && flag("--experiment219") == Some("F");
        let photos = flag("--duo") == Some("nora-photos");
        if !has("--capture232") && !candidate && !photos && !timing {
            return Ok(None);
        }
        let values = tail.iter().map(String::as_str).collect::<Vec<_>>();
        match values.as_slice() {
            ["--quality", "1", "--duo", "nora-photos", "--run", label,
             "--only-period", period, "--experiment219", arm @ ("F" | "@CANDIDATE@"),
             "--settle-photos225", "--capture232", profile] if Self::label(label, arm) => {
                match (*period, *profile) {
                    ("0", "two60") => Ok(Some(Self::Two60)),
                    ("1", "fixed") => Ok(Some(Self::Fixed)),
                    _ => Err(()),
                }
            }
            ["--quality", "1", "--duo", "nora", "--run", label,
             "--only-period", "0", "--experiment219", arm @ ("F" | "@CANDIDATE@")]
                if Self::label(label, arm) => Ok(None),
            _ => Err(()),
        }
    }

    fn label(s: &str, arm: &str) -> bool {
        s.strip_prefix("ArcF232-").and_then(|s| s.strip_prefix(arm))
            .and_then(|s| s.strip_prefix('-')).is_some_and(|tail| !tail.is_empty())
            && s.len() <= 48
            && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
    }

    fn name(self) -> &'static str {
        match self { Self::Two60 => "two60", Self::Fixed => "fixed" }
    }

    fn motion(self, i: usize) -> bool {
        self == Self::Two60 && matches!(i, 228..=287 | 459..=518)
    }

    fn count(self) -> usize {
        match self { Self::Two60 => 123, Self::Fixed => 5 }
    }

    fn names(self, i: usize) -> Vec<String> {
        let mut out = Vec::new();
        if let Some(k) = nora::PHOTOS.iter().position(|&j| i == j) {
            out.push(format!("Nora-{:02}.png", k + 1));
        }
        if self.motion(i) { out.push(format!("Motion/frame-{i:04}.png")); }
        out
    }
}
