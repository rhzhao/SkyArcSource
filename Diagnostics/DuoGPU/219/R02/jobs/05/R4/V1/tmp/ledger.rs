    // No row number is assigned here. observe() can return without registering
    // a callback, and asynchronous photo frames can still fail after commit.
    pub(crate) fn commit(self) -> bool {
        let valid = self.frame.valid(&self.counts) && self.mode != Mode::Cull;
        let state = LOG.get_or_init(|| Mutex::new(open_log().map_err(|e| e.to_string())));
        let Ok(mut lock) = state.lock() else { return false; };
        let result = match &mut *lock {
            Ok(None) => return valid,
            Ok(Some(log)) if valid => log.stage(self),
            Ok(Some(_)) => Err("invalid frame"),
            Err(e) => { eprintln!("V1 receipt unavailable {e}"); return false; }
        };
        if let Err(e) = result {
            eprintln!("V1 staging rejected {e}");
            *lock = Err(e.into());
            return false;
        }
        true
    }
    fn arm(&self) -> &'static str {
        match self.mode {
            Mode::Split => "VS",
            Mode::Observe => "VO",
            Mode::Cull => "V",
        }
    }
    fn write_row(&self, serial: usize, out: &mut impl std::io::Write) -> std::io::Result<()> {
        let f = &self.frame;
        let c = self.counts;
        writeln!(out,
            "{serial},{},{},{},{},{},{},{},{},{},{:016x},{:016x},{:016x},{:016x},1",
            self.arm(), f.pages, f.compact, f.parents, f.draws, c.batches, c.rejected,
            c.selected, c.triangles, f.identity, f.parent_hash, f.original, f.merged)
    }
}

use std::{io, path::PathBuf, sync::{Mutex, OnceLock}};
const FRAMES: usize = 690;
const HEADER: &str = "serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid";
static LOG: OnceLock<Mutex<Result<Option<Log>, String>>> = OnceLock::new();
struct Log {
    dir: PathBuf,
    mode: String,
    staged: Vec<Receipt>,
}
impl Log {
    fn stage(&mut self, row: Receipt) -> Result<(), &'static str> {
        if self.staged.len() >= FRAMES { return Err("extra submission"); }
        if let Some(first) = self.staged.first() {
            if first.mode != row.mode || first.frame.identity != row.frame.identity {
                return Err("arm or upload changed");
            }
        }
        self.staged.push(row);
        Ok(())
    }

    // The three CSVs are unquoted, fixed-schema outputs of 221c Trial::flush.
    // CRC and final marker bind them to the same submission snapshot.
    fn read(&self, name: &str) -> io::Result<Vec<u8>> {
        let path = self.dir.join(name);
        let meta = path.symlink_metadata()?;
        if !meta.is_file() || meta.len() > 4 * 1024 * 1024 {
            return Err(io::Error::other("V1 bad evidence file"));
        }
        std::fs::read(path)
    }
    fn csv(&self, meta: &serde_json::Value, name: &str, header: &str) -> io::Result<String> {
        let bytes = self.read(name)?;
        let mut crc = flate2::Crc::new();
        crc.update(&bytes);
        if meta["files_crc32"][name] != format!("{:08x}",crc.sum()) {
            return Err(io::Error::other(format!("V1 CRC {name}")));
        }
        let text = String::from_utf8(bytes).map_err(io::Error::other)?;
        let mut lines = text.lines();
        if lines.next() != Some(header) || lines.count() != FRAMES || !text.ends_with('\n') {
            return Err(io::Error::other(format!("V1 incomplete {name}")));
        }
        Ok(text)
    }
    fn joined(&self) -> io::Result<()> {
        if self.staged.len() != FRAMES || self.dir.is_symlink()
            || self.dir.parent().is_none_or(|p| p.is_symlink()) {
            return Err(io::Error::other("V1 incomplete trial"));
        }
        let meta: serde_json::Value = serde_json::from_slice(&self.read("nora219.json")?)
            .map_err(io::Error::other)?;
        let arm = self.staged[0].arm();
        if meta["run"].as_str() != self.dir.file_name().and_then(|v|v.to_str())
            || meta["mode"] != self.mode || meta["rows"] != FRAMES
            || meta["interrupted"] != false || meta["lab"]["actual"] != arm
            || meta["lab"]["requested"] != arm {
            return Err(io::Error::other("V1 I2 identity or interruption"));
        }
        let route = self.csv(&meta,"route218.csv","@ROUTE@")?;
        let flight = self.csv(&meta,"flight.csv","@FLIGHT@")?;
        let nora = self.csv(&meta,"nora.csv","@NORA@")?;
        let rows = route.lines().skip(1).zip(flight.lines().skip(1)).zip(nora.lines().skip(1));
        let (mut submit, mut start, mut present) = (0.0,0.0,0.0);
        for (i, ((route, flight), nora)) in rows.enumerate() {
            let bad = || io::Error::other(format!("V1 I2 mismatch at {}", i+1));
            let r: Vec<_> = route.split(',').collect();
            let f: Vec<_> = flight.split(',').collect();
            let n: Vec<_> = nora.split(',').collect();
            let c = self.staged[i].counts;
            if r.len()!=16 || f.len()!=37 || n.len()!=22
                || r[0] != (i+1).to_string() || n[0] != r[0]
                || r[1] != arm || r[11] != arm || r[12] != arm || r[15] != "A"
                || r[7] != c.batches.to_string() || r[8] != c.rejected.to_string()
                || r[9] != c.selected.to_string() || r[10] != c.triangles.to_string()
                || n[1]!=f[0] || n[2]!=f[4] || n[3]!=r[3] || n[4]!=r[4] || n[5]!=r[5]
                || f[32]!="4" || f[33]!="0" || n[20]!="1" {
                return Err(bad());
            }
            let number = |s: &str| s.parse::<f64>().ok().filter(|x|x.is_finite()).ok_or_else(bad);
            let (sent,a,b,p) = (number(n[14])?,number(f[30])?,number(f[31])?,number(f[29])?);
            // Fixed capture is not a display benchmark. An explicit zero is
            // a delivered callback with no displayed frame. -1 means absent.
            if !(sent>submit && a>=sent && a>start && b>a && p>=0.)
                || n[21] != if p>0. {"1"} else {"0"}
                || p>0. && (p<b || p<=present) {
                return Err(bad());
            }
            (submit,start)=(sent,a);
            if p>0. { present=p; }
        }
        Ok(())
    }
    fn publish(self) -> io::Result<()> {
        use std::io::Write;
        self.joined()?;
        let tmp = self.dir.join("v1.frames.csv.part");
        let dst = self.dir.join("v1.frames.csv");
        let mut out = io::BufWriter::new(std::fs::File::create_new(&tmp)?);
        writeln!(out,"{HEADER}")?;
        for (i,row) in self.staged.iter().enumerate() { row.write_row(i+1,&mut out)?; }
        out.flush()?;
        out.get_ref().sync_all()?;
        drop(out);
        // Unique Trial directory. Never replace a previous or foreign receipt.
        std::fs::hard_link(&tmp,&dst)?;
        let _ = std::fs::remove_file(tmp);
        Ok(())
    }
}

// Called exactly once by the trial owner after finished() flushes I2 and
// before V3 can publish its seal. No submission or wait is added to a frame.
pub(crate) fn finish() -> bool {
    let Some(state) = LOG.get() else {
        let args: Vec<_> = std::env::args().collect();
        return !(args.windows(2).any(|a| a[0]=="--duo" && matches!(a[1].as_str(),"nora-photos"|"nora-stages"))
            && args.windows(2).any(|a| a[0]=="--experiment219" && matches!(a[1].as_str(),"VS"|"VO")));
    };
    let Ok(mut lock) = state.lock() else { return false; };
    match std::mem::replace(&mut *lock, Err("V1 closed".into())) {
        Ok(Some(log)) => log.publish().map_err(|e|eprintln!("V1 invalid receipt {e}")).is_ok(),
        Ok(None) => true,
        Err(e) => { eprintln!("V1 invalid receipt {e}"); false }
    }
}

