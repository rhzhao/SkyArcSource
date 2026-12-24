    fn picked<T>(
        lib: super::lab218::Lib,
        a: &'static str,
        mut build: impl FnMut(&str) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = ordinary(lib, a)?;
        let (t, used) = match build(p.src) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                let fallback = checked_fallback(lib, a)?;
                (build(fallback.src)?, fallback)
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = ordinary(lib, a)?;
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f.src);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        let winner = ordinary(lib, a)?;
        if (used.origin, used.sha, used.src, used.note) !=
           (winner.origin, winner.sha, winner.src, winner.note) {
            return Err("unexpected frozen ordinary owner".into());
        }
        Ok(t)
    }

