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
