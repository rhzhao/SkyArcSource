#![forbid(unsafe_code)]
use sky_replay::Scenario;
use std::{env, error::Error, fs, path::PathBuf};
fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    if args.len() > 2 || args.first().is_some_and(|s| s == "--help" || s == "-h") {
        println!("sky-replay 0.8.0 [input-directory=fixtures/inputs] [output-directory=out]");
        if args.len() > 2 {
            std::process::exit(2)
        }
        return Ok(());
    }
    let input = args
        .first()
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("fixtures/inputs"));
    let out = args
        .get(1)
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("out"));
    let mut files = Vec::new();
    for entry in fs::read_dir(input)? {
        let path = entry?.path();
        if path.extension().is_some_and(|s| s == "csv") {
            files.push(path);
        }
    }
    if files.is_empty() {
        return Err("no input files".into());
    }
    files.sort();
    fs::create_dir_all(&out)?;
    let mut timing = String::from("name,steps,total_ns,mean_ns,p95_ns,max_ns\n");
    for path in files {
        let id = path
            .file_stem()
            .and_then(|s| s.to_str())
            .ok_or("invalid input filename")?;
        if !id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_'))
        {
            return Err("invalid scenario name".into());
        }
        let s = Scenario::parse(&fs::read_to_string(&path)?).map_err(|e| format!("{id}: {e}"))?;
        let run = s.simulate().map_err(|e| format!("{id}: {e}"))?;
        fs::write(out.join(format!("{id}.bin")), run.encode())?;
        let n = run.frames.len();
        let mean = run.total_ns as f64 / n as f64;
        timing.push_str(&format!(
            "{id},{n},{},{mean:.1},{},{}\n",
            run.total_ns, run.p95_ns, run.max_ns
        ));
        println!(
            "{id:<14} {n:>4} steps  p95 {:6.2} us  {:?}",
            run.p95_ns as f64 / 1000.,
            run.frames.last().unwrap().end
        );
    }
    fs::write(out.join("timing.csv"), timing)?;
    Ok(())
}
