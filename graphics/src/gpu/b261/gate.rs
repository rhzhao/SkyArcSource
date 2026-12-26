//! Validate the complete request before terrain decoding, geometry uploads or
//! pipeline compilation. Only read the remaining flags when B is enabled.
use super::{share::Memory, Config};

const HAS_SLIM:bool=true;
pub(super) struct Request {
    pub(super) stage:bool,
    pub(super) slim:bool,
    pub(super) packed:bool,
    pub(super) classic:bool,
    pub(super) config: Config,
    pub(super) memory: Memory,
    pub(super) batch: usize,
    pub(super) direct: bool,
}
pub(super) fn read(gain: impl Fn(&str) -> Option<bool>) -> Option<Request> {
    let read = |key| match std::env::var(key) {
        Ok(v) => Ok(v),
        Err(std::env::VarError::NotPresent) => Ok(String::new()),
        Err(_) => Err(format!("invalid text for {key}")),
    };
    parse(read, gain)
        .map_err(|e| eprintln!("[B261] original city, {e}"))
        .ok()
        .flatten()
}
fn parse(
    get: impl Fn(&'static str) -> Result<String, String>,
    gain: impl Fn(&str) -> Option<bool>,
) -> Result<Option<Request>, String> {
    let bad = |key: &str, value: &str| format!("unknown {key}={value:?}");
    let selector = |key| {
        let v=get(key)?;
        match v.as_str() {
            "" | "0" => Ok(false),
            "1" => Ok(true),
            _ => Err(bad(key,&v)),
        }
    };
    let stage=selector("SKY261_B_STAGE")?;
    let slim=selector("SKY261_B_SLIM")?;
    let main = get("SKY261_B")?;
    if matches!(main.as_str(), "" | "0") {
        if stage || slim {return Err("B_STAGE/B_SLIM require SKY261_B".into())}
        return Ok(None);
    }
    let config = Config::parse(&main).ok_or_else(|| bad("SKY261_B", &main))?;
    let memory = get("SKY261_B_MEMORY")?;
    let memory = Memory::parse(&memory).ok_or_else(|| bad("SKY261_B_MEMORY", &memory))?;
    let choice = |key, valid: &[&str]| {
        let value = get(key)?;
        if valid.contains(&value.as_str()) {
            Ok(value)
        } else {
            Err(bad(key, &value))
        }
    };
    let flag = |key| choice(key, &["", "0", "1"]).map(|s| s == "1");
    let packed = flag("SKY261_B_PACK")?;
    let direct = flag("SKY261_B_DIRECT")?;
    let guard = flag("SKY261_B_GUARD")?;
    let base = choice("SKY261_B_BASE", &["", "0", "1", "only"])?;
    let cpu = choice(
        "SKY261_B_CPU",
        &["", "0", "reference", "ref", "cache", "slide", "exact"],
    )?;
    let copy = choice("SKY261_B_COPY", &["", "compact", "classic"])?;
    choice("SKY261_B_MEND", &["", "0", "1", "light"])?;
    let motion = choice("SKY261_B6", &["", "0", "1", "hold", "snap2"])?;
    if !matches!(motion.as_str(), "" | "0") {
        return Err("B6 is a separate transition experiment, disabled for this R4 path".into());
    }
    let value = get("SKY261_B5")?;
    let gain = gain(&value).ok_or_else(|| format!("unsupported SKY261_B5={value:?}"))?;
    let value = get("SKY261_B_BATCH")?;
    let batch = match value.as_str() {
        "" | "0" | "1" => 1,
        _ => value
            .parse::<usize>()
            .ok()
            .filter(|n| (2..=22).contains(n))
            .ok_or_else(|| bad("SKY261_B_BATCH", &value))?,
    };
    if stage && !(config.gpu && packed && batch>1 && memory.share && memory.leaf
        && !direct && base!="only" && !gain) {
        return Err("B_STAGE requires GPU, B_PACK=1, B_BATCH=2..22, B_MEMORY=both and no B_DIRECT, B_BASE=only or B5".into())
    }
    if stage && cfg!(test) && ["ATLAS_REFERENCE","ATLAS_DISTRICTS"].iter().any(|k|std::env::var_os(k).is_some()){
        return Err("B_STAGE requires immutable embedded district sources".into())
    }
    if slim && !HAS_SLIM {return Err("B_SLIM requires optional B1/r8/apply_slim.py".into())}
    if slim && !(config.gpu && packed) {return Err("B_SLIM requires GPU and B_PACK=1".into())}
    if batch > 1 && (!config.gpu || gain || base == "only") {
        return Err("B_BATCH requires GPU district pages with B5 off".into());
    }
    if guard && !matches!(base.as_str(), "1" | "only") {
        return Err("B_GUARD requires B_BASE=1 or only".into());
    }
    if direct && (!memory.share || batch > 1) {
        return Err("B_DIRECT requires shared, unbatched pages".into());
    }
    if direct
        && cfg!(test)
        && ["ATLAS_REFERENCE", "ATLAS_DISTRICTS"]
            .iter()
            .any(|key| std::env::var_os(key).is_some())
    {
        return Err("B_DIRECT requires immutable embedded district sources".into());
    }
    if config.gpu && !matches!(cpu.as_str(), "" | "0") {
        return Err("B_CPU mode requested for GPU".into());
    }
    if !config.gpu && (packed || !copy.is_empty()) {
        return Err("B_PACK and B_COPY require GPU".into());
    }
    if packed && copy == "classic" {
        return Err("B_PACK requires compact copy".into());
    }
    if memory.share && !matches!(get("SKY261_A")?.as_str(), "" | "0") {
        return Err("A has independent source vertex numbers".into());
    }
    Ok(Some(Request {
        stage, slim, packed, classic: copy=="classic",
        config,
        memory,
        direct,
        batch,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn request(values: &[(&str, &str)]) -> Result<Option<Request>, String> {
        parse(
            |key| {
                Ok(values
                    .iter()
                    .find(|p| p.0 == key)
                    .map_or("", |p| p.1)
                    .to_owned())
            },
            |v| match v.trim() {
                "" | "off" | "OFF" | "0" => Some(false),
                "linear" => Some(true),
                _ => None,
            },
        )
    }
    #[test]
    fn b261_stage_strict_prerequisites_and_independent_slim() {
        let valid=[("SKY261_B","g10"),("SKY261_B_PACK","1"),("SKY261_B_MEMORY","both"),
            ("SKY261_B_BATCH","11"),("SKY261_B_STAGE","1")];
        let r=request(&valid).unwrap().unwrap();
        assert!(r.stage && !r.slim && r.packed && !r.classic && r.batch==11);
        for (k,v) in [
            ("SKY261_B_STAGE","true"),("SKY261_B_STAGE","1 "),("SKY261_B_SLIM","2"),
            ("SKY261_B_DIRECT","1"),("SKY261_B_BATCH","1"),("SKY261_B_COPY","classic"),
            ("SKY261_B_MEMORY","leaf"),("SKY261_B_MEMORY","share"),("SKY261_B_PACK","0"),
            ("SKY261_B_BASE","only"),("SKY261_B5","linear"),("SKY261_B","c1"),("SKY261_B","0")
        ]{
            let mut values=vec![(k,v)];values.extend(valid);
            assert!(request(&values).is_err(),"{k}={v}");
        }
        for flag in ["","0"] {
            assert!(request(&[("SKY261_B_STAGE",flag),("SKY261_B_SLIM",flag)]).unwrap().is_none());
        }
        for main in ["c2","g10",""] {
            assert!(request(&[("SKY261_B",main),("SKY261_B_SLIM","1")]).is_err());
        }
        let only=[("SKY261_B","g10"),("SKY261_B_PACK","1"),("SKY261_B_SLIM","1")];
        if HAS_SLIM {
            let snapshot=request(&only).unwrap().unwrap();
            assert!(snapshot.slim && !snapshot.stage && snapshot.batch==1);
            let mut both=valid.to_vec();both.push(("SKY261_B_SLIM","1"));
            let snapshot=request(&both).unwrap().unwrap();
            assert!(snapshot.stage && snapshot.slim && snapshot.packed);
        } else {assert!(request(&only).is_err())}
    }

    #[test]
    fn b261_r4_rejects_ambiguous_flags() {
        assert!(request(&[("SKY261_B_PACK", "oops")]).unwrap().is_none());
        for (key, value) in [
            ("SKY261_B", "G2"),
            ("SKY261_B", "gNaN"),
            ("SKY261_B5", "Off"),
            ("SKY261_B5", "unknown"),
            ("SKY261_B6", "snap2"),
            ("SKY261_B6", "bad"),
            ("SKY261_B_GUARD", "true"),
            ("SKY261_B_MEND", "lgiht"),
            ("SKY261_B_BATCH", "23"),
            ("SKY261_B_MEMORY", "Both"),
            ("SKY261_B_PACK", "true"),
            ("SKY261_B_BASE", "full"),
            ("SKY261_B_DIRECT", "true"),
            ("SKY261_B_COPY", "Compact"),
            ("SKY261_B_CPU", "Slide"),
            ("SKY261_B_CPU", "cache"),
        ] {
            assert!(
                request(&[(key, value), ("SKY261_B", "g2")]).is_err(),
                "{key}={value}"
            );
        }
        for (key, value) in [
            ("SKY261_B5", "linear"),
            ("SKY261_B_DIRECT", "1"),
            ("SKY261_B_BASE", "only"),
            ("SKY261_B", "c1"),
        ] {
            assert!(request(&[
                (key, value),
                ("SKY261_B", "g2"),
                ("SKY261_B_MEMORY", "both"),
                ("SKY261_B_BATCH", "7")
            ])
            .is_err());
        }
        for mode in ["1", "hold", "snap2"] {
            assert!(request(&[
                ("SKY261_B", "g2"),
                ("SKY261_B_BASE", "1"),
                ("SKY261_B_MEMORY", "both"),
                ("SKY261_B6", mode)
            ])
            .is_err());
        }
    }
    #[test]
    fn b261_r4_accepts_explicit_controls() {
        let main = [
            ("SKY261_B", "g2"),
            ("SKY261_B_BASE", "1"),
            ("SKY261_B_GUARD", "1"),
            ("SKY261_B_MEND", "1"),
            ("SKY261_B_PACK", "1"),
            ("SKY261_B_MEMORY", "both"),
            ("SKY261_B5", "OFF"),
        ];
        for i in 1usize..=22 {
            let n = i.to_string();
            let mut values = main.to_vec();
            values.push(("SKY261_B_BATCH", &n));
            let req = request(&values).unwrap().unwrap();
            assert_eq!(req.batch, i);
            assert!(req.config.gpu && req.memory.leaf && req.memory.share && !req.direct);
        }
        for mode in ["reference", "cache", "slide", "exact"] {
            assert!(
                !request(&[("SKY261_B", "c1"), ("SKY261_B_CPU", mode)])
                    .unwrap()
                    .unwrap()
                    .config
                    .gpu
            );
        }
    }
}

// The standalone kernel probes do not create a whole Scene. Reuse the strict
// parser even for them. In particular no test silently treats a typo as off.
#[cfg(test)]
pub(super) fn probe_kernel() -> Option<(bool, bool, bool)> {
    let read = |key| match key {
        "SKY261_B" => Ok("g1".into()),
        "SKY261_B_PACK" | "SKY261_B_SLIM" | "SKY261_B_COPY" => match std::env::var(key) {
            Ok(value) => Ok(value),
            Err(std::env::VarError::NotPresent) => Ok(String::new()),
            Err(_) => Err(format!("invalid text for {key}")),
        },
        _ => Ok(String::new()),
    };
    let request = parse(read, |_|Some(false))
        .map_err(|e| eprintln!("[B261] invalid standalone kernel probe, {e}"))
        .ok()??;
    Some((request.packed, request.classic, request.slim))
}
