    if !rt || mode=="F" {return Ok(None)}
    let period=std::env::var("SKYARC_PERIOD").unwrap();
    let (base_src,profile)=match period.as_str(){
      "0"=>(include_str!("bench219/F/daylight.metal"),2u8),
      "1"=>(include_str!("bench219/F/clear_dusk.metal"),3u8),
      _=>panic!("bad period")
    };
    if src!=base_src {return Ok(None)}
    let path=std::env::var("MAC_SOURCE").unwrap();
    let txt=std::fs::read_to_string(path).map_err(|e|e.to_string())?;
    let sha=source_digest::sha256_hex(txt.as_bytes());
    assert_eq!(std::env::var("MAC_DIGEST").unwrap(),sha);
    let hex:&'static str=Box::leak(sha.into_boxed_str());
    let name=std::env::var("MAC_ENTRY").unwrap();
    assert!(matches!(name.as_str(),"facade_fs"|"n01_facade_fs"));
    let arg=std::env::var("MAC_FUNC").unwrap();
    let keeper=match arg.as_str(){
      "none"=>None,
      "true"|"false"=>{
        let values=FunctionConstantValues::new();
        let keep=arg=="true";
        values.set_constant_value_at_index((&keep as *const bool).cast(),MTLDataType::Bool,231);
        Some(values)
      },
      _=>panic!("invalid constant")
    };
    let begin=std::time::Instant::now();
    let lib=d.new_library_with_source(&txt,&CompileOptions::new())?;
    let ps=make231(&lib,keeper,d,base,"facade_vs",&name,false,false)?;
    eprintln!("MAC_LINK,{mode},{profile},{hex},{name},{choice},{arg},{}",begin.elapsed().as_micros());
    Ok(Some(("NEUTRAL",profile,hex,ps)))
}

