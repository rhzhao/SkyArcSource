#![allow(dead_code)]
use std::{fs, io::{self, Write}};
mod nora { pub const PHOTOS: [usize;5] = [150,264,429,504,549]; }
struct Bindings232;
include!("guard_generated.rs");
include!("run_generated.rs");

#[test]
fn streaming_rows() {
    for profile in [Capture232::Two60,Capture232::Fixed] {
        let root = std::env::current_dir().unwrap().join(profile.name());
        fs::create_dir(&root).unwrap();
        let mut run = Run232::new(profile);
        let file=root.join("capture232.jsonl");
        assert!(!file.exists());
        assert!(run.finish(&root,false).is_err());
        assert!(run.finish(&root,true).is_ok());
        let mut expected = String::new();
        for i in 0..profile.count() {
            let row = serde_json::json!({"index":i,"synthetic":true});
            expected.push_str(&format!("{row}\n"));
            run.append(&root,row).unwrap();
            assert_eq!(fs::read_to_string(&file).unwrap(),expected);
            assert_eq!(run.finish(&root,false).is_ok(),i+1==profile.count());
        }
        assert!(run.append(&root,serde_json::Value::Null).is_err());
        assert_eq!(fs::read_to_string(&file).unwrap(),expected);
        let mut reused=Run232::new(profile);
        assert!(reused.append(&root,serde_json::Value::Null).is_err());
        run.pending=Some(Box::new(Bindings232));
        assert!(run.finish(&root,false).is_err());
        run.abandon();
        assert!(run.pending.is_none());
        assert!(run.finish(&root,false).is_ok());
        let mut extra=fs::OpenOptions::new().append(true).open(&file).unwrap();
        extra.write_all(b"{}\n").unwrap();
        assert!(run.finish(&root,false).is_err());
    }
}
