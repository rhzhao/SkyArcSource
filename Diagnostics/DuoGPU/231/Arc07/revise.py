from pathlib import Path
def one(t,a,b):
    assert t.count(a)==1,(a,t.count(a))
    return t.replace(a,b)
s=Path('archive/v1/assemble.py').read_text()
s=one(s,'{num} => Some((include_str!',"""{"2|7" if num==2 else num} => Some((include_str!""")
s=one(s,'fn select231(args:', """static LINK231: OnceLock<(&'static str,String)> = OnceLock::new();
pub(super) fn pin231(h:&'static str,msg:String) {
    let old=LINK231.get_or_init(||(h,msg.clone()));
    if old.0!=h || old.1!=msg {eprintln!("Duo231 declined=conflicting links");}
}
pub(super) fn receipt231() -> serde_json::Value {
    let n=ablate231();
    let (sha256,error)=LINK231.get().cloned().unwrap_or_default();
    serde_json::json!({"selected":n, "sha256":sha256, "error":error})
}
pub(super) fn select231(args:""")
s=one(s,'Some("no-planar")=>6,','Some("no-planar")=>6,Some("color-half")=>7,')
s=one(s,'"facade-no-rt","no-planar"]','"facade-no-rt","no-planar","color-half"]')
s=one(s,'Ok(p) => {eprintln!("Duo231', 'Ok(p) => {super::lab218::pin231(sha,String::new()); eprintln!("Duo231')
s=one(s,'Err(err) => {eprintln!("Duo231', 'Err(err) => {super::lab218::pin231(sha,err.clone()); eprintln!("Duo231')
s=s.replace('2|4|5)','2|4|5|7)').replace('let half231=act231==3;', 'let half231=matches!(act231,3|7);')
s=one(s,'def trial(t):',"""def trial(t):
    t=rep(t,'        let mode = arg("--duo")?;', '''        if args.iter().any(|x|x=="--ablate" || x.starts_with("--ablate="))
            && super::lab218::select231(args,true)==0 {
            eprintln!("Duo save error invalid --ablate"); return None;
        }
        let mode = arg("--duo")?;''')
    t=rep(t,'        meta["interrupted"] = interrupted.into();','''        if super::lab218::ablate231()!=0 {meta["diag231"]=super::lab218::receipt231();}
        meta["interrupted"] = interrupted.into();''')""")
Path('assemble.py').write_text(s)
s=Path('archive/v1/collect.py').read_text()
s=s.replace('"facade-no-rt","no-planar")','"facade-no-rt","no-planar","color-half")')
s=s.replace('diagcheck(spec,bundle,n,r,raw)','diagcheck(spec,bundle,n,r,raw,m)')
s=s.replace("    if code in (2,4,5):","    h=''\n    if code in (2,4,5,7):").replace("2:'FK',4:","2:'FK',7:'FK',4:")
s=one(s,'    for i,(y,z) in enumerate(zip(n,r)):',"""    require(m['diag231']==dict(selected=code,sha256=h,error=''),'device receipt')
    for i,(y,z) in enumerate(zip(n,r)):""")
s=one(s,"        require(order==list(ABLATE[1:1+len(order)]),'invalid order')", """        require(order[:6]==list(ABLATE[1:1+min(len(order),6)]),'invalid order')""")
s=one(s,"        if len(order)==6:\n            require(key=='f' and (P/'device/drift231.md').is_file(),'extra slot')","""        if len(order)>=6:
            require(key not in order[6:] and key in ('f','color-half') and (P/'device'/('extra-'+key+'.md')).is_file(),'extra slot')""")
Path('collect.py').write_text(s)
