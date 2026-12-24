#[cfg(all(test,target_os="macos"))]
fn route_mac(mask:u128,same:bool,n37:usize,glass:usize,nv:usize)->bool {
    static RULE:std::sync::OnceLock<(String,u128,u128)>=std::sync::OnceLock::new();
    let (rule,allow,include)=RULE.get_or_init(||{
        let get=|key|u128::from_str_radix(&std::env::var(key).unwrap(),16).unwrap();
        (std::env::var("MAC_RULE").unwrap(),get("MAC_ALLOW"),get("MAC_ANY"))
    });
    if !same || mask==0 || (mask & !*allow)!=0 || (*include!=0 && (mask & *include)==0) {return false}
    match rule.as_str(){
       "set"=>true, "lowglass"=>glass*5<nv,"wall"=>n37>0,"noglass"=>glass==0,
       _=>panic!("bad material rule")
    }
}
