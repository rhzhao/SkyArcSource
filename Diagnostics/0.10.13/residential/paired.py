from pathlib import Path
p=Path('graphics/src/apple/review.rs')
s=p.read_text()
s=s.replace('let mut raw = std::io::BufWriter::new(fs::File::create(dst.join("raw.csv")).unwrap());','''let paired=env::var_os("SKYARC_PAIRED").is_some();
    if paired{assert!(mode=="image"||mode=="motion");fs::create_dir_all(dst.join("A")).unwrap();fs::create_dir_all(dst.join("Z")).unwrap();}
    let mut raw = std::io::BufWriter::new(fs::File::create(dst.join("raw.csv")).unwrap());''')
s=s.replace('let tag = if use_other { candidate } else { \'A\' };','''for draw in 0..if paired{3}else{1}{
                                let tag = if !paired || draw==1 { if use_other {candidate} else {'A'} }else{'A'};
                                let folder=match draw {0 if paired=>dst.join("A"),2=>dst.join("Z"),_=>folder.clone()};''')
s=s.replace('                    raw.flush().unwrap();','                    }\n                    raw.flush().unwrap();')
p.write_text(s)
