
mod lab218 {pub(super) fn meta_json()->String {"{}".into()}}
mod replay {
    use std::{fs,io::{self,Write}};
    mod nora {pub const PHOTOS:[usize;5]=[150,264,429,504,549];}
    fn memory219()->(u64,u64){(1,2)}
    mod sha232 {include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/v7/sha232.rs");}
    struct Probe219{meta:serde_json::Value,submissions:Vec<u32>}
    impl Probe219{
        fn handoff(&self,_:&std::path::Path)->Option<serde_json::Value>{None}
    fn save(&self, path: &std::path::Path, interrupted: bool) -> io::Result<()> {
        let mut meta = self.meta.clone();
        meta["lab"] =
            serde_json::from_str(&super::lab218::meta_json()).map_err(io::Error::other)?;
        meta["interrupted"] = interrupted.into();
        if meta["recovery"] == true {
            meta["meter_handoff"] = self.handoff(path).unwrap_or_default();
        }
        meta["rows"] = self.submissions.len().into();
        let (current, peak) = memory219();
        meta["end_footprint_bytes"] = current.into();
        meta["process_peak_bytes"] = peak.into();
        // After flight and all BufWriters have flushed. Bind each ordered
        // output to this run before writing the final metadata marker.
        let mut files: Vec<String> = vec![
            "flight.csv".into(),
            "nora.csv".into(),
            "route218.csv".into(),
        ];
        if meta["mode"] == "nora-stages" {
            files.push("stages.csv".into());
        }
        if meta["mode"] == "nora-photos" {
            files.extend((1..=nora::PHOTOS.len()).map(|i| format!("Nora-{i:02}.png")));
        }
        let recording = meta.get("capture232").is_some();
        if recording {
            files.push("capture232.jsonl".into());
            if meta["capture232"] == "two60" {
                for i in (228..=287).chain(459..=518) {
                    files.push(format!("Motion/frame-{i:04}.png"));
                }
            }
        }
        let mut hashes = serde_json::Map::new();
        let mut sums = serde_json::Map::new();
        for name in files {
            let mut crc = flate2::Crc::new();
            if recording {
                let file = match fs::File::open(path.join(&name)) {
                    Ok(file) => file,
                    Err(e) if interrupted && e.kind() == io::ErrorKind::NotFound => continue,
                    Err(e) => return Err(e),
                };
                let digest = sha232::digest_reader(file, |part| crc.update(part))?;
                hashes.insert(name.clone(), digest.into());
                sums.insert(name, format!("{:08x}", crc.sum()).into());
                continue;
            }
            match fs::read(path.join(&name)) {
                Ok(bytes) => crc.update(&bytes),
                Err(e) if interrupted && e.kind() == io::ErrorKind::NotFound => continue,
                Err(e) => return Err(e),
            }
            sums.insert(name, format!("{:08x}", crc.sum()).into());
        }
        meta["files_crc32"] = sums.into();
        if recording { meta["files_sha256"] = hashes.into(); }
        let bytes = serde_json::to_vec_pretty(&meta).map_err(io::Error::other)?;
        let tmp = path.join("nora219.json.part");
        fs::File::create_new(&tmp)?.write_all(&bytes)?;
        fs::rename(tmp, path.join("nora219.json"))?;
        if recording {
            eprintln!("Duo232 manifest run={} sha256={}", meta["run"].as_str().unwrap_or(""), sha232::sha256_hex(&bytes));
        }
        Ok(())
    }
    }
    pub(super) fn run(name:&str,profile:Option<&str>,partial:bool){
        let mut meta=serde_json::json!({"run":name,"synthetic":true,"recovery":false,"mode":"nora"});
        if let Some(p)=profile {meta["mode"]="nora-photos".into();meta["capture232"]=p.into();}
        let probe=Probe219{meta,submissions:vec![0;690]};
        let root=std::path::Path::new(name);
        if partial {assert!(probe.save(root,false).is_err());}
        else {probe.save(root,false).unwrap();}
    }
}
fn main() {
    replay::run("synthetic-two60",Some("two60"),false);
    replay::run("synthetic-fixed",Some("fixed"),false);
    replay::run("synthetic-timing",None,false);
    replay::run("synthetic-partial",Some("two60"),true);
}
