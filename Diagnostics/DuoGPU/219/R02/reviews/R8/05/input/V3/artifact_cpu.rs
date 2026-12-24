//! CPU handoff model. No filesystem scan, registration or receipt repair.
//! Track bytes accepted by the writer, before a future C03 close_part_artifacts.
use std::io::{self, Write};

#[derive(Debug, Eq, PartialEq)]
struct Generation<'a> {
    run: &'a str,
    seal: &'a str,
    variant: &'a str,
}

struct Ledger<'a, W> {
    owner: &'a Generation<'a>,
    name: &'static str,
    output: W,
    crc: flate2::Crc,
    bytes: u64,
    last: Option<u8>,
    failed: bool,
}

type Entry = (&'static str, u64, u32);

impl<'a, W: Write> Ledger<'a, W> {
    fn new(owner: &'a Generation<'a>, name: &'static str, output: W) -> Self {
        Self {
            owner,
            name,
            output,
            crc: flate2::Crc::new(),
            bytes: 0,
            last: None,
            failed: false,
        }
    }

    fn finish(mut self, current: &Generation) -> io::Result<Entry> {
        if self.failed || self.owner != current || self.last != Some(b'\n') {
            return Err(io::Error::other("failed, stale or incomplete output"));
        }
        self.flush()?;
        Ok((self.name, self.bytes, self.crc.sum()))
    }
}

impl<W: Write> Write for Ledger<'_, W> {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        if self.failed {
            return Err(io::Error::other("prior failure"));
        }
        self.failed = true;
        let n = self.output.write(data)?;
        if n > data.len() || (n == 0 && !data.is_empty()) {
            return Err(io::Error::other("invalid write count"));
        }
        self.bytes = self
            .bytes
            .checked_add(n as u64)
            .ok_or(io::Error::other("overflow"))?;
        self.crc.update(&data[..n]);
        if n != 0 {
            self.last = Some(data[n - 1]);
        }
        self.failed = false;
        Ok(n)
    }

    fn flush(&mut self) -> io::Result<()> {
        if self.failed {
            return Err(io::Error::other("prior failure"));
        }
        self.failed = true;
        self.output.flush()?;
        self.failed = false;
        Ok(())
    }
}

fn inventory(g: &Generation) -> io::Result<Vec<&'static str>> {
    if !(1..=48).contains(&g.run.len())
        || !g
            .run
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-')
        || g.seal.len() != 16
        || !g
            .seal
            .bytes()
            .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
    {
        return Err(io::Error::other("invalid run or seal"));
    }
    let mut files = vec![
        "v3.frames.csv",
        "v3.pages.csv",
        "v3.rows.csv",
        "v3.groups.csv",
        "v3.controls.csv",
    ];
    match g.variant {
        "VO" => (),
        "VM" => files.push("v3.merge.csv"),
        "VB" => files.push("v3.vb.csv"),
        _ => return Err(io::Error::other("unknown proof")),
    }
    files.push("v3.seal");
    Ok(files)
}

// Only the private, synthetic test tree is allowed. This independently checks the
// writer with std::io::copy and a sink. It never adds fields to a recorded run.
#[cfg(not(test))]
fn main() -> io::Result<()> {
    let args: Vec<_> = std::env::args().collect();
    assert_eq!(args.len(), 5);
    let root = std::path::Path::new(&args[1]);
    let tmp = std::env::current_exe()?.parent().unwrap().to_path_buf();
    assert!(root.canonicalize()? == root && root.parent().unwrap().parent() == Some(&tmp));
    assert!(
        root.ends_with("data")
            && root
                .parent()
                .unwrap()
                .file_name()
                .unwrap()
                .to_string_lossy()
                .starts_with("synthetic-i2-")
    );
    let g = Generation {
        run: &args[2],
        seal: &args[3],
        variant: &args[4],
    };
    assert_eq!(
        std::fs::read_to_string(root.join("v3.seal"))?,
        format!("{},690,{}\n", g.variant, g.run)
    );
    let mut result = vec![];
    for name in inventory(&g)? {
        let mut w = Ledger::new(&g, name, io::sink());
        io::copy(&mut std::fs::File::open(root.join(name))?, &mut w)?;
        result.push(w.finish(&g)?);
    }
    for (name, bytes, crc) in result {
        println!("{name},{bytes},{crc:08x}");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    const G: Generation = Generation {
        run: "one",
        seal: "0123456789abcdef",
        variant: "VO",
    };
    struct Short(bool);
    impl Write for Short {
        fn write(&mut self, b: &[u8]) -> io::Result<usize> {
            Ok(b.len().min(2))
        }
        fn flush(&mut self) -> io::Result<()> {
            if self.0 {
                Err(io::Error::other("injected"))
            } else {
                Ok(())
            }
        }
    }
    #[test]
    fn partial_write_and_failed_flush() {
        for fail in [false, true] {
            let mut w = Ledger::new(&G, "v3.frames.csv", Short(fail));
            w.write_all(b"hello\n").unwrap();
            let x = w.finish(&G);
            if fail {
                assert!(x.is_err())
            } else {
                assert_eq!(x.unwrap(), ("v3.frames.csv", 6, 0x363a3020))
            }
        }
    }
    #[test]
    fn generation_and_partial() {
        for other in [
            Generation { run: "other", ..G },
            Generation {
                seal: "aaaaaaaaaaaaaaaa",
                ..G
            },
            Generation { variant: "VM", ..G },
        ] {
            let mut w = Ledger::new(&G, "v3.frames.csv", io::sink());
            w.write_all(b"row\n").unwrap();
            assert!(w.finish(&other).is_err());
        }
        for bytes in [&b""[..], &b"partial"[..]] {
            let mut w = Ledger::new(&G, "v3.frames.csv", io::sink());
            w.write_all(bytes).unwrap();
            assert!(w.finish(&G).is_err());
        }
        assert!(inventory(&Generation { variant: "V", ..G }).is_err());
    }
}
