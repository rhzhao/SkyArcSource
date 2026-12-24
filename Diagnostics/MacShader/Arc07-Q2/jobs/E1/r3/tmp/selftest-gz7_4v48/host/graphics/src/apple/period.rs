mod mac_period;
#[path="/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/r3/tmp/selftest-gz7_4v48/digest.rs"] mod source_digest;
const F231:[&str;2]=[include_str!("bench219/F/daylight.metal"),include_str!("bench219/F/clear_dusk.metal")];
/// Never defaulted: a missing or misspelled period stops the test.
#[cfg(all())]
fn period231()->u8 {
    mac_period::period(std::env::var_os("SKYARC_PERIOD")).unwrap_or_else(|e|panic!("{e}"))
}
/// Refuses a facade library of the wrong or an unknown period before Metal compiles it.
#[cfg(all())]
fn admit231(name:&str,text:&str,sha:&str,period:u8){
    let path=std::env::var("MAC_LINEAGE").unwrap_or_else(|e|panic!("MAC_PERIOD {name}: MAC_LINEAGE: {e}"));
    assert!(path.starts_with('/'),"MAC_PERIOD {name}: MAC_LINEAGE must be absolute");
    let list=std::fs::read_to_string(&path).unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {path}: {e}"));
    let found=mac_period::admit(text,sha,period,F231[0],F231[1],&list,source_digest::sha256_hex)
        .unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {e}"));
    let [a,b,c]=found.live;
    eprintln!("MAC_PERIOD,{name},{period},{sha},{},{a},{b},{c},{},{}",source_digest::sha256_hex(list.as_bytes()),found.kept,found.sites);
}
#[cfg(all())]
#[test]
fn mac_period_real_sources(){
    let hex=source_digest::sha256_hex;
    let [day,dusk]=F231;
    assert_eq!(mac_period::dusk_of(day),dusk);
    let line=|p:u8,text:&str|format!("{p}\t{}\t{}\t{}\t/x.metal",hex(F231[usize::from(p)].as_bytes()),hex(text.as_bytes()),hex(mac_period::dusk_of(text).as_bytes()));
    let go=|text:&str,p:u8,rows:&[String]|{
        let list=format!("{}\n{}\n",mac_period::HEADER,rows.join("\n"));
        mac_period::admit(text,&hex(text.as_bytes()),p,day,dusk,&list,hex)
    };
    for (p,text,other) in [(0u8,day,dusk),(1,dusk,day)] {
        let both=[line(p,text),line(1-p,other)];
        let found=go(text,p,&both).unwrap();
        assert!(found.sites>0 && found.kept==found.sites);
        assert_eq!(found.live.iter().all(|&n|n>0),p==0);
        // The other period's library: honest row, false row, no row, two rows.
        assert!(go(other,p,&both).unwrap_err().contains("registered for period"));
        assert!(go(other,p,&[line(p,other)]).unwrap_err().contains("live globals"));
        assert!(go(text,p,&both[1..]).unwrap_err().contains("not registered"));
        assert!(go(text,p,&[line(p,text),line(p,text)]).unwrap_err().contains("repeated"));
    }
    // One line of a daylight library frozen, and one line of a dusk library live.
    let site=day.lines().map(str::trim).find(|l|l.ends_with("= g.sun.w;")).expect("site");
    let half=day.replace(site,&mac_period::dusk_of(site));
    assert!(half!=day && go(&half,0,&[line(0,&half)]).unwrap_err().contains("frozen line"));
    // The original stays, only a private copy of any one site is frozen.
    let mut sites=0;
    for live in day.lines().map(str::trim).filter(|l|!l.starts_with("//") && mac_period::dusk_of(l)!=**l) {
        let copy=format!("{day}\nfloat qh_private() {{\n{}\n}}\n",mac_period::dusk_of(live));
        assert!(go(&copy,0,&[line(0,&copy)]).unwrap_err().contains("frozen line"),"{live}");
        sites+=1;
    }
    assert!(sites>=77,"{sites}");
    let half=format!("{dusk}\n{site}\n");
    assert!(go(&half,1,&[line(1,&half)]).unwrap_err().contains("live globals"));
}
/// Every library in MAC_LINEAGE passes in its period and is refused in the other. No GPU.
#[cfg(all())]
#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_lineage_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let mut seen=[0;2];
    for row in list.lines().skip(1){
        let c:Vec<&str>=row.split('\t').collect();
        let text=std::fs::read_to_string(c[4]).unwrap();
        assert_eq!(hex(text.as_bytes()),c[2],"{}",c[4]);
        let p:u8=c[0].parse().unwrap();
        for q in 0..2u8 {
            let r=mac_period::admit(&text,c[2],q,F231[0],F231[1],&list,hex);
            assert_eq!(r.is_ok(),p==q,"{} in period {q}: {r:?}",c[4]);
            // The code alone decides the same.
            assert_eq!(mac_period::content(&text,q,F231[0],F231[1]).is_ok(),p==q,"{}",c[4]);
        }
        seen[usize::from(p)]+=1;
    }
    assert!(seen[0]>0 && seen[1]>0);
    eprintln!("MAC_LINEAGE_OK,{},{}",seen[0],seen[1]);
}
/// Every daylight library in MAC_LINEAGE, with each live line frozen alone. No GPU.
#[cfg(all())]
#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_chain_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let (mut files,mut cases,mut hidden)=(0,0,0);
    for row in list.lines().skip(1).filter(|r|r.starts_with("0\t")){
        let path=row.split('\t').nth(4).unwrap();
        let text=std::fs::read_to_string(path).unwrap();
        let lines:Vec<&str>=text.lines().collect();
        for (i,live) in lines.iter().enumerate(){
            let frozen=mac_period::dusk_of(live);
            if frozen==**live || live.trim().starts_with("//") {continue}
            let mut bad=lines.clone();
            bad[i]=&frozen;
            hidden+=usize::from(bad.iter().any(|l|l.trim()==live.trim()));
            let bad=bad.join("\n");
            let own=format!("{}\n0\t{}\t{}\t{}\t/x.metal",mac_period::HEADER,hex(F231[0].as_bytes()),hex(bad.as_bytes()),hex(mac_period::dusk_of(&bad).as_bytes()));
            let e=mac_period::admit(&bad,&hex(bad.as_bytes()),0,F231[0],F231[1],&own,hex).expect_err(path);
            assert!(e.contains("frozen line"),"{path}: {e}");
            cases+=1;
        }
        files+=1;
    }
    assert!(files>0 && cases>files && hidden>0);
    eprintln!("MAC_CHAIN_OK,{files},{cases},{hidden}");
}
