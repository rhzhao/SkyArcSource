// Test-only adapter. Check the new private join against historical counts and
// the actual three 221c I2 tables. Never invoke publish on these inputs.
pub(crate) fn audit_archive(dir: std::path::PathBuf) {
    let mut log = Log {
        dir,
        mode: "nora-photos".into(),
        staged: Vec::new(),
    };
    let old = std::fs::read_to_string(log.dir.join("v1.frames.csv")).unwrap();
    let mut lines = old.lines();
    assert_eq!(lines.next(), Some(HEADER));
    for (i, line) in lines.enumerate() {
        let row: Vec<_> = line.split(',').collect();
        assert_eq!(row[0], (i + 1).to_string());
        assert_eq!(row[1], "VS");
        assert_eq!(row[12], row[13]);
        assert_eq!(row[14], "1");
        let c = Counts {
            batches: row[6].parse().unwrap(),
            rejected: row[7].parse().unwrap(),
            selected: row[8].parse().unwrap(),
            triangles: row[9].parse().unwrap(),
        };
        // Only test Log::joined. The archived parent/geometry hashes have
        // independent checks. No reconstructed generation is published.
        log.stage(Receipt::new(Frame::default(), c, Mode::Split))
            .unwrap();
    }
    log.joined().unwrap();
    log.staged[689].counts.batches = 1;
    assert!(log.joined().is_err());
}
