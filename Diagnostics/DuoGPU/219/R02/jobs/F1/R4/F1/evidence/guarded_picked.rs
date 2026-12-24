    fn picked<T>(request: &Request,
        lib: super::lab218::Lib,
        a: &'static str,
        mut build: impl FnMut(lab::Pick) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = checked_pick(lib, a, request)?;
        let (t, used) = match build(p) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                (build(lab::fallback(lib, a))?, lab::fallback(lib, a))
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = checked_pick(lib, a, request)?;
            let id = lib_id(lib);
            if lab::lib_origin(id) != f.origin || lab::lib_sha(id) != f.sha
                || lab::lib_note(id) != f.note || (used.note == "compile" && f.origin != "A") {
                return Err("incompatible refreeze; restart A".into());
            }
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        let frozen = checked_pick(lib, a, request)?;
        if (used.origin, used.sha, used.src, used.note) !=
           (frozen.origin, frozen.sha, frozen.src, frozen.note) {
            return Err("incompatible winner; restart A".into());
        }
        Ok(t)
    }

