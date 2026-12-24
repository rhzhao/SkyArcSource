// Appended only to the scratch host module, never to a delivered app source.
pub(crate) fn inject_io() {
    use std::io::Write;
    let dir=std::path::PathBuf::from(std::env::var_os("CASE_DIR").unwrap());
    let tmp=dir.join("v1.frames.csv.part");
    let dst=dir.join("v1.frames.csv");
    assert!(publish_new(&dir,|f| {
        f.write_all(b"partial")?;
        Err(io::Error::other("forced write failure"))
    }).is_err());
    assert!(!tmp.exists() && !dst.exists());
    std::fs::write(&dst,b"foreign").unwrap();
    assert!(publish_new(&dir,|f| f.write_all(b"mine")).is_err());
    assert!(!tmp.exists());
    assert_eq!(std::fs::read(&dst).unwrap(),b"foreign");
    std::fs::write(&tmp,b"existing part").unwrap();
    assert!(publish_new(&dir,|_| panic!()).is_err());
    assert_eq!(std::fs::read(&tmp).unwrap(),b"existing part");
    let replaced=dir.join("replaced");
    std::fs::create_dir(&replaced).unwrap();
    let part=replaced.join("v1.frames.csv.part");
    assert!(publish_new(&replaced,|f| {
        f.write_all(b"original")?;
        std::fs::rename(&part,replaced.join("moved-original"))?;
        std::fs::write(&part,b"replacement")
    }).is_err());
    assert_eq!(std::fs::read(part).unwrap(),b"replacement");
    assert!(!replaced.join("v1.frames.csv").exists());
    println!("write error, link collision, foreign and replaced temporary retained");
}
