from pathlib import Path
def edit(name,pairs):
    path=Path(name)
    text=path.read_text()
    for old,new in pairs:
        assert text.count(old)==1,(name,old)
        text=text.replace(old,new)
    path.write_text(text)
edit('v3_close.rs',[
('use std::path::Path;','use std::path::Path;\n#[path="tail_io.rs"] pub(super) mod tail;'),
('fn read(dir: &Path, name: &str, header: &str)', 'fn read(dir: &Path, name: &str, header: &str, meta: Option<&serde_json::Value>)'),
('''    let path = dir.join(name);
    if !path.is_file() || path.is_symlink() {
        return Err(format!("missing {name}"));
    }
    let text = std::fs::read_to_string(path).map_err(|e| e.to_string())?;''','''    let bytes=tail::small(dir,name).map_err(|e| format!("{name}: {e}"))?;
    if let Some(m)=meta {
        let mut crc=flate2::Crc::new();
        crc.update(&bytes);
        if m["files_crc32"][name]!=format!("{:08x}",crc.sum()) {return Err(format!("CRC {name}"));}
    }
    let text=String::from_utf8(bytes).map_err(|e| e.to_string())?;'''),
('fn join(dir: &Path)','fn join(dir: &Path, meta:&serde_json::Value)'),
*[(f', {header})?;',f', {header}, '+('Some(meta)' if header in ('FLIGHT','NORA','ROUTE') else 'None')+')?;') for header in ('FRAME','LEDGER','FLIGHT','NORA','ROUTE')],
('|| t[1] != f[0]','|| t[1] != f[0]\n            || t[2] != f[4]\n            || t[3..6] != r[3..6]'),
('|| a[4..6] != b[2..4]','|| count(&a[5])?>count(&a[4])?\n            || a[4..6] != b[2..4]')])
edit('v3.rs',[
('if !trial || dir.is_symlink()', 'if !trial || close::tail::directory(&dir).is_err()'),
('    eprintln!("V3 INVALID {why}");','    eprintln!("V3 INVALID {why}");\n    if close::tail::directory(dir).is_err() {return;}'),
('            let dir = run.dir.clone();','            let dir = run.dir.clone();\n            close::tail::directory(&dir).map_err(io)?;'),
('            || !self.evidence.complete()', '            || !self.evidence.complete()\n            /* VB complete */'),
('std::fs::read(self.dir.join("nora219.json"))','close::tail::small(&self.dir,"nora219.json")'),
('            || meta["lab"]["actual"] != "VO"','            || meta["lab"]["actual"] != "VO"\n            || meta["lab"]["requested"] != "VO"'),
('        close::join(&self.dir)?;', '''        /* V1 final */
        close::join(&self.dir, &meta)?;'''),
('''        let tmp = self.dir.join("v3.seal.part");
        let mut file = File::create_new(&tmp).map_err(io)?;
        let mode = "VO";
        writeln!(file, "{mode},{serial},{}", self.label).map_err(io)?;
        file.sync_all().map_err(io)?;
        drop(file);
        std::fs::rename(tmp, self.dir.join("v3.seal")).map_err(io)?;''','''        let mode = "VO";
        close::tail::publish(&self.dir,|file| writeln!(file,"{mode},{serial},{}",self.label)).map_err(io)?;'''),
('draw: impl Fn(&RenderCommandEncoderRef, usize, &Slot)','mut draw: impl FnMut(&RenderCommandEncoderRef, usize, &Slot)'),
('args.as_deref().map(|a| (a, 0))','args.as_deref().map(|a| (a, 0, 0))')])
