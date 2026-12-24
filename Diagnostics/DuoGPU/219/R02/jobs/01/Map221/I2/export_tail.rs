        OPEN.store(false, Release);
        // Close reservations with the same atomic used by event(). A concurrent
        // fetch_add is either in 'count' or sees an index outside the slot array.
        // Never wait for the render thread or for a GPU callback here.
        let count = r.next.fetch_or(1usize << (usize::BITS - 1), AcqRel);
        finish_export(r, index, count, stop);
    }

    // Only reached on the existing diagnostic worker after capture has closed.
    // Produce one encoding for both transports. Keep original slot numbers even
    // on incomplete reservations. The end record must never certify a gap.
    fn finish_export(r: &Recorder, scanned: usize, count: usize, stop: &str) {
        let mut body = Vec::new();
        let mut complete = true;
        let mut lines = 0usize;
        let mut build = 0;
        for (i, slot) in r.slots.iter().take(count).enumerate() {
            let Some((s, e)) = slot.get() else {
                complete = false;
                continue;
            };
            let Ok(mut v) = serde_json::to_value(e) else {
                complete = false;
                continue;
            };
            match e {
                Event::Renderer { build: n, .. } if i == 0 => build = *n,
                Event::Ready => {
                    v["lab"] =
                        serde_json::from_str::<Value>(&lab218::meta_json()).unwrap_or_default()
                }
                Event::Load => {
                    v["detail"] =
                        serde_json::from_str::<Value>(&lab218::load_json()).unwrap_or_default()
                }
                _ => {}
            }
            v["s"] = (*s).into();
            v["seq"] = i.into();
            v["run"] = r.run.as_str().into();
            body.extend_from_slice(v.to_string().as_bytes());
            body.push(b'\n');
            lines += 1;
        }
        let stop = if count > LIMIT {
            "overflow"
        } else if !complete || scanned != count || build == 0 {
            "invalid"
        } else {
            stop
        };
        let end = json!({"s":now(),"event":"end","run":r.run,"seq":count.min(LIMIT),
                         "reserved":count,"stop":stop});
        body.extend_from_slice(end.to_string().as_bytes());
        body.push(b'\n');
        let mut crc = flate2::Crc::new();
        crc.update(&body);
        let commit = json!({
            "schema":1,"run":r.run,"build":build,
            "entry":if r.flight { "flight" } else { "cold" },
            "bytes":body.len(),"lines":lines+1,"crc32":format!("{:08x}",crc.sum()),
            "stop":stop,"reserved":count
        });
        if let Err(e) = publish_files(&r.run, &body, commit.to_string().as_bytes()) {
            eprintln!("DuoMapFile219 error run={} kind={:?}", r.run, e.kind());
        }
        // The old reader may terminate the process on 'end' or 'invalid'.
        // Publish the private file pair before the first console event.
        if let Ok(text) = std::str::from_utf8(&body) {
            for line in text.lines() {
                eprintln!("DuoMap219 {line}");
            }
        }
    }

    fn publish_files(run: &str, body: &[u8], marker: &[u8]) -> std::io::Result<()> {
        use std::fs;
        use std::io::{Error, ErrorKind, Write};
        use std::path::PathBuf;
        // init() admits only map-[A-Za-z0-9-]{1,44}. No user path or fallback.
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .filter(|p| p.is_absolute())
            .ok_or_else(|| Error::from(ErrorKind::NotFound))?;
        let docs = home.join("Documents");
        if !fs::symlink_metadata(&docs)?.is_dir() {
            return Err(ErrorKind::InvalidInput.into());
        }
        let parent = docs.join("SkyTrials");
        match fs::create_dir(&parent) {
            Ok(()) => {}
            Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e),
        }
        if !fs::symlink_metadata(&parent)?.is_dir() {
            return Err(ErrorKind::InvalidInput.into());
        }
        let dir = parent.join(run);
        fs::create_dir(&dir)?;
        let write = |name: &str, data: &[u8]| -> std::io::Result<()> {
            let tmp = dir.join(format!("{name}.part"));
            let mut file = fs::OpenOptions::new().create_new(true).write(true).open(&tmp)?;
            file.write_all(data)?;
            file.sync_all()?;
            drop(file);
            fs::rename(tmp, dir.join(name))
        };
        write("map219.jsonl", body)?;
        write("map219.commit.json", marker)
    }
