from pathlib import Path
def change(file,*pairs):
 s=Path(file).read_text()
 for a,b in pairs:
  assert s.count(a)==1,(file,a,s.count(a))
  s=s.replace(a,b)
 Path(file).write_text(s)
change("patch.py",('probe.issue(d, cmd, t.size','probe.issue(d, cmd, &u, t.size'),('''                        } else if probe.sealed() {
                            scene.v3_close("sealed");
''',''),('ABORT = """    pub(super) fn abort_v3','''ABORT = """    pub(super) fn finalize_v3(&mut self, v1_ok:bool) {
        if !super::v3::requested() {return;}
        let Some(scene)=self.scene.as_mut() else {super::v3::abort("no scene at finalization");return;};
        if let Some(mut probe)=scene.v3_probe.take() {
            if let Err(why)=probe.publish(v1_ok) {probe.fail(&why);}
        }
        scene.v3_close("missing final proof");
    }
    pub(super) fn abort_v3'''),('    field = \'    pub(super) experiment218:', '''    mod=one(mod,'self.gpu.abort_v3("trial ended before seal"); self.trial = None;', 
            'let v1_ok = geometry::v219::finish();\\n                    self.gpu.finalize_v3(v1_ok);\\n                    self.trial = None;')
    field = '    pub(super) experiment218:'''),("('v3.rs','v3_core.rs')","('v3.rs','v3_core.rs','v3_close.rs')"),("    trial = read(\"trial.rs\")",'''    if "fn finish()" not in v1 or "Result<(), &'static str>" not in geometry.split("fn witness_draw219(",1)[1].split("{",1)[0]:
        raise ValueError("V3 requires R4 finalization and fallible witnesses")
    trial = read("trial.rs")'''))
change('v3.rs',('mod audit;', 'mod audit;\n#[path = "v3_close.rs"]\nmod close;'),('if !self.sealed() && requested()', 'if requested()'),('''    pub(super) fn sealed(&self) -> bool {
        self.serial == FRAMES
    }

''',''),('''            let mut file = File::create_new(self.dir.join("v3.seal")).map_err(io)?;''','''        }
        self.serial = serial;
        Ok(())
    }

    // Called only after Trial::finished has flushed and V1 has published its
    // own final ledger. Neither encoding nor a last-frame count seals a run.
    pub(super) fn publish(&mut self,v1_ok:bool)->Result<(),String>{
        if !requested() || !v1_ok || self.pending.is_some() || self.serial!=FRAMES
            || !self.evidence.complete() || super::lab218::seal()!=self.seal
            || self.dir.join("v3.invalid").exists() || self.dir.join("v3.seal").exists(){
            return Err("unclosed V1/V3 or stale scene".into())
        }
        let meta:serde_json::Value=serde_json::from_slice(&std::fs::read(self.dir.join("nora219.json")).map_err(io)?).map_err(|e|e.to_string())?;
        if meta["mode"]!="nora-stages" || meta["run"]!=self.label.as_str() || meta["interrupted"]!=false
            || meta["rows"]!=FRAMES || meta["lab"]["seal"]!=self.seal.as_str()
            || meta["lab"]["partial"]!="" || meta["lab"]["actual"]!="VO" {
            return Err("I2 did not close this VO run".into())
        }
        close::join(&self.dir)?;
        let serial=self.serial;
        let tmp=self.dir.join("v3.seal.part");
        let mut file=File::create_new(&tmp).map_err(io)?;'''),('''            CLOSED.store(true, Ordering::Release);
        }
        self.serial = serial;''','''        drop(file);
        std::fs::rename(tmp,self.dir.join("v3.seal")).map_err(io)?;
        CLOSED.store(true, Ordering::Release);'''))
