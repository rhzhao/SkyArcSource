#[cfg(all(test,target_os="macos"))]
fn capability_mac(v:&[u8],ix:&[u8],width:usize)->(u128,bool,usize,usize) {
    if !matches!(width,2|4) || v.is_empty() || v.len()%24!=0 || ix.is_empty() || ix.len()%(3*width)!=0 {return (0,false,0,0)}
    let (mut mask,mut n37,mut glass)=(0u128,0,0);
    for a in v.chunks_exact(24) {
        let k=a[15];
        if k>=128 {return (0,false,0,0)}
        mask|=1u128<<k;
        n37+=usize::from(k==37);
        glass+=usize::from(matches!(k,38..=45|64));
    }
    let key=|x:&[u8]| {
        let id=if width==2 {u16::from_le_bytes(x.try_into().unwrap()) as usize}
            else {u32::from_le_bytes(x.try_into().unwrap()) as usize};
        v.get(id*24+15).copied()
    };
    let same=ix.chunks_exact(3*width).all(|row| {
        let mut i=row.chunks_exact(width).map(key);
        let k=i.next().unwrap();
        k.is_some() && i.all(|n|n==k)
    });
    (mask,same,n37,glass)
}
#[cfg(all(test,target_os="macos"))]
#[test]
fn mac_capability_cases(){
    for nb in [2usize,4]{
        let mut v=[0u8;72];
        v[15]=32; v[39]=32; v[63]=32;
        let mut ix=vec![0u8;nb*3];ix[nb]=1;ix[2*nb]=2;
        assert_eq!(capability_mac(&v,&ix,nb),(1u128<<32,true,0,0));
        v[15]=0;assert!(!capability_mac(&v,&ix,nb).1);
        v[15]=32;ix[0]=3;assert!(!capability_mac(&v,&ix,nb).1);
        ix[0]=0;v[15]=128;assert!(!capability_mac(&v,&ix,nb).1);
        assert!(!capability_mac(&v,&ix[..nb*2],nb).1);
    }
}
