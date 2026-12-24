struct Run232 {
    mode: Capture232,
    pending: Option<Box<Bindings232>>,
    rows: usize,
    bytes: u64,
    out: Option<io::BufWriter<fs::File>>,
    handles: Option<Vec<[usize; 2]>>,
}

impl Run232 {
    fn new(mode: Capture232) -> Self {
        Self { mode, pending: None, handles: None, rows: 0, bytes: 0, out: None }
    }

    // One synchronous readback, one encoded PNG and one observation at a time.
    // A terminated flight leaves only a partial file and no successful marker.
    fn append(&mut self, path: &std::path::Path, row: serde_json::Value) -> io::Result<()> {
        let mut line = serde_json::to_vec(&row).map_err(io::Error::other)?;
        line.push(b'\n');
        let total = self.bytes.saturating_add(line.len() as u64);
        if self.rows >= self.mode.count() || total > 128 * 1024 * 1024 {
            return Err(io::Error::other("capture232 record limit"));
        }
        if self.out.is_none() {
            let file = fs::File::create_new(path.join("capture232.jsonl"))?;
            self.out = Some(io::BufWriter::new(file));
        }
        let out = self.out.as_mut().ok_or_else(|| io::Error::other("capture232 no writer"))?;
        out.write_all(&line)?;
        out.flush()?;
        self.rows += 1;
        self.bytes = total;
        Ok(())
    }

    fn abandon(&mut self) {
        self.pending = None;
    }

    fn finish(&self, path: &std::path::Path, interrupted: bool) -> io::Result<()> {
        if !interrupted && (self.rows != self.mode.count() || self.pending.is_some() ||
            self.out.is_none() || fs::metadata(path.join("capture232.jsonl"))?.len() != self.bytes) {
            return Err(io::Error::other("capture232 record count or size"));
        }
        Ok(())
    }
}

